"""G4-11: `collect_evidence` thêm 1 dòng gợi ý loại lỗi (`ref.tool == "fault_hint"`) cho mỗi nghi phạm có chuỗi.

Dùng lại hai danh sách đã đọc (`ds.metrics`, `ds.resources`), không đọc thêm nguồn; metrics lỗi vẫn gợi ý từ
resources. Replay có `alert_time` thì mốc là alert_time (cùng cách đo với thẻ Train), live thì mốc chia của nghi phạm.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.agents.collect import collect_evidence
from src.datasources.base import MetricSeries, Sample, TimeWindow
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import ServiceGraph
from src.models.rca import Suspect

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(T0, T0 + timedelta(minutes=10))
SPLIT = T0 + timedelta(minutes=6)


def _ms(svc: str, signal: str, base: float, factor: float, at: datetime = SPLIT) -> MetricSeries:
    samples = [Sample(T0 + timedelta(seconds=30 * i), base * (1 + 0.01 * (i % 3))) for i in range(20)]
    return MetricSeries(svc, signal, [Sample(s.ts, s.value * (factor if s.ts >= at else 1.0)) for s in samples])


class _DS:
    def __init__(self, metrics_error: Exception | None = None, resources: list[MetricSeries] | None = None,
                 alert_time: datetime | None = None):
        self.metrics_error = metrics_error
        self._resources = resources if resources is not None else [_ms("a", "cpu", 2.0, 4.0)]
        self.reads = 0
        if alert_time is not None:
            self.alert_time = alert_time

    def window(self) -> TimeWindow:
        return WINDOW

    def metrics(self, window, services=None):
        self.reads += 1
        if self.metrics_error:
            raise self.metrics_error
        return [_ms("a", "latency_p99_seconds", 0.02, 1.0)]

    def resources(self, window, services=None):
        self.reads += 1
        return self._resources

    def logs(self, service, window, limit=200):
        return []

    def traces(self, service, window, limit=20):
        return []


def _collect(ds, services=("a", "b")):
    ledger = EvidenceLedger()
    top5 = [Suspect(service=s, score=1.0, rank=i + 1, first_anomaly_at=SPLIT) for i, s in enumerate(services)]
    report = collect_evidence(ds, WINDOW, ServiceGraph(), top5, [], ledger)
    return ledger, report


def _hints(ledger: EvidenceLedger):
    return [e for e in ledger.all() if e.ref.get("tool") == "fault_hint"]


def test_collect_adds_hint_line():
    ds = _DS()
    ledger, report = _collect(ds)
    (h,) = _hints(ledger)  # b không có chuỗi nào → không dòng
    assert h.service == "a" and h.ref["fault"] == "cpu" and h.source == "metrics"
    assert ds.reads == 2  # không đọc thêm nguồn
    assert report.counts["fault_hint"] == 1


def test_collect_metrics_error_still_hints_resources():
    ledger, report = _collect(_DS(metrics_error=RuntimeError("prom down")))
    (h,) = _hints(ledger)
    assert h.service == "a" and h.ref["fault"] == "cpu"
    assert any("metrics" in n for n in report.notes)


def test_collect_uses_alert_time_when_replay():
    # Lệch bắt đầu từ alert_time (sớm hơn mốc chia của ranking): gợi ý đo tại alert_time thấy cpu ×4 đầy đủ.
    at = T0 + timedelta(minutes=4)
    ds = _DS(resources=[_ms("a", "cpu", 2.0, 4.0, at=at)], alert_time=at)
    ledger, _ = _collect(ds)
    (h,) = _hints(ledger)
    assert abs(h.ref["strengths"]["cpu"] - 1.386) < 0.03


def test_hint_lines_appended_after_series_lines():
    ledger, _ = _collect(_DS())
    tools = [e.ref.get("tool") for e in ledger.all()]
    first_hint = tools.index("fault_hint")
    assert "metrics.resources" in tools[:first_hint]
