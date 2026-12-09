"""G5-01 (PRD E.7): thông báo incident ra Slack — chỉ thông báo, không nút duyệt; lọc severity; escape; sau commit."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from src.config import Settings
from src.datasources.base import TimeWindow
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.rca import Evidence, RCAResult, Recommendation
from src.services.diagnosis_pipeline import DiagnosisPipeline
from src.services.incident_service import IncidentService
from src.services.notify import (
    CHANNEL_FACTORIES,
    IncidentNotice,
    NotificationService,
    NotifyError,
    SlackWebhookNotifier,
    build_notifiers,
    format_slack,
    slack_escape,
)

HOOK = "https://hooks.slack.com/services/T000/B000/SECRETTOKEN"
AT = datetime(2026, 12, 2, 3, 4, 5, tzinfo=UTC)


def notice(kind="opened", severity="critical", **kw) -> IncidentNotice:
    base = dict(
        kind=kind,
        incident_id="inc-1",
        severity=severity,
        status="new",
        services=("cartservice",),
        alert_count=1,
        first_alert="HighErrorRate",
        at=AT,
    )
    return IncidentNotice(**(base | kw))


def _texts(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


# ---------------- nội dung ----------------
def _block_types(payload: dict) -> set[str]:
    blocks = payload["blocks"] + [b for a in payload.get("attachments", []) for b in a["blocks"]]
    return {b["type"] for b in blocks}


def test_slack_payload_is_concise_card_with_env_and_dashboard_link_but_no_buttons():
    payload = format_slack(notice(), env="testing", dashboard_url="https://aiops.example.dev/")

    assert payload["text"] == "[testing] Incident mới: inc-1 (critical)"
    assert _block_types(payload) <= {"section", "context"}
    raw = _texts(payload)
    assert '"actions"' not in raw and "button" not in raw  # chỉ thông báo: duyệt qua dashboard + HITL
    assert "<https://aiops.example.dev/incidents/inc-1|inc-1>" in payload["blocks"][0]["text"]["text"]
    [card] = payload["attachments"]
    assert card["color"] == "#E01E5A"  # critical → đỏ
    body = card["blocks"][0]["text"]["text"]
    assert body.splitlines() == ["*cartservice* · critical · 1 alert", "_HighErrorRate_"]
    assert "testing" in card["blocks"][1]["elements"][0]["text"]
    assert payload["unfurl_links"] is False


def test_slack_payload_without_dashboard_url_has_no_link():
    payload = format_slack(notice(), env="production")
    raw = _texts(payload)
    assert "https://" not in raw and "`inc-1`" in raw and "[production]" in payload["text"]


@pytest.mark.parametrize(
    ("kind", "severity", "color"),
    [
        ("opened", "warning", "#ECB22E"),
        ("escalated", "error", "#E01E5A"),
        ("diagnosed", "critical", "#1D9BD1"),
        ("uncertain", "critical", "#ECB22E"),
        ("approval_requested", "critical", "#8B5CF6"),
        ("resolved", "critical", "#2EB67D"),
        ("failed", "warning", "#E01E5A"),
    ],
)
def test_card_color_by_event(kind, severity, color):
    assert format_slack(notice(kind=kind, severity=severity), env="t")["attachments"][0]["color"] == color


def test_card_shows_verdict_reason_hint_and_caps_services():
    payload = format_slack(
        notice(
            kind="approval_requested",
            services=("a", "b", "c", "d", "e"),
            root_cause="cartservice",
            confidence="high",
            message="Đề xuất rollout_restart cartservice",
        ),
        env="testing",
    )
    [card] = payload["attachments"]
    body = card["blocks"][0]["text"]["text"].splitlines()
    assert body[0] == "*a*, *b*, *c* +2 · critical · 1 alert"
    assert body[1] == "Nguyên nhân: *cartservice* (high)"
    assert body[2] == "_Đề xuất rollout_restart cartservice_"
    assert "15 phút" in card["blocks"][1]["elements"][0]["text"]


def test_escalated_card_shows_severity_change():
    payload = format_slack(notice(kind="escalated", severity="error", previous_severity="info"), env="t")
    assert "info → *error*" in payload["attachments"][0]["blocks"][0]["text"]["text"]


@pytest.mark.parametrize("evil", ["<!channel> sập rồi", "<@U123>", "<https://evil.example|bấm vào đây>", "a & b"])
def test_alert_content_is_escaped(evil):
    payload = format_slack(
        notice(first_alert=evil, message=evil, services=(evil,), root_cause=evil, confidence="high"), env="testing"
    )
    raw = _texts(payload)
    for bad in ("<!channel>", "<@U123>", "<https://evil.example"):
        assert bad not in raw
    assert "&lt;" in raw or "&amp;" in raw


def test_escape_strips_control_chars_newlines_and_truncates():
    assert slack_escape("a\nb\r\tc\x00d") == "a b c d"
    out = slack_escape("x" * 500, limit=50)
    assert len(out) == 50 and out.endswith("…")


# ---------------- lọc severity ----------------
@pytest.mark.parametrize(
    ("kind", "severity", "previous", "sent"),
    [
        ("opened", "info", None, False),
        ("opened", "warning", None, True),
        ("opened", "critical", None, True),
        ("escalated", "warning", "info", True),  # vừa vượt ngưỡng
        ("escalated", "critical", "warning", False),  # đã báo lúc mở
        ("escalated", "error", "info", True),
        ("uncertain", "info", None, False),
        ("no_action", "warning", None, True),
        ("resolved", "warning", None, True),
    ],
)
def test_severity_threshold(kind, severity, previous, sent):
    svc = NotificationService([], min_severity="warning")
    assert svc.should_send(notice(kind, severity, previous_severity=previous)) is sent


class Recorder:
    name = "rec"

    def __init__(self, fail: Exception | None = None):
        self.sent: list[IncidentNotice] = []
        self.fail = fail

    def send(self, n: IncidentNotice) -> None:
        if self.fail:
            raise self.fail
        self.sent.append(n)


def test_submit_filters_runs_in_background_and_audits_each_channel():
    ok, bad = Recorder(), Recorder(NotifyError("HTTP 404", 404))
    ok.name, bad.name = "slack", "telegram"
    audit = AuditLog()
    queued: list = []
    svc = NotificationService([ok, bad], min_severity="warning", audit=audit.append, runner=queued.append)

    svc.submit(notice(severity="info"))
    svc.submit(notice(severity="error"))
    assert ok.sent == [] and len(queued) == 1  # chưa gửi: chạy nền
    queued.pop()()

    assert [n.severity for n in ok.sent] == ["error"]
    records = audit.records()
    assert [(r.actor, r.action, r.target, r.outcome) for r in records] == [
        ("system", "notification.send", "slack", "ok"),
        ("system", "notification.send", "telegram", "error"),
    ]
    assert records[0].detail == {"incident_id": "inc-1", "event": "opened", "severity": "error"}
    assert records[1].detail["status_code"] == 404


def test_channel_error_never_raises_from_submit_or_deliver():
    svc = NotificationService([Recorder(RuntimeError("boom"))], audit=None, runner=lambda fn: fn())
    svc.submit(notice())  # không ném


def test_disabled_service_is_noop():
    svc = NotificationService([])
    assert not svc.enabled and svc.describe() == "off"
    svc.submit(notice())


# ---------------- Slack webhook ----------------
def _slack(handler, **kw) -> tuple[SlackWebhookNotifier, list[float]]:
    sleeps: list[float] = []
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return SlackWebhookNotifier(HOOK, env="testing", client=client, sleep=sleeps.append, **kw), sleeps


def test_slack_posts_json_to_webhook():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, text="ok")

    slack, _ = _slack(handler)
    slack.send(notice())
    [req] = seen
    assert str(req.url) == HOOK and req.method == "POST"
    assert json.loads(req.content)["text"].startswith("[testing] Incident mới")


def test_slack_retries_once_on_5xx_and_429_then_succeeds():
    codes = iter([503, 200])
    slack, sleeps = _slack(lambda r: httpx.Response(next(codes)))
    slack.send(notice())
    assert len(sleeps) == 1


def test_slack_does_not_retry_4xx_and_error_hides_webhook_url():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(404, text="no_service")

    slack, _ = _slack(handler)
    with pytest.raises(NotifyError) as exc:
        slack.send(notice())
    assert len(calls) == 1 and exc.value.status_code == 404
    assert "SECRETTOKEN" not in str(exc.value)


def test_slack_network_error_hides_webhook_url():
    def handler(request):
        raise httpx.ConnectError(f"cannot connect to {request.url}")

    slack, sleeps = _slack(handler)
    with pytest.raises(NotifyError) as exc:
        slack.send(notice())
    assert "SECRETTOKEN" not in str(exc.value) and len(sleeps) == 1


# ---------------- cấu hình / cắm kênh ----------------
def test_build_notifiers_from_settings():
    assert build_notifiers(Settings(_env_file=None, slack_webhook_url="")) == []
    [slack] = build_notifiers(Settings(_env_file=None, slack_webhook_url=HOOK, app_env="production"))
    assert slack.name == "slack"
    assert build_notifiers(Settings(_env_file=None, slack_webhook_url=HOOK, notify_channels="")) == []


def test_unknown_channel_is_skipped_and_new_channel_plugs_in(monkeypatch):
    s = Settings(_env_file=None, slack_webhook_url=HOOK, notify_channels="slack, telegram")
    assert [n.name for n in build_notifiers(s)] == ["slack"]  # telegram chưa có: bỏ qua, không lỗi

    tg = Recorder()
    tg.name = "telegram"
    monkeypatch.setitem(CHANNEL_FACTORIES, "telegram", lambda settings: tg)
    assert [n.name for n in build_notifiers(s)] == ["slack", "telegram"]


# ---------------- tích hợp IncidentService / pipeline / HITL ----------------
class Sink:
    def __init__(self):
        self.notices: list[IncidentNotice] = []

    def __call__(self, notices):
        self.notices.extend(notices)

    @property
    def kinds(self):
        return [n.kind for n in self.notices]


def _alert(key="fp1", severity="critical", service="cartservice", name="HighErrorRate") -> Alert:
    return Alert(source="alertmanager", dedup_key=key, name=name, service=service, severity=severity)


def test_incident_lifecycle_notices_from_ingest():
    sink = Sink()
    svc = IncidentService(notify=sink)

    inc_id = svc.ingest(_alert()).incident.id
    svc.ingest(_alert(key="fp2", service="cartservice", severity="warning"))  # gom, không nâng mức
    svc.ingest(_alert(), action="resolve")
    svc.ingest(_alert(key="fp2"), action="resolve")

    assert sink.kinds == ["opened", "resolved"]
    opened = sink.notices[0]
    assert (opened.incident_id, opened.severity, opened.first_alert, opened.status) == (
        inc_id,
        "critical",
        "HighErrorRate",
        "new",
    )
    assert sink.notices[1].status == "resolved" and sink.notices[1].alert_count == 2


def test_severity_bump_emits_escalated_with_previous():
    sink = Sink()
    svc = IncidentService(notify=sink)
    svc.ingest(_alert(severity="info"))
    svc.ingest(_alert(key="fp2", severity="critical"))  # gom vào cùng incident (cùng service)

    assert sink.kinds == ["opened", "escalated"]
    assert (sink.notices[1].previous_severity, sink.notices[1].severity) == ("info", "critical")
    # Ngưỡng lọc ở NotificationService: opened(info) bị bỏ, escalated info→critical được gửi.
    svc_filter = NotificationService([], min_severity="warning")
    assert [svc_filter.should_send(n) for n in sink.notices] == [False, True]


def test_failed_write_sends_nothing():
    sink = Sink()
    svc = IncidentService(notify=sink)
    with pytest.raises(RuntimeError), svc._state():
        svc.ingest(_alert())
        raise RuntimeError("ghi lỗi")
    assert sink.notices == []


def test_without_notify_hook_service_works_as_before():
    svc = IncidentService()
    assert svc.ingest(_alert()).outcome == "created"


class FakeDS:
    def window(self) -> TimeWindow:
        return TimeWindow.last(timedelta(minutes=15), datetime.now(UTC))


def _rca(incident_id, rec=None, uncertain=False) -> RCAResult:
    if uncertain:
        return RCAResult(incident_id=incident_id, mode="live", uncertain_reason="insufficient_sources")
    return RCAResult(
        incident_id=incident_id,
        mode="live",
        root_cause="cartservice",
        fault_type="pod_failure",
        confidence="high",
        evidence=[
            Evidence(id="m-1", source="metrics", service="cartservice", text="lỗi 5xx tăng"),
            Evidence(id="l-1", source="logs", service="cartservice", text="crash"),
        ],
        propagation_path=["cartservice", "frontend"],
        recommendation=rec,
    )


def _pipeline(result, sink):
    incidents = IncidentService(notify=sink)
    proposals = ProposalService(
        audit=AuditLog(), executor=FakeExecutor(), incidents=_IncidentServiceGateway(incidents), runner=lambda fn: fn()
    )
    pipeline = DiagnosisPipeline(
        incidents,
        proposals,
        lambda: FakeDS(),
        diagnose_fn=lambda ds, **kw: result(kw["incident_id"]),
        runner=lambda fn: fn(),
    )
    return incidents, proposals, pipeline


def test_diagnosis_with_proposal_then_approval_then_resolved():
    sink = Sink()
    rec = Recommendation(action="rollout_restart", target="cartservice", rationale="pod lỗi")
    incidents, proposals, pipeline = _pipeline(lambda i: _rca(i, rec), sink)
    inc_id = incidents.ingest(_alert()).incident.id
    pipeline.on_incident_created(inc_id)

    [p] = proposals.list_for_incident(inc_id)
    proposals.submit(p.id, "sre1", "sre")
    proposals.approve(p.id, "lead1", "lead")

    assert sink.kinds == ["opened", "diagnosed", "approval_requested", "resolved"]
    diagnosed = sink.notices[1]
    assert (diagnosed.status, diagnosed.root_cause, diagnosed.confidence) == (
        "awaiting_approval",
        "cartservice",
        "high",
    )
    assert "gửi duyệt" in sink.notices[2].message


def test_uncertain_diagnosis_notifies_with_reason():
    sink = Sink()
    incidents, _, pipeline = _pipeline(lambda i: _rca(i, uncertain=True), sink)
    inc_id = incidents.ingest(_alert()).incident.id
    pipeline.on_incident_created(inc_id)

    assert sink.kinds == ["opened", "uncertain"]
    assert sink.notices[1].status == "uncertain" and "uncertain" in sink.notices[1].message


def test_no_safe_action_notifies_needs_human_not_uncertain():
    """G5-19 / G5-20: kết luận chắc, không gợi ý → status uncertain nhưng tin là "Cần người xử lý"."""
    sink = Sink()
    incidents, _, pipeline = _pipeline(lambda i: _rca(i), sink)
    inc_id = incidents.ingest(_alert()).incident.id
    pipeline.on_incident_created(inc_id)

    assert sink.kinds == ["opened", "no_action"]
    notice_ = sink.notices[1]
    assert notice_.status == "uncertain" and "không có thao tác an toàn" in notice_.message
    body = format_slack(notice_, env="testing")
    assert "Cần người xử lý" in body["text"] and "Uncertain" not in body["text"]


def test_end_to_end_into_slack_payload():
    """IncidentService → NotificationService → SlackWebhookNotifier, không gọi mạng thật."""
    bodies: list[dict] = []
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: bodies.append(json.loads(r.content)) or httpx.Response(200))
    )
    slack = SlackWebhookNotifier(HOOK, env="testing", dashboard_url="https://dash.example", client=client)
    notifier = NotificationService([slack], audit=None, runner=lambda fn: fn())
    svc = IncidentService(notify=notifier.submit_all)

    svc.ingest(_alert(name="<!channel> HighErrorRate"))
    svc.ingest(_alert(key="info-1", severity="info", service="adservice"))  # incident riêng, dưới ngưỡng

    [body] = bodies
    raw = _texts(body)
    assert "&lt;!channel&gt; HighErrorRate" in raw and "<!channel>" not in raw
    assert "https://dash.example/incidents/" in raw


# ---------------- Postgres: chỉ gửi sau commit (REQUIRE_DB_TESTS / make test-db) ----------------
def test_db_notices_only_after_outer_commit(persistence_db):
    from src.services.db import IncidentRepository

    sink = Sink()
    svc = IncidentService(repository=IncidentRepository(persistence_db), notify=sink)

    with pytest.raises(RuntimeError), persistence_db.transaction():  # transaction ngoài (như ProposalService)
        svc.ingest(_alert(key="rolled-back"))
        assert sink.notices == []  # chưa commit: chưa gửi
        raise RuntimeError("rollback")
    assert sink.notices == [] and svc.list_incidents() == []

    with persistence_db.transaction():
        inc_id = svc.ingest(_alert(key="committed")).incident.id
        assert sink.notices == []
    assert sink.kinds == ["opened"] and sink.notices[0].incident_id == inc_id
