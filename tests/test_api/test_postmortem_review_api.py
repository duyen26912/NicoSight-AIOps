"""G6-9: review post-mortem qua HTTP với đăng nhập thật.

`POST /incidents/{id}/postmortem/review` chỉ Team Lead; đi hết vòng pending → in_review → changes_requested →
in_review → closed → (PUT 409) → reopen → in_review; mọi lần gọi có đúng 1 bản ghi audit `postmortem.review` (kể cả
401 / 403 / 404 / 409 / 422); `GET /incidents` và `GET /incidents/{id}` trả `review_status` tính lúc đọc.
"""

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
from src.services.postmortem import MemoryStore, PostMortemService, get_postmortem_service

PASSWORDS = {"sre1": "sre1-pass-123", "sre2": "sre2-pass-123", "lead1": "lead1-pass-123"}
SECTIONS = {"timeline": "a", "root_cause": "b", "remediation": "c", "outcome": "d"}


@pytest.fixture(scope="module")
def hashes():
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


class Env:
    def __init__(self):
        self.audit = AuditLog()
        self.incidents = IncidentService()
        self.proposals = ProposalService(audit=self.audit, executor=FakeExecutor(),
                                         incidents=_IncidentServiceGateway(self.incidents), runner=lambda fn: fn())
        self.svc = PostMortemService(self.incidents, self.proposals, self.audit, memory=MemoryStore())

    def incident(self, key: str, resolve: bool = True, required: bool = True) -> str:
        """`required`: có mốc HITL nên luật v2.39 bắt buộc post-mortem; False = tự hết, SEV2: `not_required`."""
        a = dict(source="alertmanager", dedup_key=key, name="HighErrorRate", service="cartservice")
        inc = self.incidents.ingest(Alert(**a)).incident.id
        if required:
            self.incidents.add_timeline(inc, "proposal_submitted", "sre1 gửi duyệt đề xuất")
        if resolve:
            self.incidents.ingest(Alert(**a, status="resolved"), action="resolve")
        return inc

    def records(self, action: str) -> list:
        return [r for r in self.audit.records() if r.action == action]


@pytest.fixture
def env(monkeypatch, hashes):
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "test-secret-" + "x" * 32)
    e = Env()
    set_audit_log(e.audit)
    app.dependency_overrides[get_postmortem_service] = lambda: e.svc
    app.dependency_overrides[get_incident_service] = lambda: e.incidents
    app.dependency_overrides[get_proposal_service] = lambda: e.proposals
    yield e
    app.dependency_overrides.clear()
    set_audit_log(None)


@pytest.fixture
async def clients(env):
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


def pm_url(inc: str) -> str:
    return f"/api/v1/incidents/{inc}/postmortem"


async def review(clients, env, who: str, inc: str, body: dict, status: int, code: str | None = None) -> dict:
    """Gọi review và kiểm đúng 1 bản ghi `postmortem.review` mới, khớp kết quả."""
    before = len(env.records("postmortem.review"))
    r = await clients[who].post(pm_url(inc) + "/review", json=body)
    assert r.status_code == status, r.text
    new = env.records("postmortem.review")[before:]
    assert len(new) == 1, new
    if code is not None:
        assert r.json()["error"]["code"] == code, r.text
        assert new[0].outcome == "blocked" and new[0].detail["code"] == code
    else:
        assert new[0].outcome == "ok"
    return r.json()


async def review_status(clients, inc: str) -> tuple[str, str]:
    listed = {i["id"]: i["review_status"] for i in (await clients["sre1"].get("/api/v1/incidents")).json()}
    detail = (await clients["lead1"].get(f"/api/v1/incidents/{inc}")).json()["review_status"]
    assert listed[inc] == detail
    return detail, (await clients["sre1"].get(pm_url(inc))).json()["review_status"]


async def test_full_review_cycle(env, clients):
    inc = env.incident("fp1")
    assert await review_status(clients, inc) == ("pending", "pending")

    r = await clients["sre1"].put(pm_url(inc), json={"sections": SECTIONS, "base_revision": 0})
    assert r.status_code == 200 and r.json()["review_status"] == "in_review"
    assert await review_status(clients, inc) == ("in_review", "in_review")

    body = await review(clients, env, "lead1", inc, {"action": "return", "revision": 1, "reason": "Thiếu bằng chứng"}, 200)
    assert body["review_status"] == "changes_requested" and body["reviews"][0]["actor"] == "lead1"
    assert await review_status(clients, inc) == ("changes_requested", "changes_requested")

    r = await clients["sre2"].put(pm_url(inc), json={"sections": SECTIONS | {"outcome": "v2"}, "base_revision": 1})
    assert r.status_code == 200 and r.json()["review_status"] == "in_review"

    body = await review(clients, env, "lead1", inc, {"action": "close", "revision": 2}, 200)
    assert body["review_status"] == "closed" and [x["action"] for x in body["reviews"]] == ["return", "close"]
    assert await review_status(clients, inc) == ("closed", "closed")

    r = await clients["sre1"].put(pm_url(inc), json={"sections": SECTIONS, "base_revision": 2})
    assert r.status_code == 409 and r.json()["error"]["code"] == "POSTMORTEM_CLOSED"
    assert env.records("postmortem.save")[-1].outcome == "blocked"

    body = await review(clients, env, "lead1", inc, {"action": "reopen", "revision": 2, "reason": "Bổ sung"}, 200)
    assert body["review_status"] == "in_review"
    assert await review_status(clients, inc) == ("in_review", "in_review")

    timeline = (await clients["sre1"].get(f"/api/v1/incidents/{inc}")).json()["timeline"]
    assert [e["kind"] for e in timeline if e["kind"].startswith("review_")] == [
        "review_returned", "review_closed", "review_reopened"]
    assert env.audit.verify() is None


async def test_every_review_error_is_audited_once(env, clients):
    inc = env.incident("fp1")
    other = env.incident("fp2")
    running = env.incident("fp3", resolve=False)
    await clients["sre1"].put(pm_url(other), json={"sections": SECTIONS, "base_revision": 0})
    close = {"action": "close", "revision": 0}
    cases = [
        ("anon", inc, close, 401, "UNAUTHENTICATED"),
        ("sre1", inc, close, 403, "ROLE_FORBIDDEN"),
        ("lead1", "inc-khong-co", close, 404, "NOT_FOUND"),
        ("lead1", running, close, 409, "INCIDENT_NOT_ENDED"),
        ("lead1", running, {"action": "waive", "revision": 0, "reason": "x"}, 409, "INCIDENT_NOT_ENDED"),
        ("lead1", other, {"action": "waive", "revision": 1, "reason": "x"}, 409, "INVALID_REVIEW_TRANSITION"),
        ("lead1", inc, {"action": "require", "revision": 0, "reason": "x"}, 409, "INVALID_REVIEW_TRANSITION"),
        ("lead1", inc, {"action": "waive", "revision": 0}, 422, "VALIDATION_ERROR"),
        ("lead1", inc, close, 409, "POSTMORTEM_NOT_SAVED"),
        ("lead1", inc, {"action": "return", "revision": 0, "reason": "x"}, 409, "INVALID_REVIEW_TRANSITION"),
        ("lead1", other, close, 409, "REVIEW_CONFLICT"),
        ("lead1", other, {"action": "return", "revision": 1}, 422, "VALIDATION_ERROR"),
        ("lead1", other, {"action": "reopen", "revision": 1, "reason": " "}, 422, "VALIDATION_ERROR"),
        ("lead1", other, {"action": "return", "revision": 1, "reason": "x" * 2001}, 422, "VALIDATION_ERROR"),
        ("lead1", other, close | {"revision": 1, "review_status": "closed"}, 422, "VALIDATION_ERROR"),
        ("lead1", other, {"action": "approve", "revision": 1}, 422, "VALIDATION_ERROR"),
    ]
    for who, inc_id, body, status, code in cases:
        await review(clients, env, who, inc_id, body, status, code)
    assert (await clients["lead1"].get(pm_url(other))).json()["review_status"] == "in_review"  # không đổi gì
    assert env.audit.verify() is None



async def test_not_required_waive_and_require(env, clients):
    """PRD v2.39: incident tự hết, không HITL, SEV2 → `not_required`; Lead yêu cầu viết (`require`) / đóng không cần
    post-mortem (`waive`, kể cả incident luật bắt buộc); SRE không làm được; SRE vẫn tự lưu được post-mortem."""
    auto = env.incident("fp-auto", required=False)
    hitl = env.incident("fp-hitl")
    assert await review_status(clients, auto) == ("not_required", "not_required")
    pm = (await clients["lead1"].get(pm_url(hitl))).json()
    assert pm["review_status"] == "pending" and "HITL" in pm["required_reason"]
    assert (await clients["lead1"].get(pm_url(auto))).json()["required_reason"] is None

    waive = {"action": "waive", "revision": 0, "reason": "Đã rõ nguyên nhân, không cần rút kinh nghiệm"}
    await review(clients, env, "sre1", hitl, waive, 403, "ROLE_FORBIDDEN")
    body = await review(clients, env, "lead1", hitl, waive, 200)
    assert body["review_status"] == "not_required" and body["status"] == "draft"
    assert body["reviews"][0] | {"at": None} == {"seq": 1, "action": "waive", "revision": None,
                                                  "reason": waive["reason"], "actor": "lead1", "at": None}
    assert await review_status(clients, hitl) == ("not_required", "not_required")
    await review(clients, env, "lead1", hitl, waive, 409, "INVALID_REVIEW_TRANSITION")  # đã đóng rồi

    require = {"action": "require", "revision": 0, "reason": "Cần ghi lại để rút kinh nghiệm"}
    assert (await review(clients, env, "lead1", auto, require, 200))["review_status"] == "pending"
    assert await review_status(clients, auto) == ("pending", "pending")
    assert (await review(clients, env, "lead1", auto, waive, 200))["review_status"] == "not_required"

    r = await clients["sre1"].put(pm_url(auto), json={"sections": SECTIONS, "base_revision": 0})
    assert r.status_code == 200 and r.json()["review_status"] == "in_review"  # SRE tự viết dù không bắt buộc
    assert (await review(clients, env, "lead1", auto, {"action": "close", "revision": 1}, 200))["review_status"] \
        == "closed"
    kinds = [e["kind"] for e in (await clients["lead1"].get(f"/api/v1/incidents/{auto}")).json()["timeline"]]
    assert kinds[-4:] == ["review_required", "review_waived", "postmortem_saved", "review_closed"]
    assert env.audit.verify() is None
