"""BARO (MVP-08): phát hiện t̂_A + RobustScorer median/IQR, và rank_suspects dùng BARO."""

from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta

from src.datasources.base import MetricSeries, Sample, TimeWindow
from src.evidence.baro import detect_change_point, robust_scores
from src.evidence.ranking import rank_suspects
from src.models.incident import Alert
from tests.fixtures.fake_datasource import FAULT_AT, ROOT_CAUSE, FakeDataSource

T0 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
STEP = timedelta(seconds=15)
N = 120  # 30 phút
JUMP_AT = 70


def _noise(i: int) -> float:
    return 1.0 + 0.03 * math.sin(i * 1.7) + 0.02 * math.cos(i * 0.9)  # nhiễu xác định ±5%


def _series(service: str, signal: str, base: float, *, jump_at: int | None = None, factor: float = 1.0):
    samples = []
    for i in range(N):
        v = base * _noise(i)
        if jump_at is not None and i >= jump_at:
            v *= factor
        samples.append(Sample(T0 + STEP * i, v))
    return MetricSeries(service, signal, samples)


def _ts(i: int) -> datetime:
    return T0 + STEP * i


# ---------------- detect_change_point ----------------


def test_change_point_found_near_latency_step():
    series = [
        _series("a", "latency_p99_seconds", 0.05, jump_at=JUMP_AT, factor=8.0),
        _series("b", "latency_p99_seconds", 0.04),
        _series("a", "error_ratio", 0.01),
    ]
    t_a = detect_change_point(series)
    assert t_a is not None
    assert abs(t_a - _ts(JUMP_AT)) <= 3 * STEP


def test_no_change_point_on_stationary_noise():
    series = [_series(s, "latency_p99_seconds", 0.05) for s in ("a", "b", "c")]
    assert detect_change_point(series) is None


def _spiky(service: str, base: float, seed: int, *, jump_at: int | None = None, factor: float = 1.0):
    """p99 thật hay có spike lẻ (histogram_quantile): nhiễu Gauss 10% + ~3% điểm gấp 3."""
    rnd = random.Random(seed)
    samples = []
    for i in range(N):
        v = base * (1 + rnd.gauss(0, 0.10))
        if rnd.random() < 0.03:
            v *= 3.0
        if jump_at is not None and i >= jump_at:
            v *= factor
        samples.append(Sample(_ts(i), v))
    return MetricSeries(service, "latency_p99_seconds", samples)


def test_isolated_spikes_are_not_change_points():
    for seed in range(10):
        series = [_spiky(f"s{d}", 0.05 * (d + 1), seed * 100 + d) for d in range(11)]
        assert detect_change_point(series) is None, f"seed {seed}"


def test_change_point_with_spiky_noise_lands_near_fault():
    for seed in range(10):
        series = [
            _spiky(f"s{d}", 0.05 * (d + 1), seed * 100 + d, jump_at=80 if d == 0 else None, factor=3.0)
            for d in range(11)
        ]
        t_a = detect_change_point(series)
        assert t_a is not None and abs(t_a - _ts(80)) <= 4 * STEP, f"seed {seed}: {t_a}"


def test_change_point_ignores_traffic_and_saturation():
    # BARO: chỉ Latency + Errors dùng để phát hiện; CPU / traffic nhảy một mình không phải sự cố
    series = [
        _series("a", "latency_p99_seconds", 0.05),
        _series("a", "request_rate", 10.0, jump_at=JUMP_AT, factor=5.0),
        _series("a", "cpu_cores", 0.2, jump_at=JUMP_AT, factor=5.0),
    ]
    assert detect_change_point(series) is None


# ---------------- robust_scores ----------------


def test_robust_scores_rank_jumping_metric_first():
    series = [
        _series("a", "latency_p99_seconds", 0.05, jump_at=JUMP_AT, factor=8.0),
        _series("b", "latency_p99_seconds", 0.05),
    ]
    scores = robust_scores(series, _ts(JUMP_AT))
    best = max(scores, key=lambda m: m.score)
    assert (best.service, best.signal) == ("a", "latency_p99_seconds")
    other = next(m for m in scores if m.service == "b")
    assert best.score > 10 * other.score
    assert best.first_at is not None and best.first_at >= _ts(JUMP_AT)


def test_robust_scores_use_absolute_deviation():
    # traffic / CPU tụt cũng là bất thường (BARO lấy |x - med|)
    drop = _series("a", "request_rate", 10.0, jump_at=JUMP_AT, factor=0.1)
    flat = _series("b", "request_rate", 10.0)
    scores = {m.service: m.score for m in robust_scores([drop, flat], _ts(JUMP_AT))}
    assert scores["a"] > 10 * scores["b"]


def test_robust_scores_constant_baseline_is_finite():
    # IQR = 0 (error_ratio hằng 0 lúc bình thường): không chia cho 0, vẫn thấy bước nhảy
    const = MetricSeries("a", "error_ratio", [Sample(_ts(i), 0.0 if i < JUMP_AT else 0.3) for i in range(N)])
    still = MetricSeries("b", "error_ratio", [Sample(_ts(i), 0.0) for i in range(N)])
    scores = {m.service: m.score for m in robust_scores([const, still], _ts(JUMP_AT))}
    assert math.isfinite(scores["a"]) and scores["a"] > 0
    assert scores["b"] == 0


def test_ratio_from_zero_does_not_dwarf_real_latency_jump():
    # error_ratio 0 → 0.05 (lỗi lan từ upstream) không được lấn một bước nhảy latency x2 thật
    errs = MetricSeries("checkout", "error_ratio", [Sample(_ts(i), 0.0 if i < JUMP_AT else 0.05) for i in range(N)])
    lat = _series("payment", "latency_p99_seconds", 0.05, jump_at=JUMP_AT, factor=2.0)
    scores = {m.service: m.score for m in robust_scores([errs, lat], _ts(JUMP_AT))}
    assert scores["payment"] > scores["checkout"]


def test_restarts_counter_is_not_scored():
    restarts = MetricSeries("a", "restarts", [Sample(_ts(i), 0.0 if i < JUMP_AT else 1.0) for i in range(N)])
    assert robust_scores([restarts], _ts(JUMP_AT)) == []


def test_robust_scores_handle_unsorted_samples():
    s = _series("a", "latency_p99_seconds", 0.05, jump_at=JUMP_AT, factor=8.0)
    shuffled = MetricSeries("a", s.signal, list(reversed(s.samples)))
    (m,) = robust_scores([shuffled], _ts(JUMP_AT))
    assert m.first_at == _ts(JUMP_AT)


def test_robust_scores_skip_series_without_enough_normal_points():
    short = MetricSeries("a", "latency_p99_seconds", [Sample(_ts(i), 1.0) for i in range(JUMP_AT - 1, N)])
    assert robust_scores([short], _ts(JUMP_AT)) == []


# ---------------- rank_suspects ----------------


def test_rank_suspects_baro_on_fake_case():
    ds = FakeDataSource()
    top = rank_suspects(ds, ds.window())
    assert top[0].service == ROOT_CAUSE
    assert set(top[0].per_method) == {"baro"}
    assert top[0].per_method["baro"] == top[0].score
    assert abs(top[0].first_anomaly_at - FAULT_AT) <= timedelta(minutes=1)
    assert [s.rank for s in top] == list(range(1, len(top) + 1))


def test_first_anomaly_at_is_earliest_metric_of_service():
    # latency của a lệch nhẹ từ 70 (mốc t̂_A), error_ratio nhảy mạnh từ 75: thời điểm đầu tiên là 70
    class DS(_GoldenOnly):
        def metrics(self, window, services=None):
            return [
                _series("a", "latency_p99_seconds", 0.05, jump_at=JUMP_AT, factor=2.0),
                MetricSeries("a", "error_ratio", [Sample(_ts(i), 0.0 if i < JUMP_AT + 5 else 0.5) for i in range(N)]),
                _series("b", "latency_p99_seconds", 0.05),
            ]

    top = rank_suspects(DS(), DS().window())
    assert top[0].service == "a"
    assert top[0].first_anomaly_at <= _ts(JUMP_AT + 1)


class _GoldenOnly:
    """currency-cpu-stress chỉ thấy golden signals: latency checkout tăng rõ hơn currency."""

    name = "golden-only"

    def window(self) -> TimeWindow:
        return TimeWindow(T0, _ts(N - 1))

    def metrics(self, window, services=None):
        return [
            _series("currencyservice", "latency_p99_seconds", 0.02, jump_at=JUMP_AT, factor=1.2),
            _series("checkoutservice", "latency_p99_seconds", 0.20, jump_at=JUMP_AT, factor=1.6),
            _series("frontend", "latency_p99_seconds", 0.30, jump_at=JUMP_AT, factor=1.3),
            _series("productcatalogservice", "latency_p99_seconds", 0.01),
        ]

    def topology(self, window):
        return []

    def logs(self, service, window, limit=200):
        return []

    def traces(self, service, window, limit=20):
        return []


class _CpuStressDS(_GoldenOnly):
    """Như trên + resources(): CPU currency tăng x10 — chỉ thấy root cause nhờ CPU pod."""

    name = "cpu-stress"

    def resources(self, window, services=None):
        return [
            _series("currencyservice", "cpu_cores", 0.1, jump_at=JUMP_AT, factor=10.0),
            _series("checkoutservice", "cpu_cores", 0.1),
        ]


def test_rank_suspects_uses_resources_when_available():
    assert rank_suspects(_GoldenOnly(), _GoldenOnly().window())[0].service == "checkoutservice"
    assert rank_suspects(_CpuStressDS(), _CpuStressDS().window())[0].service == "currencyservice"


class _FlatDS(_CpuStressDS):
    def metrics(self, window, services=None):
        return [
            _series("currencyservice", "latency_p99_seconds", 0.02),
            _series("checkoutservice", "latency_p99_seconds", 0.20),
        ]

    def resources(self, window, services=None):
        return [_series("currencyservice", "cpu_cores", 0.1, jump_at=JUMP_AT, factor=10.0)]


def test_rank_suspects_empty_without_change_point_or_alerts():
    ds = _FlatDS()
    assert rank_suspects(ds, ds.window()) == []


def test_rank_suspects_falls_back_to_earliest_alert():
    # không thấy change point trên latency/errors nhưng incident live có alert → t̂_A = alert sớm nhất
    ds = _FlatDS()
    alerts = [
        Alert(
            source="alertmanager", dedup_key="x", name="CPUHigh", service="currencyservice", starts_at=_ts(JUMP_AT + 4)
        ),
        Alert(
            source="alertmanager", dedup_key="y", name="CPUHigh", service="currencyservice", starts_at=_ts(JUMP_AT + 2)
        ),
    ]
    top = rank_suspects(ds, ds.window(), alerts=alerts)
    assert top and top[0].service == "currencyservice"


def test_alert_fallback_backs_off_alert_delay():
    # alert firing trễ ~1.5 phút sau lỗi (for: + rate window): t̂_A lùi lại để đoạn abnormal bắt đầu đúng
    ds = _FlatDS()
    alerts = [
        Alert(
            source="alertmanager", dedup_key="x", name="CPUHigh", service="currencyservice", starts_at=_ts(JUMP_AT + 6)
        )
    ]
    top = rank_suspects(ds, ds.window(), alerts=alerts)
    assert top[0].first_anomaly_at <= _ts(JUMP_AT + 1)
