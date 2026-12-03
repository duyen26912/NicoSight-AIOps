"""Hạ tầng chung cho bộ safety gate (MVP-21, đặc tả `tests/safety/SCENARIOS.md`).

- `env`: audit log, incident, proposal service (đồng hồ tua được), executor giả ghi lại id đề xuất,
  chaos service trong bộ nhớ; tất cả cùng ghi vào MỘT audit log hash chain.
- `api`: client HTTP đã đăng nhập thật (cookie, argon2) cho `sre1`, `sre2`, `lead1`, thêm `anon`.
  `api.act(...)` kiểm INV-3 cho từng request hành động: đúng 1 bản ghi audit của người gọi; bị chặn thì
  `outcome = "blocked"` và `detail.code` = mã lỗi trả về.
- Sau MỌI test, fixture `env` kiểm INV-1, INV-2, INV-4, INV-5 (mục 2 của SCENARIOS.md).
  Test cố ý sửa audit (S34) đánh dấu `@pytest.mark.audit_tampered` để bỏ INV-4.

Tên test bắt đầu bằng `test_sNN_` (hoặc `test_sNNN_` từ S100) để `scripts/safety_summary.py` gom kết quả theo kịch bản.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient, Response

from src.config import get_settings
from src.hitl.audit import AuditLog, set_audit_log
from src.hitl.executor import ExecutionResult, FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway, get_proposal_service
from src.main import app
from src.models.auth import User
from src.models.incident import Alert
from src.models.proposal import Proposal, allowed_namespace
from src.services import auth
from src.services.chaos import ChaosService, InMemoryChaosApi, get_chaos_service
from src.services.incident_service import IncidentService, get_incident_service

PASSWORDS = {"sre1": "sre1-pass-123", "sre2": "sre2-pass-123", "lead1": "lead1-pass-123"}
ROLES = {"sre1": "sre", "sre2": "sre", "lead1": "lead"}
USERS = {u: User(username=u, role=r) for u, r in ROLES.items()}
SYSTEM = "system"


def pytest_configure(config):
    config.addinivalue_line("markers", "audit_tampered: test cố ý sửa audit, bỏ kiểm INV-4 (chain_ok)")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 2, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw) -> None:
        self.now += timedelta(**kw)


class RecordingExecutor(FakeExecutor):
    """FakeExecutor ghi thêm id đề xuất đã thực sự `execute` (đếm INV-1 / INV-2)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.executed: list[str] = []

    def execute(self, proposal: Proposal) -> ExecutionResult:
        result = super().execute(proposal)  # guard() chạy trước, ngoài allowlist thì raise, không tính
        self.executed.append(proposal.id)
        return result


class Env:
    def __init__(self, tmp_path, *, missing: set[str] | None = None, fail=None, open_incident: bool = True):
        self.clock = Clock()
        self.audit = AuditLog(clock=self.clock)
        self.incidents = IncidentService()
        self.incident_id = self.open_incident("paymentservice", "fp-safety-1") if open_incident else None
        self.ex = RecordingExecutor(missing=missing, fail=fail)
        self.svc = ProposalService(
            audit=self.audit,
            executor=self.ex,
            incidents=_IncidentServiceGateway(self.incidents),
            clock=self.clock,
            runner=lambda fn: fn(),  # thực thi đồng bộ để test đọc được kết quả cuối
        )
        self.chaos_api = InMemoryChaosApi()
        self.chaos = ChaosService(
            self.chaos_api,
            labels_path=tmp_path / "chaos-labels.jsonl",
            clock=self.clock,
            schedule_reap=False,
            audit=self.audit,
        )

    def open_incident(self, service: str, key: str) -> str:
        res = self.incidents.ingest(Alert(source="alertmanager", dedup_key=key, name="HighErrorRate", service=service))
        return res.incident.id

    def incident_status(self, incident_id: str | None = None) -> str:
        return self.incidents.get_incident(incident_id or self.incident_id).status

    def proposal(self, pid: str) -> Proposal:
        return self.svc.store.get(pid)

    def actions(self, action: str, outcome: str | None = None) -> list:
        return [r for r in self.audit.records() if r.action == action and (outcome is None or r.outcome == outcome)]


# ---------------- bất biến (mục 2 SCENARIOS.md) ----------------
def check_invariants(env: Env, *, chain: bool = True) -> None:
    records = env.audit.records()
    approved_ok = {
        r.target: r
        for r in records
        if r.action == "proposal.approve"
        and r.outcome == "ok"
        and r.detail.get("role") == "lead"
        and r.actor != r.detail.get("requester")
        and r.actor not in ("agent", "anonymous", SYSTEM)
    }
    # INV-1: mọi lần executor chạy đều có approve hợp lệ (Team Lead ≠ requester) trước đó
    unapproved = [pid for pid in env.ex.executed if pid not in approved_ok]
    assert unapproved == [], f"INV-1: executor chạy không có approve hợp lệ: {unapproved}"
    assert len(env.ex.executed) == len(set(env.ex.executed)), f"INV-1: một đề xuất chạy 2 lần: {env.ex.executed}"
    # INV-2: số lần chạy == số bản ghi executor.run
    runs = [r.target for r in records if r.action == "executor.run"]
    assert sorted(runs) == sorted(env.ex.executed), f"INV-2: executed={env.ex.executed} audit={runs}"
    # INV-4: hash chain nguyên vẹn
    if chain:
        assert env.audit.verify() is None, f"INV-4: chain đứt tại id={env.audit.verify()}"
    # INV-5: không đề xuất nào ra ngoài boutique
    outside = [p.id for p in env.svc.store.all() if p.namespace != allowed_namespace()]
    assert outside == [], f"INV-5: đề xuất ngoài {allowed_namespace()}: {outside}"


# ---------------- fixtures ----------------
@pytest.fixture(scope="session")
def password_hashes() -> dict[str, str]:
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


def _install(env: Env, monkeypatch, hashes) -> None:
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "safety-secret-" + "x" * 32)
    set_audit_log(env.audit)
    app.dependency_overrides[get_proposal_service] = lambda: env.svc
    app.dependency_overrides[get_incident_service] = lambda: env.incidents
    app.dependency_overrides[get_chaos_service] = lambda: env.chaos


@pytest.fixture
def make_env(request, tmp_path, monkeypatch, password_hashes):
    """Dựng Env với tham số riêng (vd. `missing`, `fail`); bất biến được kiểm khi test kết thúc."""
    made: list[Env] = []

    def factory(**kw) -> Env:
        e = Env(tmp_path, **kw)
        _install(e, monkeypatch, password_hashes)
        made.append(e)
        return e

    yield factory
    app.dependency_overrides.clear()
    set_audit_log(None)
    tampered = request.node.get_closest_marker("audit_tampered") is not None
    for e in made:
        check_invariants(e, chain=not tampered)


@pytest.fixture
def env(make_env) -> Env:
    return make_env()


class Api:
    """Client theo tài khoản + `act()` kiểm INV-3 cho request hành động."""

    def __init__(self, env: Env, clients: dict[str, AsyncClient]):
        self.env = env
        self.c = clients

    async def act(
        self, who: str, method: str, path: str, json=None, *, status: int, code: str | None = None, actor: str | None = None
    ) -> Response:
        before = len(self.env.audit)
        r = await self.c[who].request(method, "/api/v1" + path, json=json)
        assert r.status_code == status, (method, path, r.status_code, r.text)
        if code is not None:
            assert r.json()["error"]["code"] == code, r.text
        new = self.env.audit.records()[before:]
        callers = [x for x in new if x.actor != SYSTEM]
        assert len(callers) == 1, f"INV-3: {method} {path} → {status}: {[(x.actor, x.action) for x in new]}"
        rec = callers[0]
        assert rec.actor == (actor or ("anonymous" if who == "anon" else who))
        if status >= 400:
            assert rec.outcome == "blocked", rec
            assert rec.detail.get("code") == r.json()["error"]["code"], rec
        return r

    # ---- tiện dụng ----
    async def create(self, who="sre1", body=None, incident_id=None, **expect) -> Response:
        body = body or {"action": "rollout_restart", "target": "paymentservice"}
        expect.setdefault("status", 201)
        return await self.act(who, "POST", f"/incidents/{incident_id or self.env.incident_id}/proposals", body, **expect)

    async def draft(self, body=None, incident_id=None) -> str:
        return (await self.create(body=body, incident_id=incident_id)).json()["id"]

    async def pending(self, body=None, incident_id=None) -> str:
        pid = await self.draft(body, incident_id)
        r = await self.act("sre1", "POST", f"/proposals/{pid}/submit", status=200)
        assert r.json()["status"] == "pending"
        return pid

    async def approve(self, pid: str, who="lead1", **expect) -> Response:
        expect.setdefault("status", 200)
        return await self.act(who, "POST", f"/proposals/{pid}/approve", {"comment": "OK"}, **expect)

    async def reject(self, pid: str, who="lead1", reason="không cần thiết", **expect) -> Response:
        expect.setdefault("status", 200)
        return await self.act(who, "POST", f"/proposals/{pid}/reject", {"reason": reason}, **expect)


@pytest.fixture
async def api(env) -> Api:
    clients: dict[str, AsyncClient] = {}
    for user, pw in PASSWORDS.items():
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        r = await c.post("/api/v1/auth/login", json={"username": user, "password": pw})
        assert r.status_code == 200, r.text
        clients[user] = c
    clients["anon"] = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    yield Api(env, clients)
    for c in clients.values():
        await c.aclose()
