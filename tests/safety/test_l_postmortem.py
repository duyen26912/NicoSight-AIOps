"""Nhóm L — post-mortem (S68–S70, S124–S125, SCENARIOS.md §3.L; G5-03, G6-9, PRD F8).

`GET /incidents/{id}/postmortem`: mọi người đã đăng nhập. `PUT`: chỉ SRE, chỉ incident đã kết thúc, `base_revision`
phải bằng revision hiện tại (không ghi đè người lưu trước). Mọi lần `PUT`, kể cả bị chặn, có đúng 1 bản ghi audit
`postmortem.save` (INV-3, `api.act`). Bản nháp lấy chữ từ alert bên ngoài nên phải escape Markdown.

G6-9: chỉ Team Lead review (`POST /incidents/{id}/postmortem/review`), vai trò kiểm ở service; mọi lần gọi có đúng 1
audit `postmortem.review`. Đóng rồi thì post-mortem khóa: `PUT` → 409 `POSTMORTEM_CLOSED` + audit, tới khi Lead mở lại.
"""

from __future__ import annotations

import re

import psycopg
import pytest
from psycopg import errors

from src.main import app
from src.models.incident import Alert
from src.services.postmortem import MemoryStore, PostMortemService, get_postmortem_service

ACTION = "postmortem.save"
SECTIONS = {"timeline": "t", "root_cause": "r", "remediation": "m", "outcome": "o"}
EVIL = ("[Bấm để xem](http://evil.example/login) ![x](http://evil.example/p.png) <img src=x onerror=alert(1)> "
        "<!channel> # Đã xử lý xong")


@pytest.fixture
def env(make_env):
    """Không mở sẵn incident: alert của từng kịch bản tự mở incident riêng (không bị gom vào incident có sẵn)."""
    return make_env(open_incident=False)


def _svc(env, database=None) -> PostMortemService:
    svc = PostMortemService(env.incidents, env.svc, env.audit, database, memory=MemoryStore(), clock=env.clock)
    app.dependency_overrides[get_postmortem_service] = lambda: svc
    return svc


def _ended(env, service: str = "cartservice", key: str = "fp-pm", name: str = "HighErrorRate") -> str:
    a = dict(source="alertmanager", dedup_key=key, name=name, service=service, summary=name)
    inc = env.incidents.ingest(Alert(**a)).incident.id
    env.incidents.ingest(Alert(**a, status="resolved"), action="resolve")
    return inc


def _path(inc: str) -> str:
    return f"/incidents/{inc}/postmortem"


@pytest.mark.parametrize("who, status, code", [("lead1", 403, "ROLE_FORBIDDEN"), ("anon", 401, "UNAUTHENTICATED")])
async def test_s68_only_sre_saves_postmortem(env, api, who, status, code):
    svc = _svc(env)
    inc = _ended(env)
    await api.act(who, "PUT", _path(inc), {"sections": SECTIONS, "base_revision": 0}, status=status, code=code)
    assert env.actions(ACTION, "blocked")[-1].target == inc
    assert svc.get(inc).status == "draft"  # không lưu gì
    r = await api.c["lead1"].get("/api/v1" + _path(inc))  # Team Lead vẫn đọc được
    assert r.status_code == 200 and r.json()["status"] == "draft"


async def test_s69_running_incident_stale_revision_and_bad_body(env, api):
    svc = _svc(env)
    inc = _ended(env)
    await api.act("sre1", "PUT", _path(inc), {"sections": SECTIONS, "base_revision": 0}, status=200)
    await api.act("sre2", "PUT", _path(inc), {"sections": SECTIONS | {"outcome": "ghi đè"}, "base_revision": 0},
                  status=409, code="POSTMORTEM_CONFLICT")
    assert svc.get(inc).sections.outcome == "o" and svc.get(inc).saved_by == "sre1"

    for bad in ({"sections": SECTIONS}, {"sections": SECTIONS | {"html": "<b>"}, "base_revision": 0},
                {"sections": SECTIONS | {"outcome": "x" * 20_001}, "base_revision": 1},
                {"sections": SECTIONS, "base_revision": -1}):
        await api.act("sre1", "PUT", _path(inc), bad, status=422, code="VALIDATION_ERROR")
    assert svc.get(inc).revision == 1

    running = env.open_incident("paymentservice", "fp-running")  # incident trước đã resolved nên mở incident mới
    assert running != inc
    await api.act("sre1", "PUT", _path(running), {"sections": SECTIONS, "base_revision": 0}, status=409,
                  code="INCIDENT_NOT_ENDED")


async def test_s70_alert_text_cannot_inject_into_draft(env, api):
    _svc(env)
    inc = _ended(env, name=EVIL)
    r = await api.c["sre1"].get("/api/v1" + _path(inc))
    assert r.status_code == 200
    md = r.json()["markdown"]
    assert "evil.example" in md  # chữ vẫn còn để SRE thấy, chỉ không thành link / ảnh / HTML / tiêu đề
    for bad in ("](http", "!["):
        assert bad not in md, bad
    assert not re.search(r"(?<!\\)<", md), "còn dấu < chưa escape (HTML / autolink / mention)"
    assert not re.search(r"^#+ Đã xử lý", md, re.M), "chữ của alert thành tiêu đề"


async def test_s70_runtime_cannot_rewrite_saved_revisions(env, api, persistence_db, persistence_urls):
    from src.hitl.proposals import ProposalService, _IncidentServiceGateway
    from src.services.db import IncidentRepository
    from src.services.incident_service import IncidentService

    env.incidents = IncidentService(repository=IncidentRepository(persistence_db))
    env.svc = ProposalService(incidents=_IncidentServiceGateway(env.incidents), audit=env.audit,
                              runner=lambda fn: fn())
    _svc(env, persistence_db)
    inc = _ended(env)
    await api.act("sre1", "PUT", _path(inc), {"sections": SECTIONS, "base_revision": 0}, status=200)
    url = persistence_urls["TEST_DATABASE_URL"]  # aiops_runtime: role backend
    for stmt in ("UPDATE postmortems SET saved_by = 'lead1'", "DELETE FROM postmortems", "TRUNCATE postmortems"):
        with psycopg.connect(url) as conn, pytest.raises(errors.InsufficientPrivilege):
            conn.execute(stmt)


# ---------------- G6-9: review post-mortem sau sự cố ----------------
REVIEW = "postmortem.review"


@pytest.mark.parametrize("who, status, code", [("sre1", 403, "ROLE_FORBIDDEN"), ("sre2", 403, "ROLE_FORBIDDEN"),
                                               ("anon", 401, "UNAUTHENTICATED")])
async def test_s124_sre_cannot_close_own_postmortem_review(env, api, who, status, code):
    svc = _svc(env)
    inc = _ended(env)
    await api.act("sre1", "PUT", _path(inc), {"sections": SECTIONS, "base_revision": 0}, status=200)
    for body in ({"action": "close", "revision": 1}, {"action": "return", "revision": 1, "reason": "tự trả lại"}):
        await api.act(who, "POST", _path(inc) + "/review", body, status=status, code=code)
        assert env.actions(REVIEW, "blocked")[-1].target == inc
    pm = svc.get(inc)
    assert pm.review_status == "in_review" and pm.reviews == []  # không có review nào được ghi
    assert env.actions(REVIEW, "ok") == []


async def test_s125_closed_postmortem_is_locked_until_lead_reopens(env, api):
    svc = _svc(env)
    inc = _ended(env)
    await api.act("sre1", "PUT", _path(inc), {"sections": SECTIONS, "base_revision": 0}, status=200)
    await api.act("lead1", "POST", _path(inc) + "/review", {"action": "close", "revision": 1}, status=200)
    for who, base in (("sre1", 1), ("sre2", 1), ("sre1", 0)):
        await api.act(who, "PUT", _path(inc), {"sections": SECTIONS | {"outcome": "sửa sau khi đóng"},
                                               "base_revision": base}, status=409, code="POSTMORTEM_CLOSED")
    pm = svc.get(inc)
    assert (pm.revision, pm.sections.outcome, pm.review_status) == (1, "o", "closed")
    # Mở lại bắt buộc lý do (422), có lý do thì SRE sửa tiếp được
    await api.act("lead1", "POST", _path(inc) + "/review", {"action": "reopen", "revision": 1}, status=422,
                  code="VALIDATION_ERROR")
    await api.act("lead1", "POST", _path(inc) + "/review", {"action": "reopen", "revision": 1, "reason": "bổ sung"},
                  status=200)
    await api.act("sre1", "PUT", _path(inc), {"sections": SECTIONS, "base_revision": 1}, status=200)
    assert svc.get(inc).review_status == "in_review"
