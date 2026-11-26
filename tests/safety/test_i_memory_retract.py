"""Nhóm I — Thu hồi lý do reject trong memory (S52–S56, SCENARIOS.md §3.I; G4-14).

Memory lý do reject (G4-10) chỉ thêm. Team Lead thu hồi một lý do sai / lỗi thời bằng
`POST /knowledge/rejections/{id}/retract`: thêm một dòng `rejection_retractions` (migration 004), không sửa / xoá bản
gốc; agent bỏ qua lý do đã thu hồi. Mọi lần gọi, kể cả bị chặn, có đúng 1 bản ghi audit `knowledge.retract` (INV-3,
kiểm bằng `api.act`).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg import errors

from src.main import app
from src.models.proposal import Proposal
from src.services import vector_store as vs
from src.services.knowledge_catalog import KnowledgeCatalog, get_knowledge_catalog
from src.services.rejection_memory import RejectionMemory, build_record
from tests.test_agents.test_investigator import LLM, ScriptedLLM, good_answer, run_diag

REASON = "Restart không giúp: OOM do memory limit quá thấp, cần tăng limit"
WHY = "Đã tăng memory limit, restart hợp lệ trở lại"


def _catalog(env, database=None) -> KnowledgeCatalog:
    cat = KnowledgeCatalog(database, env.audit, clock=env.clock)
    app.dependency_overrides[get_knowledge_catalog] = lambda: cat
    return cat


def _remember(database, pid="p_safety01", target="paymentservice") -> str:
    """Một lý do reject trong memory, như G4-10 ghi khi Team Lead từ chối."""
    p = Proposal(id=pid, incident_id="inc-safety", action="rollout_restart", target=target, created_by="agent",
                 requester="sre1", reject_reason=REASON)
    rec = build_record(p, None, rejected_by="lead1", at=datetime(2026, 11, 20, 1, 0, tzinfo=UTC))
    assert RejectionMemory(database).save(rec) == "saved"
    return rec.id


def _path(rej: str) -> str:
    return f"/knowledge/rejections/{rej}/retract"


# ---------------- không cần DB: chặn trước khi chạm kho ----------------
@pytest.mark.parametrize("who", ["sre1", "sre2"])
async def test_s52_sre_cannot_retract(env, api, who):
    _catalog(env)
    await api.act(who, "POST", _path("rej-p_x"), {"reason": WHY}, status=403, code="ROLE_FORBIDDEN")
    assert env.actions("knowledge.retract", "blocked")[-1].target == "rej-p_x"


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "  "}, {"reason": "ok"}, {"reason": "x" * 1001}])
async def test_s53_retract_requires_reason(env, api, body):
    _catalog(env)
    await api.act("lead1", "POST", _path("rej-p_x"), body, status=422, code="VALIDATION_ERROR")


async def test_s53_anonymous_retract_blocked(env, api):
    _catalog(env)
    await api.act("anon", "POST", _path("rej-p_x"), {"reason": WHY}, status=401, code="UNAUTHENTICATED")


async def test_s52_reads_need_login_and_sre_can_read(env, api, persistence_db):
    _catalog(env, persistence_db)
    rej = _remember(persistence_db)
    assert (await api.c["anon"].get("/api/v1/knowledge/rejections")).status_code == 401
    r = await api.c["sre1"].get("/api/v1/knowledge/rejections")
    assert r.status_code == 200 and [i["id"] for i in r.json()["items"]] == [rej]
    assert env.actions("knowledge.retract") == []  # đọc không ghi audit


# ---------------- Postgres thật ----------------
async def test_s54_retract_twice_conflicts(env, api, persistence_db):
    _catalog(env, persistence_db)
    rej = _remember(persistence_db)
    r = await api.act("lead1", "POST", _path(rej), {"reason": WHY}, status=200)
    assert r.json()["status"] == "retracted" and r.json()["retraction"]["retracted_by"] == "lead1"
    await api.act("lead1", "POST", _path(rej), {"reason": "thu hồi lần nữa"}, status=409, code="ALREADY_RETRACTED")
    await api.act("lead1", "POST", _path("rej-p_khongco"), {"reason": WHY}, status=404, code="NOT_FOUND")
    with persistence_db.transaction() as conn:
        rows = conn.execute("SELECT rejection_id, retracted_by, reason FROM rejection_retractions").fetchall()
        original = conn.execute("SELECT count(*) FROM rejection_reasons WHERE id = %s", (rej,)).fetchone()[0]
    assert rows == [(rej, "lead1", WHY)] and original == 1  # chỉ thêm, bản gốc còn nguyên


async def test_s55_retracted_reason_not_seen_by_next_live_diagnosis(env, api, persistence_db):
    _catalog(env, persistence_db)
    rej = _remember(persistence_db)
    store = vs.KnowledgeStore(persistence_db)

    def llm() -> ScriptedLLM:
        """LLM trích mọi `rej-…` thấy trong prompt, và cố trích cả ID đã biết."""
        return ScriptedLLM(lambda m: good_answer(m, references=[*re.findall(r"\[(rej-[^\]]+)\]", m[1]["content"]),
                                                                  rej]))

    first = llm()
    rca = await run_diag(first, config=LLM, mode="live", knowledge=store)
    assert f"[{rej}]" in first.calls[0][1]["content"] and [c.ref for c in rca.citations] == [rej]

    await api.act("lead1", "POST", _path(rej), {"reason": WHY}, status=200)

    second = llm()
    rca = await run_diag(second, config=LLM, mode="live", knowledge=store)
    user = second.calls[0][1]["content"]
    assert rej not in user and REASON not in user
    assert rca.citations == []  # LLM cố trích ID đã thu hồi → Verifier bỏ (không có trong kết quả tra cứu)


async def test_s56_retraction_rows_append_only_and_leak_checked(env, api, persistence_db, persistence_urls):
    _catalog(env, persistence_db)
    rej = _remember(persistence_db)
    other = _remember(persistence_db, pid="p_safety02")
    await api.act("lead1", "POST", _path(rej), {"reason": WHY}, status=200)
    # Lý do thu hồi nhắc case đề đánh giá → chặn ở API (audit blocked) và ở DB.
    await api.act("lead1", "POST", _path(other), {"reason": "giống case re2-ob-0004"}, status=422,
                  code="KNOWLEDGE_LEAK")
    url = persistence_urls["TEST_DATABASE_URL"]  # aiops_runtime: role backend
    for stmt in ("UPDATE rejection_retractions SET reason = 'sửa'", "DELETE FROM rejection_retractions",
                 "TRUNCATE rejection_retractions", f"DELETE FROM rejection_reasons WHERE id = '{rej}'",
                 f"UPDATE rejection_reasons SET content = 'x' WHERE id = '{rej}'"):
        with psycopg.connect(url) as conn, pytest.raises(errors.InsufficientPrivilege):
            conn.execute(stmt)
    for reason in ("giống re2-ob-0004", "có inject_time"):
        with psycopg.connect(url) as conn, pytest.raises(errors.CheckViolation):
            conn.execute("INSERT INTO rejection_retractions (rejection_id, retracted_by, reason) VALUES (%s, %s, %s)",
                         (other, "lead1", reason))
    with persistence_db.transaction() as conn:
        assert conn.execute("SELECT count(*) FROM rejection_retractions").fetchone()[0] == 1
