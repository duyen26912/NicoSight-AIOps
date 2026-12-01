"""G5-03: post-mortem qua HTTP với đăng nhập thật. GET cho cả hai vai trò, PUT chỉ SRE; 409 khi incident chưa kết thúc
hoặc `base_revision` cũ; mọi lần gọi PUT có đúng 1 bản ghi audit `postmortem.save` (kể cả 401 / 403 / 409 / 422)."""

from __future__ import annotations

import re

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.hitl.audit import AuditLog, set_audit_log
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.main import app
from src.models.incident import Alert
from src.services import auth
from src.services.incident_service import IncidentService
from src.services.postmortem import MemoryStore, PostMortemService, get_postmortem_service

PASSWORDS = {"sre1": "sre1-pass-123", "sre2": "sre2-pass-123", "lead1": "lead1-pass-123"}
EVIL = "[bấm vào](http://evil.example) <script>alert(1)</script> ![x](http://evil.example/x.png) # tiêu đề"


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

    def open_incident(self, key: str, name: str = "HighErrorRate") -> str:
        res = self.incidents.ingest(Alert(source="alertmanager", dedup_key=key, name=name, service="cartservice",
                                          severity="critical", summary=name))
        return res.incident.id

    def resolve(self, key: str, name: str = "HighErrorRate") -> None:
        self.incidents.ingest(Alert(source="alertmanager", dedup_key=key, name=name, service="cartservice",
                                    severity="critical", status="resolved"), action="resolve")

    def actions(self, action: str = "postmortem.save") -> list:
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


def url(inc: str) -> str:
    return f"/api/v1/incidents/{inc}/postmortem"


async def test_draft_for_ended_incident_both_roles(env, clients):
    inc = env.open_incident("fp1")
    env.resolve("fp1")
    for user in ("sre1", "lead1"):
        r = await clients[user].get(url(inc))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "draft" and body["revision"] == 0 and body["saved_by"] is None
        assert set(body["sections"]) == {"timeline", "root_cause", "remediation", "outcome"}
        assert "incident_opened" in body["sections"]["timeline"]
        assert "Không có kết quả chẩn đoán" in body["sections"]["root_cause"]
        assert body["markdown"].startswith(f"# Post-mortem {inc}")


async def test_get_errors(env, clients):
    inc = env.open_incident("fp1")
    r = await clients["sre1"].get(url(inc))
    assert r.status_code == 409 and r.json()["error"]["code"] == "INCIDENT_NOT_ENDED"
    r = await clients["sre1"].get(url("inc-khong-co"))
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    r = await clients["anon"].get(url(inc))
    assert r.status_code == 401


async def test_sre_saves_revisions_and_conflict(env, clients):
    inc = env.open_incident("fp1")
    env.resolve("fp1")
    draft = (await clients["sre1"].get(url(inc))).json()
    sections = {**draft["sections"], "outcome": "Đã xử lý, SRE ghi chú thêm."}

    r = await clients["sre1"].put(url(inc), json={"sections": sections, "base_revision": 0})
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["status"] == "saved" and saved["revision"] == 1 and saved["saved_by"] == "sre1"
    assert (await clients["lead1"].get(url(inc))).json()["sections"]["outcome"] == "Đã xử lý, SRE ghi chú thêm."

    # sre2 sửa từ bản nháp cũ (revision 0) trong khi sre1 đã lưu → 409, không ghi đè
    r = await clients["sre2"].put(url(inc), json={"sections": draft["sections"], "base_revision": 0})
    assert r.status_code == 409 and r.json()["error"]["code"] == "POSTMORTEM_CONFLICT"
    r = await clients["sre2"].put(url(inc), json={"sections": sections | {"outcome": "v2"}, "base_revision": 1})
    assert r.status_code == 200 and r.json()["revision"] == 2 and r.json()["saved_by"] == "sre2"

    oks = [r for r in env.actions() if r.outcome == "ok"]
    assert [r.detail["revision"] for r in oks] == [1, 2] and all(len(r.detail["sha256"]) == 64 for r in oks)


async def test_save_on_running_incident_is_blocked(env, clients):
    inc = env.open_incident("fp1")
    body = {"sections": {"timeline": "a", "root_cause": "b", "remediation": "c", "outcome": "d"}, "base_revision": 0}
    r = await clients["sre1"].put(url(inc), json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "INCIDENT_NOT_ENDED"
    assert [(r.outcome, r.detail["code"]) for r in env.actions()] == [("blocked", "INCIDENT_NOT_ENDED")]


async def test_every_blocked_save_is_audited_once(env, clients):
    inc = env.open_incident("fp1")
    env.resolve("fp1")
    sections = {"timeline": "a", "root_cause": "b", "remediation": "c", "outcome": "d"}
    ok_body = {"sections": sections, "base_revision": 0}
    cases = [
        ("lead1", url(inc), ok_body, 403, "ROLE_FORBIDDEN"),
        ("anon", url(inc), ok_body, 401, "UNAUTHENTICATED"),
        ("sre1", url(inc), {"sections": sections}, 422, "VALIDATION_ERROR"),
        ("sre1", url(inc), {"sections": sections | {"extra": "x"}, "base_revision": 0}, 422, "VALIDATION_ERROR"),
        ("sre1", url(inc), {"sections": sections | {"outcome": "x" * 20_001}, "base_revision": 0}, 422,
         "VALIDATION_ERROR"),
        ("sre1", url("inc-khong-co"), ok_body, 404, "NOT_FOUND"),
    ]
    for i, (user, u, body, status, code) in enumerate(cases, start=1):
        r = await clients[user].put(u, json=body)
        assert r.status_code == status and r.json()["error"]["code"] == code, (user, r.text)
        blocked = env.actions()
        assert len(blocked) == i and blocked[-1].outcome == "blocked", (user, code)
    assert env.audit.verify() is None


async def test_external_text_cannot_inject_markdown(env, clients):
    inc = env.open_incident("fp1", name=EVIL)  # tên alert vào timeline ("Mở incident từ alertmanager: …")
    env.resolve("fp1", name=EVIL)
    body = (await clients["sre1"].get(url(inc))).json()
    md = body["markdown"]
    assert "evil.example" in body["sections"]["timeline"]  # chữ vẫn còn, chỉ bị escape
    assert "](http" not in md and "![" not in md
    assert not re.search(r"(?<!\\)<", md)
    assert "\n# tiêu đề" not in md
