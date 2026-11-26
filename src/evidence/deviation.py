"""Độ lệch có dấu của tín hiệu so với nền trước alert_time (G4-07 → dùng chung từ G4-11).

Chuyển nguyên từ `scripts/build_train_cards.py` (thẻ sự cố Train) để agent và công cụ phân tích dùng cùng một
cách đo với thẻ: nền = các mẫu trước `t_a`, thang chia median / IQR như BARO, so với trung bình sau `t_a`.
Dùng lại các hàm nội bộ `MIN_NORMAL`, `_robust_center_scale`, `_scale_floor` của `src/evidence/baro.py` (script thẻ
đã dùng chúng từ G4-07) để cùng thang với RobustScorer. Xác định, không LLM, chỉ stdlib.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from statistics import fmean

from src.datasources.base import MetricSeries
from src.evidence.baro import MIN_NORMAL, _robust_center_scale, _scale_floor

Z_CAP = 99.0
# Mức lệch cần cả hai điều kiện: z theo IQR của nền (như BARO) VÀ độ lệch tương đối của trung bình sau alert so với
# median nền. Chỉ z thì bão hòa với tín hiệu nền rất phẳng (memory ×1.02 vẫn z ≫ 10); chỉ tỉ lệ thì nhiễu với
# tín hiệu nền dao động mạnh. Ngưỡng "rất mạnh" ×1.5 khớp `_is_anomalous` của src/agents/collect.py.
Z_WEAK, Z_STRONG = 3.0, 10.0
REL_WEAK, REL_STRONG = 0.10, 0.50

# Nhãn tiếng Việt cho tín hiệu của ReplayDataSource (khớp tên agent thấy trong bằng chứng).
SIGNAL_LABELS = {
    "cpu": "CPU",
    "memory_bytes": "memory",
    "diskio": "disk I/O",
    "socket": "socket",
    "latency_p99_seconds": "latency",
    "workload": "lưu lượng (workload)",
    "error": "lỗi",
    "error_ratio": "tỉ lệ lỗi",
    "request_rate": "lưu lượng",
}


@dataclass(frozen=True)
class Deviation:
    service: str
    signal: str
    z: float  # có dấu: + tăng, − giảm so với nền
    ratio: float | None  # trung bình sau alert / median nền (None khi nền ~0)


def deviations(series: list[MetricSeries], t_a: datetime) -> list[Deviation]:
    """Độ lệch có dấu của trung bình sau `t_a` so với nền trước `t_a` (median / IQR như BARO) của từng tín hiệu."""
    out = []
    for ms in series:
        samples = sorted(ms.samples, key=lambda s: s.ts)
        normal = [s.value for s in samples if s.ts < t_a]
        abnormal = [s.value for s in samples if s.ts >= t_a]
        if len(normal) < MIN_NORMAL or not abnormal:
            continue
        med, scale = _robust_center_scale(normal, _scale_floor(ms.signal))
        # Cùng một đại lượng (trung bình sau alert) cho z và tỉ lệ, để hướng tăng / giảm luôn khớp nhau.
        after = fmean(abnormal)
        z = max(-Z_CAP, min(Z_CAP, (after - med) / scale))
        ratio = after / med if abs(med) > 1e-9 else None
        out.append(Deviation(ms.service, ms.signal, round(z, 1), round(ratio, 2) if ratio is not None else None))
    return out


def level(d: Deviation) -> int:
    """0 = bình thường, 1 = lệch, 2 = lệch rất mạnh."""
    rel = abs(d.ratio - 1) if d.ratio is not None and d.ratio > 0 else None
    if abs(d.z) < Z_WEAK or (rel is not None and rel < REL_WEAK):
        return 0
    return 2 if abs(d.z) >= Z_STRONG and (rel is None or rel >= REL_STRONG) else 1


def describe(d: Deviation) -> str:
    label = SIGNAL_LABELS.get(d.signal, d.signal)
    lv = level(d)
    if lv == 0:
        return f"{label}: bình thường"
    verb = "tăng" if d.z > 0 else "giảm"
    strength = " rất mạnh" if lv == 2 else ""
    extra = f", ×{d.ratio:g} so với nền" if d.ratio is not None and d.ratio > 0 else ""
    return f"{label}: {verb}{strength} (z={d.z:+g}{extra})"
