"""G4-01: lõi robust z-score median/MAD, báo khi ≥ k chu kỳ liên tiếp."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import pytest

from src.datasources.base import MetricSeries, Sample
from src.evidence.anomaly import (
    SIGNAL_RULES,
    AnomalyParams,
    Detection,
    detect,
    resample,
    robust_z,
    scan,
)

T0 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
PARAMS = AnomalyParams()  # z 4.0, k = 2, baseline 45 phút, tối thiểu 10 điểm


def _series(values, signal, step_s=30, service="checkoutservice"):
    samples = [Sample(T0 + timedelta(seconds=step_s * i), float(v)) for i, v in enumerate(values)]
    return MetricSeries(service, signal, samples)


# ---------------- robust_z / SIGNAL_RULES ----------------


def test_signal_rules_start_values():
    assert SIGNAL_RULES["error_ratio"].direction == "up"
    assert SIGNAL_RULES["error_ratio"].scale_floor == 0.005
    assert SIGNAL_RULES["error_ratio"].min_delta == 0.01
    assert SIGNAL_RULES["latency_p99_seconds"].direction == "up"
    assert SIGNAL_RULES["latency_p99_seconds"].scale_floor == 0.02
    assert SIGNAL_RULES["latency_p99_seconds"].min_delta == 0.05
    assert SIGNAL_RULES["request_rate"].direction == "both"
    assert SIGNAL_RULES["request_rate"].scale_floor == 0.05
    assert SIGNAL_RULES["request_rate"].min_delta == 0.1


def test_robust_z_uses_mad_and_floor():
    baseline = [1.0, 2.0, 3.0, 4.0, 5.0]  # median 3, MAD 1
    assert robust_z(baseline, 6.0, 0.001) == pytest.approx(3.0 / 1.4826)
    assert robust_z([0.0] * 10, 0.2, 0.005) == pytest.approx(40.0)  # MAD 0 → sàn


# ---------------- detect ----------------


def test_flat_series_no_detection():
    assert detect(_series([0.0] * 60, "error_ratio"), PARAMS) is None


def test_noise_no_detection():
    rng = random.Random(42)
    values = [0.1 + rng.uniform(-0.005, 0.005) for _ in range(60)]
    assert detect(_series(values, "latency_p99_seconds"), PARAMS) is None


def test_single_spike_not_enough():
    values = [0.1] * 58 + [0.9, 0.1]
    assert detect(_series(values, "latency_p99_seconds"), PARAMS) is None


def test_sustained_spike_detected():
    series = _series([0.1] * 58 + [0.9, 0.9], "latency_p99_seconds")
    det = detect(series, PARAMS)
    assert isinstance(det, Detection)
    assert det.direction == "up"
    assert det.signal == "latency_p99_seconds"
    assert det.service == "checkoutservice"
    assert det.first_seen == series.samples[58].ts  # điểm thứ 59
    assert det.value == pytest.approx(0.9)
    assert det.baseline_median == pytest.approx(0.1)
    assert det.z >= PARAMS.z_threshold


def test_step_change_detected():
    full = _series([0.0] * 50 + [0.2] * 10, "error_ratio")
    cut = MetricSeries(full.service, full.signal, full.samples[:52])  # chỉ xét tới điểm 52
    det = detect(cut, PARAMS)
    assert det is not None
    assert det.direction == "up"
    assert det.z > 4
    assert det.first_seen == full.samples[50].ts


def test_traffic_drop_detected_up_ignored_for_errors_down():
    det = detect(_series([10.0] * 58 + [0.0, 0.0], "request_rate"), PARAMS)
    assert det is not None
    assert det.direction == "down"
    assert det.z < 0
    # error_ratio chỉ báo chiều tăng: giảm 0.2 → 0 không phải sự cố
    assert detect(_series([0.2] * 58 + [0.0, 0.0], "error_ratio"), PARAMS) is None


def test_mad_zero_small_delta_ignored():
    assert detect(_series([0.0] * 58 + [0.004, 0.004], "error_ratio"), PARAMS) is None


def test_min_delta_blocks_high_z():
    # z = 0.009 / 0.005 = 1.8 vượt ngưỡng đã hạ xuống 1.0, nhưng |Δ| < min_delta 0.01 → không báo
    params = AnomalyParams(z_threshold=1.0)
    assert detect(_series([0.0] * 58 + [0.009, 0.009], "error_ratio"), params) is None


def test_short_baseline_none():
    values = [0.1] * 9 + [0.9, 0.9]  # 9 điểm baseline < min_baseline_points 10
    assert detect(_series(values, "latency_p99_seconds"), PARAMS) is None
    values = [0.1] * 10 + [0.9, 0.9]  # đủ 10 điểm → báo
    assert detect(_series(values, "latency_p99_seconds"), PARAMS) is not None


def test_empty_series_none():
    assert detect(MetricSeries("a", "error_ratio", []), PARAMS) is None


def test_unknown_signal_none():
    assert detect(_series([0.0] * 58 + [5.0, 5.0], "cpu_cores"), PARAMS) is None


def test_baseline_window_limited_to_baseline_minutes():
    # Đoạn cao cũ nằm ngoài cửa sổ 45 phút (90 điểm × 30 s) không được tính vào baseline.
    values = [5.0] * 100 + [0.1] * 90 + [0.9, 0.9]
    det = detect(_series(values, "latency_p99_seconds"), PARAMS)
    assert det is not None
    assert det.baseline_median == pytest.approx(0.1)


def test_baseline_end_excludes_incident():
    series = _series([0.1] * 30 + [0.9] * 40, "latency_p99_seconds")
    # Không có baseline_end: 38 điểm bất thường lấn baseline (median 0.9) → không báo.
    assert detect(series, PARAMS) is None
    det = detect(series, PARAMS, baseline_end=series.samples[30].ts)
    assert det is not None
    assert det.direction == "up"
    assert det.value == pytest.approx(0.9)
    assert det.baseline_median == pytest.approx(0.1)
    assert det.first_seen == series.samples[68].ts  # vẫn báo ở điểm cuối


def test_baseline_end_long_incident_beyond_window():
    # baseline 10 phút = 20 điểm × 30 s; sự cố 40 điểm (20 phút) > baseline_minutes.
    params = AnomalyParams(baseline_minutes=10)
    series = _series([0.1] * 30 + [0.9] * 40, "latency_p99_seconds")
    det = detect(series, params, baseline_end=series.samples[30].ts)
    assert det is not None  # baseline đóng băng ở [baseline_end − 10 phút, baseline_end)
    assert det.direction == "up"
    assert det.baseline_median == pytest.approx(0.1)
    assert det.first_seen == series.samples[68].ts


# ---------------- scan ----------------


def test_scan_sorted_by_abs_z():
    series = [
        _series([0.1] * 58 + [0.3, 0.3], "latency_p99_seconds", service="a"),  # z = 10
        _series([10.0] * 58 + [0.0, 0.0], "request_rate", service="b"),  # z = -200
        _series([0.0] * 58 + [0.1, 0.1], "error_ratio", service="c"),  # z = 20
        _series([0.0] * 60, "error_ratio", service="d"),  # không báo
    ]
    dets = scan(series, PARAMS)
    assert [d.service for d in dets] == ["b", "c", "a"]
    assert [abs(d.z) for d in dets] == sorted((abs(d.z) for d in dets), reverse=True)


def test_scan_passes_baseline_end_per_series():
    s = _series([0.1] * 30 + [0.9] * 40, "latency_p99_seconds", service="a")
    assert scan([s], PARAMS) == []
    dets = scan([s], PARAMS, baseline_end={("a", "latency_p99_seconds"): s.samples[30].ts})
    assert len(dets) == 1 and dets[0].service == "a"


# ---------------- resample ----------------


def test_resample_mean_and_drop_partial():
    s = _series(list(range(95)), "request_rate", step_s=1)
    out = resample(s, 30)
    assert len(out.samples) == 3  # bucket cụt 90–94 bị bỏ
    assert [x.value for x in out.samples] == pytest.approx([14.5, 44.5, 74.5])
    assert [x.ts for x in out.samples] == [T0 + timedelta(seconds=30 * i) for i in range(3)]
    assert out.service == s.service and out.signal == s.signal

    s15 = _series([1, 3, 5, 7, 9, 11, 13, 15], "request_rate", step_s=15)
    out15 = resample(s15, 30)
    assert len(out15.samples) == 4
    assert [x.value for x in out15.samples] == pytest.approx([2.0, 6.0, 10.0, 14.0])


def test_resample_empty():
    assert resample(MetricSeries("a", "error_ratio", []), 30).samples == []


# ---------------- rel_floor (sàn tương đối, chỉ latency) ----------------


def test_rel_floor_default_zero_and_only_latency_relative():
    assert AnomalyParams().rel_floor == 0.0
    assert SIGNAL_RULES["latency_p99_seconds"].relative is True
    assert SIGNAL_RULES["error_ratio"].relative is False
    assert SIGNAL_RULES["request_rate"].relative is False


@pytest.mark.parametrize("values,signal", [
    ([0.1] * 58 + [0.9, 0.9], "latency_p99_seconds"),
    ([0.0] * 58 + [0.1, 0.1], "error_ratio"),
    ([10.0] * 58 + [0.0, 0.0], "request_rate"),
    ([0.1] * 58 + [0.12, 0.12], "latency_p99_seconds"),
])
def test_rel_floor_zero_reproduces_old_results(values, signal):
    s = _series(values, signal)
    assert detect(s, AnomalyParams(rel_floor=0.0)) == detect(s, PARAMS)


def _jittered_latency(base, n, rng):
    return [base * (1 + rng.uniform(-0.01, 0.01)) for _ in range(n)]


def test_rel_floor_suppresses_spike_below_relative_floor_but_keeps_large_shift():
    rng = random.Random(7)
    base = _jittered_latency(0.3, 58, rng)  # median ~0.3 s, MAD nhỏ → thang = scale_floor 0.02
    spike = _series(base + [0.45, 0.45], "latency_p99_seconds")  # Δ 0.15: z ≈ 7.5 với sàn tuyệt đối
    assert detect(spike, AnomalyParams(rel_floor=0.0)) is not None
    # sàn tương đối 0.2 × 0.3 = 0.06 → z ≈ 2.5 < 4: không báo
    assert detect(spike, AnomalyParams(rel_floor=0.2)) is None
    shift = _series(base + [3.0, 3.0], "latency_p99_seconds")  # lệch lớn, kéo dài: vẫn báo
    det = detect(shift, AnomalyParams(rel_floor=0.2))
    assert det is not None and det.direction == "up"
    assert det.z == pytest.approx((3.0 - det.baseline_median) / (0.2 * det.baseline_median))


def test_rel_floor_raises_min_delta_for_latency():
    # z_threshold thấp để chỉ min_delta quyết định: Δ 0.055 ≥ min_delta 0.05 nhưng < 0.2 × 0.3 = 0.06
    s = _series([0.3] * 58 + [0.355, 0.355], "latency_p99_seconds")
    assert detect(s, AnomalyParams(z_threshold=0.5, rel_floor=0.0)) is not None
    assert detect(s, AnomalyParams(z_threshold=0.5, rel_floor=0.2)) is None


@pytest.mark.parametrize("values,signal", [
    ([0.2] * 58 + [0.3, 0.3], "error_ratio"),  # Δ 0.1 ≪ 10 × 0.2
    ([10.0] * 58 + [8.0, 8.0], "request_rate"),  # Δ 2 ≪ 10 × 10
])
def test_rel_floor_no_effect_on_error_ratio_and_request_rate(values, signal):
    s = _series(values, signal)
    old = detect(s, PARAMS)
    assert old is not None
    assert detect(s, AnomalyParams(rel_floor=10.0)) == old


# ---------------- latency_min_delta (ghi đè min_delta của latency) ----------------


def test_latency_min_delta_default_none_and_only_latency_tunable():
    assert AnomalyParams().latency_min_delta is None
    assert SIGNAL_RULES["latency_p99_seconds"].tunable_min_delta is True
    assert SIGNAL_RULES["error_ratio"].tunable_min_delta is False
    assert SIGNAL_RULES["request_rate"].tunable_min_delta is False


@pytest.mark.parametrize("values,signal", [
    ([0.1] * 58 + [0.9, 0.9], "latency_p99_seconds"),
    ([0.1] * 58 + [0.16, 0.16], "latency_p99_seconds"),
    ([0.0] * 58 + [0.1, 0.1], "error_ratio"),
])
def test_latency_min_delta_none_reproduces_old_results(values, signal):
    s = _series(values, signal)
    assert detect(s, AnomalyParams(latency_min_delta=None)) == detect(s, PARAMS)


def test_latency_min_delta_suppresses_deviation_below_it():
    s = _series([0.1] * 58 + [0.2, 0.2], "latency_p99_seconds")  # Δ 0.1 s, z = 0.1 / 0.02 = 5
    assert detect(s, AnomalyParams(latency_min_delta=0.05)) is not None
    assert detect(s, AnomalyParams(latency_min_delta=0.2)) is None
    # vẫn lấy max với sàn tương đối: 1.0 × 0.1 = 0.1 > 0.05 → Δ 0.1 vừa đủ, nhưng z = 0.1 / 0.1 = 1 < 4
    assert detect(s, AnomalyParams(latency_min_delta=0.05, rel_floor=1.0)) is None


@pytest.mark.parametrize("values,signal", [
    ([0.0] * 58 + [0.1, 0.1], "error_ratio"),  # Δ 0.1 < 0.2
    ([10.0] * 58 + [9.85, 9.85], "request_rate"),  # Δ 0.15 < 0.2, z = −3
])
def test_latency_min_delta_no_effect_on_other_signals(values, signal):
    s = _series(values, signal)
    old = detect(s, AnomalyParams(z_threshold=2.0))
    assert old is not None
    assert detect(s, AnomalyParams(z_threshold=2.0, latency_min_delta=0.2)) == old


# ---------------- sàn request lỗi / phút (scan) ----------------

FLOOR = AnomalyParams(min_failed_per_min=2.0)


def _err_case(err_tail: float, rps: float, n: int = 60, service: str = "paymentservice"):
    """error_ratio 0 rồi `err_tail` ở 2 điểm cuối; request_rate hằng `rps` (req/s) cùng mốc."""
    er = _series([0.0] * (n - 2) + [err_tail] * 2, "error_ratio", service=service)
    rr = _series([rps] * n, "request_rate", service=service)
    return er, rr


def test_failed_floor_default_zero():
    assert AnomalyParams().min_failed_per_min == 0.0


def test_failed_floor_blocks_single_failed_request_blip():
    er, rr = _err_case(1 / 12, 0.2)  # 12 req/phút, 1 lỗi → 1 lỗi/phút < 2
    assert [d.signal for d in scan([er, rr], PARAMS)] == ["error_ratio"]
    stats: dict[str, int] = {}
    assert scan([er, rr], FLOOR, stats=stats) == []
    assert stats == {"failed_floor_dropped": 1}


def test_failed_floor_keeps_many_failed_requests():
    er, rr = _err_case(0.5, 1.0)  # 60 req/phút, 30 lỗi/phút
    assert [d.signal for d in scan([er, rr], FLOOR)] == ["error_ratio"]


def test_failed_floor_needs_every_eval_point():
    er = _series([0.0] * 58 + [0.5, 1 / 12], "error_ratio", service="paymentservice")
    rr = _series([1.0] * 58 + [1.0, 0.2], "request_rate", service="paymentservice")  # điểm cuối 1 lỗi/phút
    assert scan([er, rr], PARAMS) and scan([er, rr], FLOOR) == []


def test_failed_floor_missing_request_rate_keeps_detection():
    er, rr = _err_case(1 / 12, 0.2)
    stats: dict[str, int] = {}
    assert [d.signal for d in scan([er], FLOOR, stats=stats)] == ["error_ratio"]
    rr.samples = rr.samples[:-1]  # thiếu đúng mốc đánh giá cuối
    assert [d.signal for d in scan([er, rr], FLOOR, stats=stats)] == ["error_ratio"]
    assert stats == {"failed_floor_no_rate": 2}


def test_failed_floor_uses_same_service_rate():
    er, _ = _err_case(1 / 12, 0.2, service="paymentservice")
    busy = _series([10.0] * 60, "request_rate", service="frontend")  # service khác, nhiều traffic: không dùng
    assert scan([er, busy], FLOOR, stats={}) != []  # thiếu rate của chính payment → giữ
    _, rr = _err_case(1 / 12, 0.2, service="paymentservice")
    assert scan([er, rr, busy], FLOOR) == []


def test_failed_floor_does_not_touch_latency_or_request_rate():
    lat = _series([0.1] * 58 + [2.0, 2.0], "latency_p99_seconds")
    rr = _series([10.0] * 58 + [0.5, 0.5], "request_rate")
    want = [(d.service, d.signal) for d in scan([lat, rr], PARAMS)]
    assert len(want) == 2 and [(d.service, d.signal) for d in scan([lat, rr], AnomalyParams(min_failed_per_min=50))] == want


@pytest.mark.parametrize("tail", [1 / 12, 0.5])
def test_failed_floor_zero_reproduces_old_results(tail):
    er, rr = _err_case(tail, 0.2)
    assert scan([er, rr], AnomalyParams(min_failed_per_min=0.0)) == scan([er, rr], PARAMS)


def test_failed_floor_matches_rate_offset_half_step():
    """error_ratio bắt đầu muộn 15 s (điểm NaN đầu bị bỏ) → bucket lệch request_rate nửa bước: vẫn khớp."""
    er, rr = _err_case(1 / 12, 0.2)
    er.samples = [Sample(x.ts + timedelta(seconds=15), x.value) for x in er.samples]
    stats: dict[str, int] = {}
    assert scan([er, rr], FLOOR, stats=stats) == [] and stats == {"failed_floor_dropped": 1}
    er.samples = [Sample(x.ts + timedelta(seconds=30), x.value) for x in er.samples]  # lệch 45 s: quá nửa bước
    stats = {}
    assert [d.signal for d in scan([er, rr], FLOOR, stats=stats)] == ["error_ratio"]
    assert stats == {"failed_floor_no_rate": 1}
