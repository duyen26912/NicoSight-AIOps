"""MVP-27: bằng chứng pod / log chỉ nói sự kiện trong cửa sổ chẩn đoán (findings F2, F6 của bench b1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.agents.collect import _line_time, _log_evidence, _pod_evidence
from src.datasources.base import LogLine, PodStatus, TimeWindow
from src.evidence.ledger import EvidenceLedger

START = datetime(2026, 11, 18, 7, 52, 58, tzinfo=UTC)
WINDOW = TimeWindow(START, START + timedelta(minutes=10))
BEFORE = START - timedelta(minutes=5)
INSIDE = START + timedelta(minutes=3)


def _texts(ledger: EvidenceLedger) -> list[str]:
    return [e.text for e in ledger.all()]


def _pod(**kw) -> PodStatus:
    base = dict(service="paymentservice", pod="paymentservice-7f6dd7cd7f-rfv4n", ready=True, restarts=13,
                phase="Running", created_at=START - timedelta(hours=3), started_at=BEFORE)
    return PodStatus(**(base | kw))


def test_oom_before_window_is_not_evidence():
    # b1 c05: OOM của case trước (07:48) bị đưa thành "lần kết thúc gần nhất: OOMKilled" → agent kết luận mem.
    ledger = EvidenceLedger()
    _pod_evidence([_pod(last_terminated_reason="OOMKilled", last_terminated_at=BEFORE)], "paymentservice", ledger,
                  WINDOW)
    (text,) = _texts(ledger)
    assert "OOMKilled" not in text and "13" not in text
    assert "không có pod mới / restart / container kết thúc trong cửa sổ" in text


def test_oom_inside_window_is_evidence_with_time():
    ledger = EvidenceLedger()
    _pod_evidence([_pod(last_terminated_reason="OOMKilled", last_terminated_at=INSIDE, started_at=INSIDE)],
                  "paymentservice", ledger, WINDOW)
    (ev,) = ledger.all()
    assert "OOMKilled" in ev.text and f"{INSIDE:%H:%M:%S}" in ev.text
    assert ev.observed_at == INSIDE


def test_error_from_node_reboot_hours_ago_is_ignored():
    # b1 c06 / c12: "lần kết thúc gần nhất: Error" do reboot VM → agent kết luận checkoutservice/pod_failure.
    ledger = EvidenceLedger()
    old = START - timedelta(hours=3)
    _pod_evidence([_pod(service="checkoutservice", restarts=1, last_terminated_reason="Error",
                        last_terminated_at=old, started_at=old)], "checkoutservice", ledger, WINDOW)
    assert "Error" not in _texts(ledger)[0]


def test_killed_pod_shows_as_new_pod():
    # b1 cart-pod-kill: pod mới thay thế, restart = 0, không có alert pod → cần tín hiệu "pod mới tạo".
    ledger = EvidenceLedger()
    _pod_evidence([_pod(service="cartservice", pod="cartservice-574c7f4cdd-7crwj", restarts=0, created_at=INSIDE,
                        started_at=INSIDE)], "cartservice", ledger, WINDOW)
    (ev,) = ledger.all()
    assert "pod MỚI được tạo" in ev.text and ev.observed_at == INSIDE
    assert "khởi động lại" not in ev.text


def test_restart_inside_window_without_reason():
    ledger = EvidenceLedger()
    _pod_evidence([_pod(restarts=2, started_at=INSIDE)], "paymentservice", ledger, WINDOW)
    assert "container khởi động lại" in _texts(ledger)[0]


def test_unknown_times_from_old_recordings_say_nothing():
    ledger = EvidenceLedger()
    _pod_evidence([_pod(last_terminated_reason="OOMKilled", created_at=None, started_at=None)], "paymentservice",
                  ledger, WINDOW)
    assert "OOMKilled" not in _texts(ledger)[0]


def test_previous_container_logs_before_window_are_dropped():
    old = "2026-11-18T07:40:00.123456789Z FATAL JavaScript heap out of memory"
    new = "2026-11-18T07:55:01.5Z error: connection refused"
    no_ts = "panic: something without timestamp"
    lines = [LogLine("paymentservice", "p", old, previous=True), LogLine("paymentservice", "p", new),
             LogLine("paymentservice", "p", no_ts)]
    ledger = EvidenceLedger()
    _log_evidence(lines, "paymentservice", ledger, WINDOW)
    (text,) = _texts(ledger)
    assert "heap out of memory" not in text and "2/2 dòng log lỗi" in text
    assert "trước khi restart" not in text


def test_line_time_parses_k8s_nanoseconds():
    assert _line_time("2026-11-18T07:40:00.123456789Z msg") == datetime(2026, 11, 18, 7, 40, 0, 123456, tzinfo=UTC)
    assert _line_time("2026-11-18T07:40:00Z msg") == datetime(2026, 11, 18, 7, 40, tzinfo=UTC)
    assert _line_time("no timestamp") is None
