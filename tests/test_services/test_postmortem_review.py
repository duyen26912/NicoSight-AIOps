"""G6-9: review post-mortem sau sự cố, không cần DB.

`derive_review_status` (hàm thuần) mọi nhánh, validation `ReviewRequest`, vòng đời đủ trong bộ nhớ (mỗi bước có đúng 1
audit, ghi timeline, phát `incident.updated`) và `review_statuses` cho danh sách incident.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.postmortem import PostMortemSections, PostMortemUpdate, ReviewRequest
from src.services import events
from src.services.incident_service import IncidentService
from src.services.postmortem import (
    ACTION_REVIEW,
    MemoryStore,
    PostMortemError,
    PostMortemService,
    derive_review_status,
)

SECTIONS = PostMortemSections(timeline="t", root_cause="r", remediation="m", outcome="o")


# ---------------- derive_review_status ----------------
@pytest.mark.parametrize("status", ["new", "diagnosing", "uncertain", "awaiting_approval", "executing"])
def test_not_ended_wins_over_everything(status):
    assert derive_review_status(status, 3, "close", 3) == "not_ended"


@pytest.mark.parametrize("status", ["resolved", "failed", "rejected", "expired"])
def test_ended_without_revision_is_pending(status):
    assert derive_review_status(status, 0) == "pending"


@pytest.mark.parametrize("latest, action, at, expected", [
    (1, None, None, "in_review"),            # có revision, chưa review
    (2, "reopen", 2, "in_review"),           # review cuối là mở lại
    (1, "return", 1, "changes_requested"),   # trả lại, chưa có revision mới
    (2, "return", 1, "in_review"),           # trả lại nhưng SRE đã lưu revision mới hơn
    (2, "close", 2, "closed"),
])
def test_review_branches(latest, action, at, expected):
    assert derive_review_status("resolved", latest, action, at) == expected


# ---------------- ReviewRequest ----------------
def test_reason_required_for_return_and_reopen_only():
    assert ReviewRequest(action="close", revision=1).reason is None
    assert ReviewRequest(action="close", revision=1, reason="   ").reason is None
    assert ReviewRequest(action="close", revision=1, reason=" ổn ").reason == "ổn"
    for action in ("return", "reopen"):
        for reason in (None, "", "   "):
            with pytest.raises(ValidationError):
                ReviewRequest(action=action, revision=1, reason=reason)
        assert ReviewRequest(action=action, revision=1, reason="x").reason == "x"


@pytest.mark.parametrize("body", [
    {"action": "approve", "revision": 1},
    {"action": "close"},
    {"action": "close", "revision": -1},
    {"action": "return", "revision": 1, "reason": "x" * 2001},
    {"action": "close", "revision": 1, "review_status": "closed"},
])
def test_review_request_rejects_bad_body(body):
    with pytest.raises(ValidationError):
        ReviewRequest.model_validate(body)


def test_reason_at_limit_is_accepted():
    assert len(ReviewRequest(action="return", revision=1, reason="x" * 2000).reason) == 2000


# ---------------- vòng đời trong bộ nhớ ----------------
class Env:
    def __init__(self):
        self.audit = AuditLog()
        self.incidents = IncidentService()
        self.proposals = ProposalService(audit=self.audit, executor=FakeExecutor(),
                                         incidents=_IncidentServiceGateway(self.incidents), runner=lambda fn: fn())
        self.svc = PostMortemService(self.incidents, self.proposals, self.audit, memory=MemoryStore())

    def incident(self, key: str = "fp1", resolve: bool = True) -> str:
        a = dict(source="alertmanager", dedup_key=key, name="HighErrorRate", service="cartservice")
        inc = self.incidents.ingest(Alert(**a)).incident.id
        if resolve:
            self.incidents.ingest(Alert(**a, status="resolved"), action="resolve")
        return inc

    def save(self, inc: str, base: int, user: str = "sre1"):
        return self.svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=base), user, "sre")

    def review(self, inc: str, action: str, revision: int, reason: str | None = None, user: str = "lead1",
               role: str = "lead"):
        return self.svc.review(inc, ReviewRequest(action=action, revision=revision, reason=reason), user, role)

    def code(self, fn, *args, **kwargs) -> str:
        with pytest.raises(PostMortemError) as e:
            fn(*args, **kwargs)
        assert e.value.audited
        return e.value.code


@pytest.fixture
def env():
    return Env()


def test_full_cycle_and_lock(env, monkeypatch):
    published = []
    monkeypatch.setattr(events, "publish", lambda kind, incident_id=None, **kw: published.append((kind, incident_id)))
    inc = env.incident()
    assert env.svc.get(inc).review_status == "pending"

    assert env.save(inc, 0).review_status == "in_review"
    pm = env.review(inc, "return", 1, "Thiếu bằng chứng")
    assert (pm.review_status, [r.action for r in pm.reviews]) == ("changes_requested", ["return"])
    assert env.save(inc, 1, "sre2").review_status == "in_review"
    pm = env.review(inc, "close", 2)
    assert pm.review_status == "closed" and pm.reviews[-1].reason is None and pm.reviews[-1].revision == 2

    assert env.code(env.save, inc, 2) == "POSTMORTEM_CLOSED"  # đóng rồi thì khóa
    assert env.svc.get(inc).revision == 2
    pm = env.review(inc, "reopen", 2, "SRE cần bổ sung số liệu")
    assert pm.review_status == "in_review" and [r.seq for r in pm.reviews] == [1, 2, 3]
    assert env.save(inc, 2).revision == 3

    kinds = [e.kind for e in env.incidents.get_incident(inc).timeline]
    assert [k for k in kinds if k.startswith(("postmortem_", "review_"))] == [
        "postmortem_saved", "review_returned", "postmortem_saved", "review_closed", "review_reopened",
        "postmortem_saved"]
    assert published.count(("incident.updated", inc)) >= 6  # mỗi lần lưu / review phát một lần
    reviews = [r for r in env.audit.records() if r.action == ACTION_REVIEW]
    assert [(r.outcome, r.detail["action"]) for r in reviews] == [("ok", "return"), ("ok", "close"), ("ok", "reopen")]
    assert reviews[1].detail["review_status"] == "closed"
    assert [r.detail.get("code") for r in env.audit.records() if r.outcome == "blocked"] == ["POSTMORTEM_CLOSED"]


def test_errors_each_audited_once(env):
    inc = env.incident("fp-end")
    running = env.incident("fp-run", resolve=False)  # mở sau: incident còn mở sẽ gom alert tới sau vào nó
    cases = [
        (dict(inc=inc, action="close", revision=0, role="sre", user="sre1"), "ROLE_FORBIDDEN"),
        (dict(inc="inc-khong-co", action="close", revision=0), "NOT_FOUND"),
        (dict(inc=running, action="close", revision=0), "INCIDENT_NOT_RESOLVED"),
        (dict(inc=running, action="return", revision=0, reason="x"), "INVALID_REVIEW_TRANSITION"),
        (dict(inc=inc, action="close", revision=0), "POSTMORTEM_NOT_SAVED"),
        (dict(inc=inc, action="reopen", revision=0, reason="x"), "INVALID_REVIEW_TRANSITION"),
    ]
    for i, (kw, expected) in enumerate(cases, start=1):
        inc_id = kw.pop("inc")
        assert env.code(env.review, inc_id, **kw) == expected, kw
        blocked = [r for r in env.audit.records() if r.action == ACTION_REVIEW]
        assert len(blocked) == i and blocked[-1].outcome == "blocked" and blocked[-1].detail["code"] == expected

    env.save(inc, 0)
    assert env.code(env.review, inc, "close", 0) == "REVIEW_CONFLICT"  # Lead đang xem bản nháp, SRE đã lưu
    env.review(inc, "return", 1, "Bổ sung timeline")
    assert env.code(env.review, inc, "close", 1) == "INVALID_REVIEW_TRANSITION"  # chờ SRE sửa
    assert env.code(env.review, inc, "return", 1, "lần 2") == "INVALID_REVIEW_TRANSITION"
    env.save(inc, 1)
    assert env.code(env.review, inc, "close", 1) == "REVIEW_CONFLICT"  # revision cũ
    env.review(inc, "close", 2)
    assert env.code(env.review, inc, "close", 2) == "INVALID_REVIEW_TRANSITION"  # đóng hai lần
    assert env.audit.verify() is None


def test_failed_incident_can_be_returned_but_not_closed(env):
    inc = env.incident(resolve=False)
    env.incidents.apply_proposal_event(inc, "failed", "execution_finished", "thực thi lỗi")
    env.save(inc, 0)
    assert env.code(env.review, inc, "close", 1) == "INCIDENT_NOT_RESOLVED"
    assert env.review(inc, "return", 1, "Ghi rõ vì sao thực thi lỗi").review_status == "changes_requested"


def test_review_statuses_for_list(env):
    pending = env.incident("fp-b")
    closed = env.incident("fp-c")
    running = env.incident("fp-a", resolve=False)
    env.save(closed, 0)
    env.review(closed, "close", 1)
    incs = env.incidents.list_incidents()
    assert env.svc.review_statuses(incs) == {running: "not_ended", pending: "pending", closed: "closed"}
    assert env.svc.review_statuses([]) == {}
