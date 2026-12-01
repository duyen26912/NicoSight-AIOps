"""G4-01: vòng detector nền live-only → alert `source="anomaly"` qua `IncidentService.ingest`.

Test gọi `run_cycle()` / `restore()` trực tiếp với clock cố định (không mở thread, trừ test start/stop cuối file);
datasource giả sinh chuỗi trên lưới thời gian tuyệt đối, nhiễu tất định theo (seed, service, signal, ts).
"""

from __future__ import annotations

import logging
import random
import time
from datetime import UTC, datetime, timedelta

import pytest

from src.config import Settings
from src.datasources.base import GOLDEN_SIGNALS, MetricSeries, Sample, TimeWindow
from src.datasources.live import DataSourceError
from src.evidence import anomaly
from src.models.incident import Alert
from src.services import anomaly_monitor
from src.services.anomaly_monitor import AnomalyMonitor
from src.services.incident_service import IncidentService

# Mốc trên lưới 30 s: cửa sổ truy vấn (end − 46 phút) cũng rơi đúng lưới, bucket resample trùng mẫu.
F = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)  # lúc lỗi bắt đầu
BASE = {"request_rate": 10.0, "error_ratio": 0.001, "latency_p99_seconds": 0.2}
NOISE = {"request_rate": 0.3, "error_ratio": 0.0005, "latency_p99_seconds": 0.01}


def _noise(seed: int, service: str, signal: str, ts: datetime) -> float:
    rng = random.Random(f"{seed}:{service}:{signal}:{int(ts.timestamp())}")
    return rng.uniform(-1.0, 1.0) * NOISE[signal]


class FakeDS:
    """Sinh golden signals cho `services` trên lưới `step_s` giây trong cửa sổ được hỏi.

    `fault(service, signal, ts) -> float | None` ghi đè giá trị; `lag_s` cắt các mẫu mới hơn end − lag (series cũ).
    """

    name = "fake"

    def __init__(self, services=("cartservice",), *, fault=None, step_s=30, lag_s=0, seed=7, error=None):
        self.services = list(services)
        self.fault = fault or (lambda svc, sig, ts: None)
        self.step_s = step_s
        self.lag_s = lag_s
        self.seed = seed
        self.error = error
        self.calls: list[TimeWindow] = []

    def window(self) -> TimeWindow:
        raise AssertionError("monitor phải tự dựng cửa sổ")

    def series(self, window: TimeWindow, service: str, signal: str) -> MetricSeries:
        step = self.step_s
        first = int(window.start.timestamp()) // step * step
        if first < window.start.timestamp():
            first += step
        last = window.end - timedelta(seconds=self.lag_s)
        samples = []
        t = datetime.fromtimestamp(first, UTC)
        while t <= last:
            v = self.fault(service, signal, t)
            if v is None:
                v = BASE[signal] + _noise(self.seed, service, signal, t)
            samples.append(Sample(t, v))
            t += timedelta(seconds=step)
        return MetricSeries(service, signal, samples)

    def metrics(self, window: TimeWindow, services=None):
        self.calls.append(window)
        if self.error is not None:
            raise self.error
        return [self.series(window, svc, sig) for svc in self.services for sig in GOLDEN_SIGNALS]


def error_fault(start: datetime, end: datetime | None = None, services=None, value: float = 0.2):
    def fault(svc, sig, ts):
        if sig == "error_ratio" and ts >= start and (end is None or ts < end) and (services is None or svc in services):
            return value
        return None

    return fault


class FakePipeline:
    def __init__(self):
        self.calls: list[str] = []

    def on_incident_created(self, incident_id: str):
        self.calls.append(incident_id)


class Clock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def settings(**kw) -> Settings:
    base = dict(anomaly_enabled=True, datasource_mode="live")
    return Settings(_env_file=None, **(base | kw))


def make(ds, now, *, svc=None, **kw):
    svc = svc or IncidentService(window=timedelta(minutes=10))
    pipeline = FakePipeline()
    clock = Clock(now)
    mon = AnomalyMonitor(ds, svc, pipeline, settings(**kw), clock=clock)
    return mon, svc, pipeline, clock


def spy_ingest(svc: IncidentService) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []
    orig = svc.ingest

    def wrapped(alert, action="trigger"):
        calls.append((alert.dedup_key, action))
        return orig(alert, action)

    svc.ingest = wrapped
    return calls


def anomaly_alerts(svc: IncidentService) -> list[Alert]:
    return [a for a in svc.list_alerts() if a.source == "anomaly"]


# ---------------------------------------------------------------- bật / tắt
@pytest.mark.parametrize(
    "kw",
    [
        dict(anomaly_enabled=False, datasource_mode="live"),
        dict(anomaly_enabled=True, datasource_mode="replay"),
        dict(anomaly_enabled=True, datasource_mode="none"),
    ],
)
def test_disabled_or_not_live_returns_none(kw, capsys):
    assert anomaly_monitor.maybe_start_monitor(Settings(_env_file=None, **kw)) is None
    assert "Anomaly detector: off" in capsys.readouterr().out


# ---------------------------------------------------------------- mở incident
def test_cycle_opens_one_incident_and_diagnoses_once():
    ds = FakeDS(["cartservice", "frontend"], fault=error_fault(F, services={"cartservice"}))
    mon, svc, pipeline, _ = make(ds, F + timedelta(seconds=30))

    results = mon.run_cycle()

    assert [r.outcome for r in results] == ["created"]
    assert pipeline.calls == [results[0].incident.id]
    [alert] = anomaly_alerts(svc)
    assert alert.dedup_key == "cartservice:errors"
    assert alert.name == "AnomalyErrorRatio"
    assert alert.signal == "errors"
    assert alert.severity == "warning"
    assert alert.service == "cartservice"
    assert alert.starts_at == F
    assert alert.labels["detector"] == "robust_z"
    assert alert.labels["direction"] == "up"
    assert float(alert.labels["z"]) >= 4.0
    assert alert.summary.startswith("error_ratio 0.2 (median ")
    assert ", z=" in alert.summary
    assert len(svc.list_incidents()) == 1
    # cửa sổ truy vấn: baseline + k chu kỳ
    window = ds.calls[0]
    assert window.end == F + timedelta(seconds=30)
    assert window.duration == timedelta(minutes=45, seconds=60)


def test_repeat_cycle_does_not_reingest():
    ds = FakeDS(fault=error_fault(F))
    mon, svc, pipeline, clock = make(ds, F + timedelta(seconds=30))
    mon.run_cycle()
    received = anomaly_alerts(svc)[0].received_at
    calls = spy_ingest(svc)

    clock.now += timedelta(seconds=30)
    assert mon.run_cycle() == []

    assert calls == []
    assert anomaly_alerts(svc)[0].received_at == received
    assert len(pipeline.calls) == 1


# ---------------------------------------------------------------- restore / resolve
def test_restore_then_resolve():
    svc = IncidentService(window=timedelta(minutes=10))
    svc.ingest(Alert(source="anomaly", dedup_key="cartservice:errors", service="cartservice", signal="errors",
                     name="AnomalyErrorRatio", starts_at=F))
    svc.ingest(Alert(source="alertmanager", dedup_key="fp-1", service="cartservice", name="ServiceErrorRateHigh",
                     starts_at=F))
    old = Alert(source="anomaly", dedup_key="frontend:latency", service="frontend", signal="latency",
                name="AnomalyLatencyP99", starts_at=F)
    svc.ingest(old)
    svc.ingest(old.model_copy(update={"status": "resolved"}), "resolve")

    # monitor mới sau restart, dữ liệu đã bình thường
    mon, svc, _, clock = make(FakeDS(["cartservice", "frontend"]), F + timedelta(minutes=5), svc=svc,
                              anomaly_resolve_cycles=4)
    assert mon.restore() == 1

    for _ in range(3):
        assert mon.run_cycle() == []
        clock.now += timedelta(seconds=30)
    [res] = mon.run_cycle()

    assert res.outcome == "resolved"
    alert = next(a for a in anomaly_alerts(svc) if a.dedup_key == "cartservice:errors")
    assert alert.status == "resolved"
    assert alert.ends_at == clock.now
    # còn alert Alertmanager đang firing nên incident chưa đóng; resolve nốt thì đóng
    svc.ingest(Alert(source="alertmanager", dedup_key="fp-1", name="ServiceErrorRateHigh", status="resolved"),
               "resolve")
    assert svc.get_incident(res.incident.id).status == "resolved"


def test_resolves_after_n_normal_cycles():
    ds = FakeDS(fault=error_fault(F, F + timedelta(seconds=60)))
    mon, svc, _, clock = make(ds, F + timedelta(seconds=30), anomaly_resolve_cycles=4)
    [created] = mon.run_cycle()

    for _ in range(3):  # F+60, F+90, F+120: bình thường nhưng chưa đủ 4 chu kỳ
        clock.now += timedelta(seconds=30)
        assert mon.run_cycle() == []
        assert svc.get_incident(created.incident.id).status != "resolved"

    clock.now += timedelta(seconds=30)
    [res] = mon.run_cycle()
    assert res.outcome == "resolved"
    inc = svc.get_incident(created.incident.id)
    assert inc.status == "resolved"
    assert inc.alerts[0].ends_at == clock.now


def test_anomaly_returning_resets_normal_count():
    # lỗi tắt 2 chu kỳ rồi quay lại: chưa đủ resolve_cycles nên vẫn firing, không mở alert mới
    def fault(svc, sig, ts):
        off = F + timedelta(seconds=60) <= ts < F + timedelta(seconds=120)
        return 0.2 if sig == "error_ratio" and ts >= F and not off else None

    mon, svc, _, clock = make(FakeDS(fault=fault), F + timedelta(seconds=30), anomaly_resolve_cycles=4)
    mon.run_cycle()
    calls = spy_ingest(svc)
    for _ in range(8):
        clock.now += timedelta(seconds=30)
        mon.run_cycle()
    assert calls == []
    assert anomaly_alerts(svc)[0].status == "firing"


def test_refire_after_resolve_new_alert():
    second = F + timedelta(minutes=10)

    def fault(svc, sig, ts):
        bad = F <= ts < F + timedelta(seconds=60) or ts >= second
        return 0.2 if sig == "error_ratio" and bad else None

    mon, svc, pipeline, clock = make(FakeDS(fault=fault), F + timedelta(seconds=30), anomaly_resolve_cycles=4)
    [first] = mon.run_cycle()
    for _ in range(4):
        clock.now += timedelta(seconds=30)
        mon.run_cycle()
    assert svc.get_incident(first.incident.id).status == "resolved"

    clock.now = second + timedelta(seconds=30)
    [res] = mon.run_cycle()

    assert res.outcome == "created"
    assert res.alert.id != first.alert.id
    assert res.incident.id != first.incident.id
    assert res.alert.starts_at == second
    assert len(pipeline.calls) == 2


# ---------------------------------------------------------------- chất lượng dữ liệu
def test_stale_series_skipped():
    fault = error_fault(F - timedelta(seconds=60))
    now = F + timedelta(seconds=60)
    # đối chứng: dữ liệu tới hiện tại thì báo
    fresh, _, _, _ = make(FakeDS(fault=fault), now)
    assert len(fresh.run_cycle()) == 1
    # mẫu cuối cũ 90 s (> 2 × 30 s): bỏ cả series dù 2 bucket cuối đang lệch
    stale, svc, pipeline, _ = make(FakeDS(fault=fault, lag_s=90), now)
    assert stale.run_cycle() == []
    assert anomaly_alerts(svc) == [] and pipeline.calls == []


def test_live_15s_samples_resampled():
    # Lệch từ F: 2 mẫu 15 s cuối (F, F+15) lệch nhưng mới phủ 1 bucket 30 s đầy đủ → k=2 chưa đạt.
    ds = FakeDS(fault=error_fault(F), step_s=15)
    mon, svc, _, clock = make(ds, F + timedelta(seconds=30))
    raw = ds.series(TimeWindow(F - timedelta(minutes=46), F + timedelta(seconds=30)), "cartservice", "error_ratio")
    assert anomaly.detect(raw, anomaly.AnomalyParams(consecutive=2)) is not None  # không resample thì báo nhầm

    assert mon.run_cycle() == []
    assert anomaly_alerts(svc) == []

    clock.now += timedelta(seconds=30)  # thêm một bucket lệch: đủ k=2
    [res] = mon.run_cycle()
    assert res.outcome == "created"
    assert res.alert.starts_at == F


@pytest.mark.parametrize("anomaly_first", [False, True])
def test_groups_with_alertmanager_same_service_both_orders(anomaly_first):
    ds = FakeDS(["cartservice", "frontend"], fault=error_fault(F, services={"cartservice"}))
    mon, svc, pipeline, _ = make(ds, F + timedelta(seconds=30))
    am = Alert(source="alertmanager", dedup_key="fp-cart", service="cartservice", name="ServiceErrorRateHigh",
               signal="errors", severity="error")

    def ingest_am(at):
        res = svc.ingest(am.model_copy(update={"starts_at": at}))
        if res.outcome == "created":  # như `_auto_diagnose` của webhook
            pipeline.on_incident_created(res.incident.id)
        return res

    if anomaly_first:
        [first] = mon.run_cycle()
        second = ingest_am(F + timedelta(seconds=60))
    else:
        first = ingest_am(F - timedelta(seconds=60))
        [second] = mon.run_cycle()

    assert first.outcome == "created"
    assert second.outcome == "grouped"
    assert second.incident.id == first.incident.id
    assert len(svc.list_incidents()) == 1
    assert pipeline.calls == [first.incident.id]


def test_storm_capped(caplog):
    services = [f"svc{i}" for i in range(10)]
    ds = FakeDS(services, fault=error_fault(F))
    mon, svc, pipeline, clock = make(ds, F + timedelta(seconds=30), anomaly_max_alerts_per_cycle=5)
    calls = spy_ingest(svc)

    with caplog.at_level(logging.WARNING, logger="itops.anomaly"):
        results = mon.run_cycle()

    assert len(results) == 5
    assert [a for _, a in calls] == ["trigger"] * 5
    assert len(pipeline.calls) == 1  # 1 created, còn lại grouped
    [warning] = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert "10 cặp mới, chỉ mở 5 alert" in warning
    deferred = warning.split("chu kỳ này: ", 1)[1].split(", ")
    assert len(deferred) == 5 and all(d.endswith(":error_ratio") for d in deferred)
    opened = {k.split(":")[0] for k, _ in calls}
    assert opened.isdisjoint(d.split(":")[0] for d in deferred)

    clock.now += timedelta(seconds=30)  # phần dư vào chu kỳ sau
    assert len(mon.run_cycle()) == 5
    assert len(anomaly_alerts(svc)) == 10


def test_baseline_frozen_while_firing():
    ds = FakeDS(fault=error_fault(F))  # lệch kéo dài 2 × baseline (90 phút)
    mon, svc, _, clock = make(ds, F + timedelta(seconds=30), anomaly_resolve_cycles=1)
    mon.run_cycle()
    calls = spy_ingest(svc)

    while clock.now < F + timedelta(minutes=90):
        clock.now += timedelta(minutes=5)
        mon.run_cycle()

    assert calls == []
    assert anomaly_alerts(svc)[0].status == "firing"
    # đối chứng: monitor không nhớ trạng thái (baseline trượt) không còn thấy bất thường
    fresh, _, _, _ = make(ds, clock.now)
    assert fresh.run_cycle() == []
    # cửa sổ truy vấn của monitor đang firing phủ tới first_seen − baseline
    assert ds.calls[-2].start == F - timedelta(minutes=45)


def test_fault_longer_than_lookback_stays_firing(caplog):
    # Lệch kéo dài hơn 3h − baseline: cửa sổ kẹp end − 3h cắt mất baseline đóng băng [F − 45', F).
    # Chu kỳ đó không có bằng chứng → giữ firing, không resolve nhầm.
    ds = FakeDS(fault=error_fault(F))
    mon, svc, _, clock = make(ds, F + timedelta(seconds=30), anomaly_resolve_cycles=1)
    mon.run_cycle()
    calls = spy_ingest(svc)

    with caplog.at_level(logging.WARNING, logger="itops.anomaly"):
        while clock.now < F + timedelta(hours=3, minutes=30):
            clock.now += timedelta(minutes=10)
            mon.run_cycle()

    assert calls == []
    assert anomaly_alerts(svc)[0].status == "firing"
    assert ds.calls[-1].start == clock.now - timedelta(hours=3)  # vẫn giữ kẹp 3h
    truncated = [r for r in caplog.records if "baseline" in r.getMessage() and "cartservice" in r.getMessage()]
    assert len(truncated) == 1  # cảnh báo một lần mỗi cặp, không lặp mỗi chu kỳ


def test_restore_old_alert_with_truncated_baseline_does_not_resolve():
    old_start = F - timedelta(hours=4)
    svc = IncidentService(window=timedelta(minutes=10))
    svc.ingest(Alert(source="anomaly", dedup_key="cartservice:errors", service="cartservice", signal="errors",
                     name="AnomalyErrorRatio", starts_at=old_start))
    ds = FakeDS(fault=error_fault(old_start))
    mon, svc, _, clock = make(ds, F, svc=svc, anomaly_resolve_cycles=1)
    assert mon.restore() == 1
    calls = spy_ingest(svc)

    for _ in range(5):
        assert mon.run_cycle() == []
        clock.now += timedelta(seconds=30)

    assert calls == []
    assert anomaly_alerts(svc)[0].status == "firing"


def test_datasource_error_skips_cycle(caplog):
    ds = FakeDS(fault=error_fault(F))
    mon, svc, _, clock = make(ds, F + timedelta(seconds=30), anomaly_resolve_cycles=1)
    mon.run_cycle()

    for err in (DataSourceError("Prometheus down"), RuntimeError("bất ngờ")):
        ds.error = err
        clock.now += timedelta(seconds=30)
        with caplog.at_level(logging.WARNING, logger="itops.anomaly"):
            assert mon.run_cycle() == []
    # chu kỳ lỗi không tính là "bình thường": alert vẫn firing
    assert anomaly_alerts(svc)[0].status == "firing"
    assert sum(r.levelno == logging.WARNING for r in caplog.records) >= 2


def test_start_runs_restore_and_stop_joins_thread():
    ds = FakeDS()
    mon, svc, _, _ = make(ds, F)
    mon.start()
    try:
        deadline = time.monotonic() + 5
        while not ds.calls and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ds.calls, "chu kỳ đầu phải chạy ngay khi start"
        assert mon._thread is not None and mon._thread.name == "anomaly-monitor" and mon._thread.daemon
    finally:
        mon.stop()
    assert not mon._thread.is_alive()


async def test_lifespan_survives_monitor_start_error(monkeypatch, capsys):
    from fastapi import FastAPI

    from src import main

    def boom(settings):
        raise RuntimeError("không dựng được datasource")

    monkeypatch.setattr(main.anomaly_monitor, "maybe_start_monitor", boom)
    async with main.lifespan(FastAPI()):
        pass
    assert "Anomaly detector: off (lỗi khởi động: không dựng được datasource)" in capsys.readouterr().out


def test_live_defaults_are_config_a(monkeypatch):
    """Mặc định chốt 01/12 (cấu hình A): Settings là nguồn sự thật của live, giá trị ghim tường minh."""
    import os

    for k in [k for k in os.environ if k.upper().startswith("ANOMALY_")]:
        monkeypatch.delenv(k)
    s = Settings(_env_file=None)
    assert (s.anomaly_enabled, s.anomaly_z_threshold, s.anomaly_consecutive, s.anomaly_min_failed_per_min) == (
        False, 15.0, 2, 2.0)
    assert (s.anomaly_baseline_minutes, s.anomaly_interval_seconds, s.anomaly_resolve_cycles) == (45, 30, 4)
    mon, *_ = make(None, F)
    p = mon._params
    assert (p.z_threshold, p.consecutive, p.min_failed_per_min, p.baseline_minutes) == (15.0, 2, 2.0, 45)
    assert (p.rel_floor, p.latency_min_delta) == (0.0, None)  # không có setting: no-op


def test_min_failed_per_min_setting_reaches_params():
    mon, *_ = make(None, F, anomaly_min_failed_per_min=3)
    assert mon._params.min_failed_per_min == 3.0


def test_startup_log_prints_z_k_floor(monkeypatch, capsys):
    from src.services import diagnosis_pipeline, incident_service

    monkeypatch.setattr(diagnosis_pipeline, "_live_datasource", lambda: None)
    monkeypatch.setattr(diagnosis_pipeline, "get_diagnosis_pipeline", lambda: FakePipeline())
    monkeypatch.setattr(incident_service, "get_incident_service", lambda: IncidentService(window=timedelta(minutes=10)))
    monkeypatch.setattr(AnomalyMonitor, "start", lambda self: None)
    assert anomaly_monitor.maybe_start_monitor(settings()) is not None
    out = capsys.readouterr().out
    assert "Anomaly detector: on (mỗi 30s, z≥15, k=2, sàn 2 request lỗi/phút, baseline 45 phút)" in out
