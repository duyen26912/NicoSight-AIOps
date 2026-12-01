"""Phát hiện bất thường robust z-score median/MAD theo từng golden signal (ticket G4-01).

Thuần Python (chỉ `statistics`), xác định, không I/O. Dùng chung cho script fit offline và
monitor nền live; cả hai đưa chuỗi qua `resample` trước để "k chu kỳ" luôn là k × 30 s
(Prometheus live trả bước 15 s, xem `live.py:_step_for`).

Nguồn: cùng họ RobustScorer của BARO (Pham và cộng sự, FSE 2024; bản dùng ở `baro.py` chia
cho IQR). Ở đây thang chia là MAD nhân 1.4826: với phân phối chuẩn, MAD = σ · Φ⁻¹(3/4)
≈ 0.6745 σ, nên 1.4826 · MAD (= MAD / 0.6745) là ước lượng vững của σ, và z thu được đọc
được như z-score thông thường (ngưỡng 4 ≈ 4σ) mà không bị chính spike kéo theo như mean/std.

Quy tắc `detect`:
- Điểm đánh giá = `consecutive` mẫu cuối. Baseline = mẫu trong `[e − baseline_minutes, e)`
  với e = min(t_eval_đầu, baseline_end) nếu có `baseline_end`, không thì e = t_eval_đầu.
  Neo cửa sổ ở `baseline_end` (không chỉ cắt mép trên) để baseline ĐÓNG BĂNG khi đang firing:
  sự cố kéo dài quá `baseline_minutes` vẫn còn đủ baseline, không bị đọc nhầm thành hồi phục.
  `baseline_end` phải tz-aware như ts của mẫu. Baseline ít hơn `min_baseline_points` điểm → None.
- Báo khi MỌI điểm đánh giá có |z| ≥ `z_threshold`, cùng chiều, chiều được `SIGNAL_RULES`
  cho phép, và |value − median| ≥ `min_delta` (trên mọi điểm đánh giá).
- Thang chia luôn ≥ `scale_floor` của tín hiệu: chuỗi hằng (MAD = 0, hay gặp với
  error_ratio = 0) không biến một dao động nhỏ thành z khổng lồ.
- Sàn tương đối (chỉ tín hiệu có `SignalRule.relative`, hiện là latency): với
  r = `rel_floor` · |median baseline|, thang chia = max(1.4826 · MAD, scale_floor, r) và
  min_delta hiệu lực = max(min_delta, r). Sàn tỉ lệ với median baseline để bỏ qua các spike nhỏ
  so với latency điển hình của chính service đó (cùng Δ là nhỏ với service chậm, lớn với
  service nhanh); `rel_floor` = 0 (mặc định) giữ nguyên hành vi cũ. error_ratio /
  request_rate không dùng sàn tương đối.
- `latency_min_delta` (chỉ tín hiệu có `SignalRule.tunable_min_delta`, hiện là latency): khác
  None thì thay `min_delta` của luật (scale_floor giữ nguyên); None (mặc định) = giá trị trong
  `SIGNAL_RULES`. Kết hợp với sàn tương đối: min_delta hiệu lực = max(min_delta đó, r).
- Tín hiệu không có trong `SIGNAL_RULES` → None.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean, median
from typing import Literal

from src.datasources.base import MetricSeries, Sample

Direction = Literal["up", "down", "both"]

MAD_TO_SIGMA = 1.4826  # 1 / Φ⁻¹(3/4): đưa MAD về thang σ của phân phối chuẩn


@dataclass(frozen=True)
class SignalRule:
    """Luật theo tín hiệu: chiều được báo, sàn thang chia, độ lệch tuyệt đối tối thiểu, và có áp
    sàn tương đối `AnomalyParams.rel_floor` hay không."""

    direction: Direction
    scale_floor: float
    min_delta: float
    relative: bool = False
    tunable_min_delta: bool = False  # `AnomalyParams.latency_min_delta` được ghi đè min_delta


# Giá trị khởi điểm. Script fit offline (Task 2) fit `z_threshold`, `consecutive`, `rel_floor`,
# `latency_min_delta`.
SIGNAL_RULES: dict[str, SignalRule] = {
    "error_ratio": SignalRule(direction="up", scale_floor=0.005, min_delta=0.01),
    "latency_p99_seconds": SignalRule(direction="up", scale_floor=0.02, min_delta=0.05, relative=True,
                                      tunable_min_delta=True),
    "request_rate": SignalRule(direction="both", scale_floor=0.05, min_delta=0.1),
}


@dataclass(frozen=True)
class AnomalyParams:
    z_threshold: float = 4.0
    consecutive: int = 2  # số chu kỳ (mẫu sau resample) liên tiếp phải vượt ngưỡng
    baseline_minutes: int = 45
    min_baseline_points: int = 10
    rel_floor: float = 0.0  # sàn tương đối × |median baseline|, chỉ tín hiệu `SignalRule.relative`
    latency_min_delta: float | None = None  # None → min_delta của SIGNAL_RULES; chỉ `tunable_min_delta`


@dataclass(frozen=True)
class Detection:
    """Một tín hiệu của một service đang bất thường. `z` / `value` là của điểm cuối."""

    service: str
    signal: str
    direction: Literal["up", "down"]
    z: float
    value: float
    baseline_median: float
    first_seen: datetime  # ts của điểm đánh giá đầu tiên


def robust_z(baseline: Sequence[float], value: float, scale_floor: float) -> float:
    """(value − median) / max(1.4826 · MAD, scale_floor). `baseline` phải khác rỗng.

    `scale_floor` là sàn hiệu lực: `detect` truyền max(sàn tuyệt đối, sàn tương đối) vào đây."""
    med = median(baseline)
    mad = median(abs(x - med) for x in baseline)
    return (value - med) / max(MAD_TO_SIGMA * mad, scale_floor)


def resample(series: MetricSeries, step_s: int = 30) -> MetricSeries:
    """Gom chuỗi về bước `step_s` giây: trung bình theo bucket neo ở mẫu đầu.

    Bucket i = [t0 + i·step, t0 + (i+1)·step), ts của mẫu ra = đầu bucket; bucket rỗng (lỗ dữ
    liệu) bị bỏ. Bucket CUỐI bị bỏ nếu cụt, tức dữ liệu chưa phủ tới hết bucket: mẫu cuối +
    bước gốc (median khoảng cách giữa các mẫu) < cuối bucket. Không có bước gốc (1 mẫu) thì
    coi bước gốc = `step_s`.
    """
    samples = sorted(series.samples, key=lambda s: s.ts)
    out = MetricSeries(series.service, series.signal, [], series.query)
    if not samples:
        return out
    step = timedelta(seconds=step_s)
    t0 = samples[0].ts
    buckets: dict[int, list[float]] = {}
    for s in samples:
        buckets.setdefault(int((s.ts - t0) / step), []).append(s.value)
    diffs = [b.ts - a.ts for a, b in zip(samples, samples[1:]) if b.ts > a.ts]
    native = median(diffs) if diffs else step
    covered_until = samples[-1].ts + native
    last = max(buckets)
    if t0 + step * (last + 1) > covered_until:
        del buckets[last]
    out.samples = [Sample(t0 + step * i, mean(buckets[i])) for i in sorted(buckets)]
    return out


def detect(
    series: MetricSeries,
    params: AnomalyParams,
    *,
    baseline_end: datetime | None = None,
) -> Detection | None:
    """Báo bất thường nếu `consecutive` mẫu cuối cùng lệch baseline (quy tắc ở docstring module)."""
    rule = SIGNAL_RULES.get(series.signal)
    k = params.consecutive
    if rule is None or k < 1 or len(series.samples) < k:
        return None
    samples = sorted(series.samples, key=lambda s: s.ts)
    evals = samples[-k:]
    if not all(math.isfinite(s.value) for s in evals):
        return None
    t_eval = evals[0].ts
    end = t_eval if baseline_end is None else min(t_eval, baseline_end)
    start = end - timedelta(minutes=params.baseline_minutes)
    baseline = [s.value for s in samples[:-k] if start <= s.ts < end and math.isfinite(s.value)]
    if len(baseline) < params.min_baseline_points:
        return None

    med = median(baseline)
    rel = params.rel_floor * abs(med) if rule.relative else 0.0
    base_delta = rule.min_delta
    if rule.tunable_min_delta and params.latency_min_delta is not None:
        base_delta = params.latency_min_delta
    scale_floor, min_delta = max(rule.scale_floor, rel), max(base_delta, rel)
    zs = [robust_z(baseline, s.value, scale_floor) for s in evals]
    if not all(abs(z) >= params.z_threshold for z in zs):
        return None
    if not all(abs(s.value - med) >= min_delta for s in evals):
        return None
    if all(z > 0 for z in zs):
        direction: Literal["up", "down"] = "up"
    elif all(z < 0 for z in zs):
        direction = "down"
    else:
        return None  # lệch hai chiều trái nhau: không phải một sự cố nhất quán
    if rule.direction != "both" and rule.direction != direction:
        return None
    return Detection(
        service=series.service,
        signal=series.signal,
        direction=direction,
        z=zs[-1],
        value=evals[-1].value,
        baseline_median=med,
        first_seen=t_eval,
    )


def scan(
    series: Iterable[MetricSeries],
    params: AnomalyParams,
    *,
    baseline_end: dict[tuple[str, str], datetime] | None = None,
) -> list[Detection]:
    """`detect` trên từng chuỗi; `baseline_end` tra theo (service, signal). Sắp theo |z| giảm dần."""
    ends = baseline_end or {}
    found = [d for s in series if (d := detect(s, params, baseline_end=ends.get((s.service, s.signal)))) is not None]
    return sorted(found, key=lambda d: abs(d.z), reverse=True)
