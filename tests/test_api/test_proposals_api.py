"""MVP-06 DoD qua HTTP với đăng nhập thật (cookie): SRE approve → 403; tự duyệt → 403; reject thiếu lý do → 422;
mọi lần gọi hành động đều có đúng 1 bản ghi audit (kể cả 401 / 422 bị chặn trước service)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.hitl.audit import AuditLog, set_audit_log
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway, get_proposal_service
from src.main import app
from src.models.incident import Alert
from src.services import auth
from src.services.incident_service import IncidentService, get_incident_service

PASSWORDS = {"sre1": "sre1-pass-123", "sre2": "sre2-pass-123", "lead1": "lead1-pass-123"}


@pytest.fixture(scope="module")
def hashes():
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


class Env:
    def __init__(self):
        self.audit = AuditLog()
        self.incidents = IncidentService()
        res = self.incidents.ingest(
            Alert(source="alertmanager", dedup_key="fp1", name="HighMemory", service="paymentservice")
        )
        self.incident_id = res.incident.id
        self.ex = FakeExecutor()
        self.svc = ProposalService(
            audit=self.audit,
            executor=self.ex,
            incidents=_IncidentServiceGateway(self.incidents),
            runner=lambda fn: fn(),
        )


@pytest.fixture
def env(monkeypatch, hashes):
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "test-secret-" + "x" * 32)
    e = Env()
    set_audit_log(e.audit)
    app.dependency_overrides[get_proposal_service] = lambda: e.svc
    app.dependency_overrides[get_incident_service] = lambda: e.incidents
    yield e
    app.dependency_overrides.clear()
    set_audit_log(None)


@pytest.fixture
async def clients(env):
    """Một client (cookie jar riêng) đã đăng nhập cho mỗi tài khoản, thêm `anon` chưa đăng nhập."""
    out = {}
    for user, pw in PASSWORDS.items():
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        r = await c.post("/api/v1/auth/login", json={"username": user, "password": pw})
        assert r.status_code == 200
        out[user] = c
    out["anon"] = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    yield out
    for c in out.values():
        await c.aclose()


async def pending(env, clients) -> str:
    r = await clients["sre1"].post(
        f"/api/v1/incidents/{env.incident_id}/proposals", json={"action": "rollout_restart", "target": "paymentservice"}
    )
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    r = await clients["sre1"].post(f"/api/v1/proposals/{pid}/submit")
    assert r.status_code == 200 and r.json()["status"] == "pending"
    return pid


# ---------------- DoD ----------------
async def test_sre_approve_is_403(env, clients):
    pid = await pending(env, clients)
    r = await clients["sre2"].post(f"/api/v1/proposals/{pid}/approve", json={"comment": "OK"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"


async def test_self_approval_is_403(env, clients):
    pid = await pending(env, clients)
    r = await clients["sre1"].post(f"/api/v1/proposals/{pid}/approve", json={})
    assert r.status_code == 403 and r.json()["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "ab"}])
async def test_reject_without_reason_is_422_and_audited(env, clients, body):
    pid = await pending(env, clients)
    before = len(env.audit)
    r = await clients["lead1"].post(f"/api/v1/proposals/{pid}/reject", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(env.audit) == before + 1
    rec = env.audit.records()[-1]
    assert (rec.actor, rec.action, rec.target, rec.outcome) == ("lead1", "proposal.reject", pid, "blocked")
    assert rec.detail["role"] == "lead"


async def test_every_action_call_is_audited_once(env, clients):
    pid = await pending(env, clients)
    calls = [
        (clients["anon"], f"/api/v1/proposals/{pid}/approve", {}),  # 401
        (clients["sre2"], f"/api/v1/proposals/{pid}/approve", {}),  # 403 role
        (clients["sre1"], f"/api/v1/proposals/{pid}/approve", {}),  # 403 SoD
        (clients["lead1"], f"/api/v1/proposals/{pid}/reject", {}),  # 422
        (clients["lead1"], "/api/v1/proposals/p_khong/approve", {}),  # 404
        (
            clients["lead1"],
            f"/api/v1/incidents/{env.incident_id}/proposals",
            {"action": "rollout_restart", "target": "x"},
        ),  # 403
        (clients["lead1"], f"/api/v1/proposals/{pid}/approve", {"comment": "OK"}),  # 200
        (clients["lead1"], f"/api/v1/proposals/{pid}/approve", {}),  # 409
    ]
    statuses = []
    for client, path, body in calls:
        before = len(env.audit)
        r = await client.post(path, json=body)
        statuses.append(r.status_code)
        new = env.audit.records()[before:]
        # Đúng 1 bản ghi của người gọi; approve thành công có thêm `executor.run` của system (thực thi nền).
        callers = [x for x in new if x.actor != "system"]
        assert len(callers) == 1, (path, r.status_code, [(x.actor, x.action) for x in new])
        assert all(x.action == "executor.run" for x in new if x.actor == "system")
    assert statuses == [401, 403, 403, 422, 404, 403, 200, 409]
    first = env.audit.records()[-(len(calls) + 1)]  # bản ghi của lần gọi 401 (sau nó có thêm executor.run)
    assert (first.actor, first.detail["code"]) == ("anonymous", "UNAUTHENTICATED")
    assert env.audit.verify() is None


async def test_happy_path_and_incident_detail(env, clients):
    pid = await pending(env, clients)
    r = await clients["lead1"].post(f"/api/v1/proposals/{pid}/approve", json={"comment": "OK"})
    assert r.status_code == 200 and r.json()["status"] == "executing"
    assert r.json()["recheck"] == {"policy": "pass", "dry_run": "pass", "reason": None}

    r = await clients["sre1"].get(f"/api/v1/proposals/{pid}")
    assert r.json()["status"] == "executed" and r.json()["approver"] == "lead1"

    detail = (await clients["sre1"].get(f"/api/v1/incidents/{env.incident_id}")).json()
    assert detail["status"] == "resolved"
    assert [p["id"] for p in detail["proposals"]] == [pid]
    kinds = [t["kind"] for t in detail["timeline"]]
    assert {"proposal_created", "proposal_submitted", "proposal_approved", "execution_finished"} <= set(kinds)


async def test_reject_happy_path(env, clients):
    pid = await pending(env, clients)
    r = await clients["lead1"].post(f"/api/v1/proposals/{pid}/reject", json={"reason": "scale không giải quyết leak"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert r.json()["reject_reason"] == "scale không giải quyết leak"


async def test_lead_cannot_create_or_submit(env, clients):
    r = await clients["lead1"].post(
        f"/api/v1/incidents/{env.incident_id}/proposals", json={"action": "rollout_restart", "target": "paymentservice"}
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"


async def test_create_on_unknown_incident_is_404(env, clients):
    r = await clients["sre1"].post(
        "/api/v1/incidents/inc-x/proposals", json={"action": "rollout_restart", "target": "a"}
    )
    assert r.status_code == 404


async def test_get_unknown_proposal_is_404(env, clients):
    assert (await clients["sre1"].get("/api/v1/proposals/p_khong")).status_code == 404


# ---------------- GET /audit ----------------
async def test_audit_endpoint_lists_newest_first_with_chain_ok(env, clients):
    await pending(env, clients)
    r = await clients["lead1"].get("/api/v1/audit?limit=3")
    assert r.status_code == 200
    body = r.json()
    assert body["chain_ok"] is True and body["broken_at"] is None
    ids = [i["id"] for i in body["items"]]
    assert ids == sorted(ids, reverse=True) and len(ids) == 3
    assert body["items"][0]["action"] == "proposal.submit"
    # login cũng được ghi audit (MVP-05 + F6)
    assert any(i["action"] == "auth.login" for i in (await clients["lead1"].get("/api/v1/audit")).json()["items"])


async def test_audit_endpoint_reports_tampering(env, clients):
    await pending(env, clients)
    env.audit._records[1] = env.audit._records[1].model_copy(update={"actor": "hacker"})
    body = (await clients["lead1"].get("/api/v1/audit")).json()
    assert body["chain_ok"] is False and body["broken_at"] == 2


async def test_audit_needs_login(env, clients):
    r = await clients["anon"].get("/api/v1/audit")
    assert r.status_code == 401


# ---------------- trang Phê duyệt: GET /proposals ----------------
async def test_list_proposals_reads_store_not_audit(env, clients):
    """Đề xuất đã gửi duyệt, mọi trạng thái trừ nháp, gửi gần nhất trước; SRE và Team Lead đều đọc được; route đọc
    không ghi audit; không phụ thuộc audit (xoá audit đi vẫn ra đủ)."""
    draft = (await clients["sre1"].post(f"/api/v1/incidents/{env.incident_id}/proposals",
                                        json={"action": "scale", "target": "paymentservice", "replicas": 2})).json()["id"]
    first = await pending(env, clients)
    await clients["lead1"].post(f"/api/v1/proposals/{first}/reject", json={"reason": "Chưa đủ bằng chứng"})
    second = await pending(env, clients)
    expected = [(second, "pending"), (first, "rejected")]
    audit_before = len(env.audit.records())
    for who in ("sre1", "lead1"):
        r = await clients[who].get("/api/v1/proposals")
        assert r.status_code == 200
        assert [(p["id"], p["status"]) for p in r.json()] == expected
    assert len(env.audit.records()) == audit_before  # route đọc không ghi audit
    assert draft not in {p["id"] for p in r.json()}
    assert (await clients["lead1"].get("/api/v1/proposals?limit=1")).json()[0]["id"] == second
    assert (await clients["anon"].get("/api/v1/proposals")).status_code == 401
    assert (await clients["lead1"].get("/api/v1/proposals?limit=0")).status_code == 422
    env.audit._records.clear()  # trước đây trang Phê duyệt suy đề xuất từ 1000 bản ghi audit cuối: giờ không cần
    r = await clients["lead1"].get("/api/v1/proposals")
    assert [(p["id"], p["status"]) for p in r.json()] == expected


async def test_list_proposals_expires_due(env, clients):
    """Đọc danh sách chạy luật hết hạn: đề xuất quá 15 phút ra `expired` ngay, không cần ai mở incident."""
    from datetime import timedelta

    pid = await pending(env, clients)
    real = env.svc._clock
    env.svc._clock = lambda: real() + timedelta(minutes=16)
    body = (await clients["lead1"].get("/api/v1/proposals")).json()
    assert [(p["id"], p["status"]) for p in body] == [(pid, "expired")]
    assert env.incidents.get_incident(env.incident_id).status == "expired"
    assert [r.action for r in env.audit.records()][-1] == "proposal.expire"
