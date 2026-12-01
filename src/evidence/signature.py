"""Mô tả dấu hiệu của sự cố bằng chữ, một hàm dùng chung cho thẻ Train (G4-07) và truy vấn RAG (G4-08).

Thẻ sự cố Train (`scripts/build_train_cards.py`) và truy vấn lúc chẩn đoán (`src/agents/tools/rag.py`) phải cùng
"ngôn ngữ": đo bằng text-embedding-3-small trên Train, truy vấn gõ tay khác định dạng ("memory tăng rất mạnh,
latency tăng") trả về thẻ `cpu` thay vì `mem`. Vì vậy cả hai sinh bằng đúng các hàm ở đây: độ lệch có dấu của trung
bình sau mốc `t_a` so với nền trước `t_a` (median / IQR như BARO), rồi `describe()` thành dòng chữ.

Không LLM, xác định: cùng dữ liệu → cùng chữ.
"""

from __future__ import annotations

import math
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
MAX_AFFECTED = 4

# Nhãn tiếng Việt cho tín hiệu (replay RCAEval + live). Tên tín hiệu live cùng nghĩa dùng cùng nhãn để truy vấn
# live vẫn khớp thẻ Train (vd. `cpu_cores` của Prometheus và `cpu` của RCAEval đều là "CPU").
SIGNAL_LABELS = {
    "cpu": "CPU",
    "cpu_cores": "CPU",
    "cpu_throttle_ratio": "CPU bị throttle",
    "memory_bytes": "memory",
    "memory_limit_ratio": "memory/limit",
    "diskio": "disk I/O",
    "socket": "socket",
    "latency_p99_seconds": "latency",
    "workload": "lưu lượng (workload)",
    "error": "lỗi",
    "error_ratio": "tỉ lệ lỗi",
    "request_rate": "lưu lượng",
}
# Không phải dấu hiệu của chính service: số restart tích luỹ (pod mới thấy qua bằng chứng pod) và tín hiệu theo cạnh.
SKIP_SIGNALS = frozenset({"restarts"})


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
        if ms.signal in SKIP_SIGNALS or "->" in ms.service:
            continue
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


def order_key(d: Deviation) -> tuple:
    effect = abs(math.log(d.ratio)) if d.ratio is not None and d.ratio > 0 else abs(d.z) / Z_CAP
    return (-level(d), -effect, d.service, d.signal)


def describe(d: Deviation) -> str:
    label = SIGNAL_LABELS.get(d.signal, d.signal)
    lv = level(d)
    if lv == 0:
        return f"{label}: bình thường"
    verb = "tăng" if d.z > 0 else "giảm"
    strength = " rất mạnh" if lv == 2 else ""
    extra = f", ×{d.ratio:g} so với nền" if d.ratio is not None and d.ratio > 0 else ""
    return f"{label}: {verb}{strength} (z={d.z:+g}{extra})"


def split_root(devs: list[Deviation], root: str) -> tuple[list[Deviation], list[Deviation]]:
    """(dấu hiệu của `root` đã sắp, tối đa MAX_AFFECTED service khác lệch mạnh nhất — mỗi service một dòng)."""
    root_devs = sorted((d for d in devs if d.service == root), key=order_key)
    others = sorted((d for d in devs if d.service != root and level(d) > 0), key=order_key)
    affected, seen = [], set()
    for d in others:
        if d.service not in seen:
            seen.add(d.service)
            affected.append(d)
        if len(affected) == MAX_AFFECTED:
            break
    return root_devs, affected


def signature_sections(root_devs: list[Deviation], affected: list[Deviation]) -> list[str]:
    """Hai mục dấu hiệu của thẻ Train, đúng phần kho đem nhúng (`card_embed_text`: từ '## Dấu hiệu' tới trước
    '## Kết luận'). Truy vấn RAG dùng nguyên hàm này với `root` = một nghi phạm."""
    signature_lines = [f"- {describe(d)}" for d in root_devs] or ["- (không có tín hiệu đủ dài để so nền)"]
    affected_lines = [f"- {d.service} {describe(d)}" for d in affected] or ["- không service nào lệch rõ"]
    return [
        "## Dấu hiệu ở service gốc",
        *signature_lines,
        "",
        "## Service khác bị lệch mạnh nhất",
        *affected_lines,
    ]


def signature_query(devs: list[Deviation], root: str) -> str:
    """Truy vấn RAG "nếu `root` là service gốc": cùng chữ với phần nhúng của thẻ Train."""
    root_devs, affected = split_root(devs, root)
    return "\n".join(signature_sections(root_devs, affected)).strip()
