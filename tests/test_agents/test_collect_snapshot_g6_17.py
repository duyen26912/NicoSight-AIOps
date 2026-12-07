"""G6-17 (F): ảnh chụp trạng thái pod và dòng log lỗi lưu trong `ref` lúc chẩn đoán (không vào text cho LLM)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.agents.collect import LOG_SNAPSHOT_LINES, _log_evidence, _pod_evidence
from src.datasources.base import LogLine, PodStatus, TimeWindow
from src.evidence.ledger import EvidenceLedger

T0 = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
W = TimeWindow(T0, T0 + timedelta(minutes=30))


def test_pod_snapshot_in_ref_text_unchanged():
    ledger = EvidenceLedger()
    pod = PodStatus("cartservice", "cartservice-abc", ready=False, restarts=3, phase="Running",
                    last_terminated_reason="OOMKilled", last_terminated_at=T0 + timedelta(minutes=5),
                    created_at=T0 - timedelta(days=1), started_at=T0 + timedelta(minutes=6))
    _pod_evidence([pod], "cartservice", ledger, W)
    (ev,) = ledger.all()
    snap = ev.ref["snapshot"]
    assert snap["restarts"] == 3 and snap["last_terminated_reason"] == "OOMKilled"
    assert snap["last_terminated_at"] == (T0 + timedelta(minutes=5)).isoformat()
    assert "snapshot" not in ev.text and "restarts" not in ev.text


def test_log_snapshot_keeps_newest_error_lines_with_time_and_pod():
    ledger = EvidenceLedger()
    lines = [LogLine("cartservice", f"cart-{i % 2}", f"2026-12-06T15:{10 + i:02d}:00.123456789Z ERROR boom {i}",
                     previous=i == 0) for i in range(15)]
    lines.append(LogLine("cartservice", "cart-0", "2026-12-06T15:40:00Z INFO ok"))
    _log_evidence(lines, "cartservice", ledger, W)
    (ev,) = ledger.all()
    snap = ev.ref["lines"]
    assert len(snap) == LOG_SNAPSHOT_LINES
    assert snap[0]["line"] == "ERROR boom 14" and snap[0]["at"].startswith("2026-12-06T15:24:00")
    assert {s["pod"] for s in snap} == {"cart-0", "cart-1"}
    assert ev.ref["scanned"] == 16 and ev.ref["since"] == W.start.isoformat()
    assert ev.text.count("|") == 1  # text cho LLM vẫn 2 mẫu
