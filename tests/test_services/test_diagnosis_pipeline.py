"""MVP-04: incident mới → chẩn đoán nền → đề xuất draft của agent; chống chạy trùng; kết quả cũ bị bỏ."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.datasources.base import TimeWindow
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert, Incident
from src.models.rca import Evidence, NoAction, RCAResult, Recommendation
from src.services.diagnosis_pipeline import DiagnosisPipeline, diagnose_timeout, incident_window
from src.services.incident_service import IncidentService

NOW = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


class FakeDS:
    def window(self) -> TimeWindow:
        return TimeWindow.last(timedelta(minutes=15), NOW)


def confident(incident_id: str, rec: Recommendation | None = None, **kw) -> RCAResult:
    return RCAResult(
        incident_id=incident_id,
        mode="live",
        root_cause="productcatalogservice",
        fault_type="delay",
        confidence="high",
        evidence=[
            Evidence(id="m-1", source="metrics", service="productcatalogservice", text="p99 tăng 10x"),
            Evidence(id="t-1", source="traces", service="productcatalogservice", text="span chậm"),
        ],
        propagation_path=["productcatalogservice", "frontend"],
        recommendation=rec,
        **kw,
    )


RESTART = Recommendation(action="rollout_restart", target="productcatalogservice", rationale="pod chậm")


def uncertain(incident_id: str) -> RCAResult:
    return RCAResult(incident_id=incident_id, mode="live", uncertain_reason="insufficient_sources")


class Env:
    def __init__(self, result=None, *, deferred=False, ds=True):
        self.incidents = IncidentService()
        self.audit = AuditLog()
        self.proposals = ProposalService(
            audit=self.audit,
            executor=FakeExecutor(),
            incidents=_IncidentServiceGateway(self.incidents),
            runner=lambda fn: fn(),
        )
        self.pending: list = []
        self.calls: list[dict] = []
        self.result = result

        def diagnose_fn(ds, *, incident_id, window, alerts, timeout_s):
            self.calls.append({"incident_id": incident_id, "window": window, "alerts": alerts, "timeout_s": timeout_s})
            r = self.result
            if isinstance(r, Exception):
                raise r
            return r(incident_id) if callable(r) else r

        self.pipeline = DiagnosisPipeline(
            self.incidents,
            self.proposals,
            (lambda: FakeDS()) if ds else (lambda: None),
            diagnose_fn=diagnose_fn,
            runner=self.pending.append if deferred else (lambda fn: fn()),
        )

    def open(self, service="productcatalogservice", key="fp1") -> str:
        res = self.incidents.ingest(Alert(source="alertmanager", dedup_key=key, name="HighLatency", service=service))
        return res.incident.id

    def run_pending(self):
        while self.pending:
            self.pending.pop(0)()


def test_confident_with_recommendation_creates_agent_draft_and_awaits_approval():
    env = Env(lambda i: confident(i, RESTART))
    inc_id = env.open()

    assert env.pipeline.on_incident_created(inc_id).outcome == "started"

    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "awaiting_approval"
    assert detail.rca.root_cause == "productcatalogservice"
    assert (detail.root_cause, detail.confidence) == ("productcatalogservice", "high")
    [p] = env.proposals.list_for_incident(inc_id)
    assert (p.status, p.created_by, p.action, p.target) == (
        "draft",
        "agent",
        "rollout_restart",
        "productcatalogservice",
    )
    assert p.dry_run is not None and p.dry_run.ok
    # G6-17: rationale là lý do hành động (không lặp "[confidence] root cause …"); căn cứ là ID bằng chứng + lúc chẩn đoán
    assert p.rationale and not p.rationale.startswith("[")
    assert set(p.evidence_ids) <= {e.id for e in detail.rca.evidence} and p.diagnosed_at == detail.rca.finished_at
    kinds = [e.kind for e in detail.timeline]
    assert kinds.index("diagnosis_started") < kinds.index("rca_completed") < kinds.index("proposal_created")
    assert env.calls[0]["alerts"][0].name == "HighLatency"


def test_uncertain_hands_over_to_sre_without_proposal():
    env = Env(uncertain)
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)

    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "uncertain"
    assert detail.rca.uncertain_reason == "insufficient_sources"
    assert detail.root_cause is None and detail.confidence == "uncertain"
    assert env.proposals.list_for_incident(inc_id) == []


def test_confident_without_recommendation_is_uncertain_status_but_keeps_rca():
    env = Env(lambda i: confident(i, None))
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)

    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "uncertain"
    assert detail.rca.confidence == "high"
    assert env.proposals.list_for_incident(inc_id) == []
    # G5-19: RCA thiếu cả gợi ý lẫn no_action (vd. lưu trước G5-19) → pipeline điền no_safe_action
    assert (detail.rca.no_action.reason, detail.rca.no_action.source) == ("no_safe_action", "system")
    assert "không có thao tác an toàn (no_safe_action)" in detail.timeline[-1].message


def test_confident_with_agent_no_action_keeps_it_and_says_why():
    na = NoAction(reason="network_path", explanation="Độ trễ trên đường mạng.", handoff="team network")
    env = Env(lambda i: confident(i, None, no_action=na))
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)

    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "uncertain"  # phương án A: giữ 9 trạng thái
    assert detail.rca.no_action == na
    assert detail.timeline[-1].message == (
        "Giao SRE: đã xác định nguyên nhân, không có thao tác an toàn (network_path)"
    )
    assert env.proposals.list_for_incident(inc_id) == []
    assert env.audit.records() == [] or all(r.action != "proposal.create" for r in env.audit.records())


def test_no_double_run_while_diagnosing():
    env = Env(lambda i: confident(i, RESTART), deferred=True)
    inc_id = env.open()

    assert env.pipeline.on_incident_created(inc_id).outcome == "started"
    assert env.incidents.get_incident(inc_id).status == "diagnosing"
    again = env.pipeline.trigger(inc_id, "SRE bấm lại")
    assert again.outcome == "busy" and again.incident.status == "diagnosing"
    assert len(env.pending) == 1

    env.run_pending()
    assert env.incidents.get_incident(inc_id).status == "awaiting_approval"
    assert len(env.calls) == 1


def test_rediagnose_same_action_reuses_live_proposal():
    env = Env(lambda i: confident(i, RESTART))
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)
    assert env.pipeline.trigger(inc_id, "chạy lại").outcome == "started"

    assert len(env.proposals.list_for_incident(inc_id)) == 1
    assert env.incidents.get_incident(inc_id).status == "awaiting_approval"


def test_incident_resolved_during_diagnosis_keeps_rca_but_not_status_or_proposal():
    env = Env(lambda i: confident(i, RESTART), deferred=True)
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)
    env.incidents.ingest(
        Alert(source="alertmanager", dedup_key="fp1", name="HighLatency", status="resolved"), "resolve"
    )

    env.run_pending()
    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "resolved"
    assert detail.rca is not None
    assert env.proposals.list_for_incident(inc_id) == []
    assert env.pipeline.trigger(inc_id, "chạy lại").outcome == "closed"


def test_stale_generation_is_ignored():
    env = Env(lambda i: confident(i, RESTART))
    inc_id = env.open()
    start = env.incidents.start_diagnosis(inc_id, "lần 1")
    # lần 1 kết thúc sai cách (vd. thread chết); incident được giải phóng rồi chạy lần 2
    env.incidents.set_diagnosis_status(inc_id, start.generation, "uncertain")
    start2 = env.incidents.start_diagnosis(inc_id, "lần 2")

    assert env.incidents.finish_diagnosis(inc_id, start.generation, uncertain(inc_id)) is None
    assert env.incidents.set_diagnosis_status(inc_id, start.generation, "uncertain") is False
    assert env.incidents.finish_diagnosis(inc_id, start2.generation, uncertain(inc_id)) == "diagnosing"


def test_diagnose_crash_ends_uncertain_not_stuck():
    env = Env(RuntimeError("prometheus chết"))
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)

    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "uncertain"
    assert detail.rca.uncertain_reason == "error"
    assert "prometheus chết" in detail.rca.summary


def test_agent_proposal_blocked_by_policy_ends_uncertain():
    bad = Recommendation(action="rollout_restart", target="Bad_Name")  # không phải tên Deployment hợp lệ
    env = Env(lambda i: confident(i, bad))
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)

    assert env.incidents.get_incident(inc_id).status == "uncertain"
    assert env.proposals.list_for_incident(inc_id) == []
    last = env.audit.records()[-1]
    assert (last.actor, last.action, last.outcome) == ("agent", "proposal.create", "blocked")
    rca = env.incidents.get_incident(inc_id).rca
    assert rca.recommendation is None
    assert (rca.no_action.reason, rca.no_action.source) == ("policy_blocked", "system")
    assert "Bad_Name" in rca.no_action.explanation


def test_without_datasource_auto_skips_but_manual_ends_uncertain():
    env = Env(lambda i: confident(i, RESTART), ds=False)
    inc_id = env.open()

    assert env.pipeline.on_incident_created(inc_id).outcome == "no_datasource"
    assert env.incidents.get_incident(inc_id).status == "new"

    assert env.pipeline.trigger(inc_id, "SRE chạy tay").outcome == "started"
    detail = env.incidents.get_incident(inc_id)
    assert detail.status == "uncertain" and detail.rca.uncertain_reason == "error"
    assert env.calls == []


def test_not_found():
    assert Env(uncertain).pipeline.trigger("inc-khong-co", "x").outcome == "not_found"


def _incident(opened_ago_min: float, last_alert_ago_min: float | None = None) -> Incident:
    last = opened_ago_min if last_alert_ago_min is None else last_alert_ago_min
    return Incident(opened_at=NOW - timedelta(minutes=opened_ago_min), last_alert_at=NOW - timedelta(minutes=last))


def test_incident_window_fresh_incident_ends_now_with_lookback():
    w = incident_window(_incident(1), FakeDS().window())
    assert (w.start, w.end) == (NOW - timedelta(minutes=11), NOW)


def test_incident_window_rediagnose_hours_later_stays_on_the_fault():
    inc = _incident(120, last_alert_ago_min=110)
    w = incident_window(inc, FakeDS().window())
    assert w.start == inc.opened_at - timedelta(minutes=10)
    assert w.end == inc.last_alert_at  # 20' sau start: phủ mọi alert, không trôi về "bây giờ"
    assert w.end < NOW - timedelta(minutes=100)


def test_incident_window_capped_at_60_minutes():
    w = incident_window(_incident(300, last_alert_ago_min=0), FakeDS().window())
    assert w.duration == timedelta(minutes=60)


@pytest.mark.parametrize(("opened_ago_s", "expected"), [(10, 150.0), (60, 110.0), (160, 30.0), (600, 150.0)])
def test_diagnose_timeout_targets_three_minutes_from_open(opened_ago_s, expected):
    inc = Incident(opened_at=NOW - timedelta(seconds=opened_ago_s))
    assert diagnose_timeout(inc, NOW) == expected


def test_runner_failure_does_not_leave_incident_diagnosing():
    env = Env(uncertain)

    def broken_runner(fn):
        raise RuntimeError("can't start new thread")

    env.pipeline._runner = broken_runner
    inc_id = env.open()
    assert env.pipeline.on_incident_created(inc_id).outcome == "error"
    assert env.incidents.get_incident(inc_id).status == "uncertain"


def test_stale_diagnosis_can_be_taken_over_and_late_result_dropped():
    clock = [0.0]
    env = Env(lambda i: confident(i, RESTART), deferred=True)
    env.incidents = env.pipeline.incidents = IncidentService(stale_diagnosis_s=360, clock=lambda: clock[0])
    env.proposals.incidents = _IncidentServiceGateway(env.incidents)
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)
    hung = env.pending.pop()  # lần 1 treo

    clock[0] = 100.0
    assert env.pipeline.trigger(inc_id, "thử lại").outcome == "busy"
    clock[0] = 400.0
    assert env.pipeline.trigger(inc_id, "thử lại").outcome == "started"
    env.run_pending()
    assert env.incidents.get_incident(inc_id).status == "awaiting_approval"

    env.result = uncertain
    hung()  # lần 1 trả về muộn: bị bỏ
    assert env.incidents.get_incident(inc_id).status == "awaiting_approval"
    assert env.incidents.get_incident(inc_id).rca.confidence == "high"


def test_rediagnose_blocked_while_proposal_pending():
    env = Env(lambda i: confident(i, RESTART))
    inc_id = env.open()
    env.pipeline.on_incident_created(inc_id)
    [p] = env.proposals.list_for_incident(inc_id)
    env.proposals.submit(p.id, "sre1", "sre")

    res = env.pipeline.trigger(inc_id, "chạy lại")
    assert res.outcome == "pending_proposal"
    assert res.incident.status == "awaiting_approval"
    assert len(env.calls) == 1
