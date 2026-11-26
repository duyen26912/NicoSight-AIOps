"""Gợi ý loại lỗi thống kê cho một nghi phạm (G4-11) — xác định, không LLM, chỉ stdlib.

Đo cùng thước với thẻ sự cố Train (`src/evidence/deviation.py`): mỗi tín hiệu so trung bình sau mốc với nền trước
mốc, chỉ tính tín hiệu TĂNG đạt `raised()` (z và lệch tương đối, chặn nền ~0). Gom tín hiệu theo nhóm
(`SIGNAL_GROUP`); độ mạnh của nhóm = `log(tỉ lệ)` lớn nhất trong nhóm (z bị chặn ở `Z_CAP` nên bão hòa, không so
giữa nhóm được), tín hiệu nền ~0 đạt ngưỡng `ZERO_BASE_MIN` tính như ×3. Giảm không bao giờ tính.

Luật theo thứ tự (ngưỡng fit trên đề mù Train bằng `eval/bench/fit_fault_hint.py`):
1. disk ≥ `disk_min` và disk ≥ cpu → disk; 2. socket ≥ `socket_min` và socket ≥ cpu → socket (nhiễu nhỏ ở
   disk / socket không lấn lỗi CPU);
3. mem > 0 và mem ≥ `mem_over_cpu` × cpu → mem (memory leak kéo CPU lên: không để CPU lấn);
4. cpu > 0 → cpu; 5. net (latency / tỉ lệ lỗi) > 0 → delay (delay / loss cùng indicator latency); 6. không → None.
`argmax=True`: nhóm mạnh nhất thắng, không luật (phương án dự phòng).

Chỉ là gợi ý cho LLM: dòng ledger ghi rõ "chỉ là gợi ý, kiểm với bằng chứng khác".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from statistics import fmean

from src.datasources.base import MetricSeries
from src.evidence.deviation import deviations, raised
from src.evidence.ledger import EvidenceLedger

# Tên tín hiệu live (`cpu_cores`, …) và replay (`cpu`, `diskio`, …) → nhóm. `workload`, `request_rate`, `restarts`
# không thuộc nhóm nào (lưu lượng là hệ quả, không phải loại lỗi).
SIGNAL_GROUP = {
    "cpu": "cpu",
    "cpu_cores": "cpu",
    "cpu_throttle_ratio": "cpu",
    "memory_bytes": "mem",
    "memory_limit_ratio": "mem",
    "diskio": "disk",
    "socket": "socket",
    "latency_p99_seconds": "net",
    "error_ratio": "net",
}
ZERO_BASE_STRENGTH = math.log(3.0)  # tín hiệu nền ~0 (không có tỉ lệ) đạt ngưỡng tuyệt đối: coi như ×3
_GROUP_FAULT = {"net": "delay"}


@dataclass(frozen=True)
class HintParams:
    mem_over_cpu: float
    disk_min: float  # theo thang log(tỉ lệ): 0.4 ≈ ×1.5, 0.7 ≈ ×2, 1.1 ≈ ×3
    socket_min: float
    argmax: bool = False


# Fit trên đề mù Train (eval/bench/fit_fault_hint.py, chạy trên server ở 65ba953; chọn theo re2-ss, mức indicator):
# tốt nhất re1-ob 86/125 (0.688), re2-ss 52/90 (0.578); argmax re1-ob 78/125 (0.624), re2-ss 46/90 (0.511).
# re2-ss theo loại lỗi (tốt nhất / argmax, mỗi loại 15 case): cpu 15/14, delay 13/14, disk 3/3, loss 12/15,
# mem 9/0, socket 0/0. Mốc dừng không bắn (hơn argmax 6 case ≥ 5) → dùng luật. disk / socket vẫn yếu: gợi ý
# disk / socket hiếm khi đúng, LLM phải kiểm với bằng chứng khác.
DEFAULT = HintParams(mem_over_cpu=0.3, disk_min=1.1, socket_min=1.1)


def group_strengths(series: list[MetricSeries], cut: datetime) -> dict[str, dict[str, float]]:
    """{service: {nhóm: độ mạnh}} — chỉ nhóm có ít nhất một tín hiệu tăng đạt `raised()`. Dùng chung agent và fit."""
    out: dict[str, dict[str, float]] = {}
    for ms in series:
        group = SIGNAL_GROUP.get(ms.signal)
        if group is None:
            continue
        devs = deviations([ms], cut)
        if not devs or devs[0].z <= 0:
            continue
        d = devs[0]
        if not raised(d, fmean(s.value for s in ms.samples if s.ts >= cut)):
            continue
        if d.ratio is None:
            strength = ZERO_BASE_STRENGTH
        elif d.ratio > 0:
            strength = math.log(d.ratio)
        else:
            continue
        if strength <= 0:
            continue
        groups = out.setdefault(ms.service, {})
        groups[group] = max(groups.get(group, 0.0), strength)
    return out


def _reason(strengths: dict[str, float]) -> str:
    if not strengths:
        return "không nhóm tín hiệu nào tăng rõ"
    ordered = sorted(strengths.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{g} ×{math.exp(v):.3g}" for g, v in ordered)


def fault_hint(strengths: dict[str, float], params: HintParams = DEFAULT) -> tuple[str | None, str]:
    """(`cpu` | `mem` | `disk` | `socket` | `delay` | None, lý do liệt kê độ mạnh các nhóm dạng ×hệ số)."""
    reason = _reason(strengths)
    if params.argmax:
        if not strengths:
            return None, reason
        best = min(strengths, key=lambda g: (-strengths[g], g))
        return _GROUP_FAULT.get(best, best), reason
    cpu, mem = strengths.get("cpu", 0.0), strengths.get("mem", 0.0)
    disk, socket, net = strengths.get("disk", 0.0), strengths.get("socket", 0.0), strengths.get("net", 0.0)
    if disk >= params.disk_min and disk >= cpu:
        return "disk", reason
    if socket >= params.socket_min and socket >= cpu:
        return "socket", reason
    if mem > 0 and mem >= params.mem_over_cpu * cpu:
        return "mem", reason
    if cpu > 0:
        return "cpu", reason
    if net > 0:
        return "delay", reason
    return None, reason


def hint_evidence(series: list[MetricSeries], cuts: dict[str, datetime], ledger: EvidenceLedger,
                  params: HintParams = DEFAULT) -> None:
    """Một dòng ledger (nguồn `metrics`, `ref.tool = "fault_hint"`) mỗi service trong `cuts` có chuỗi.

    Mốc của service = `cuts[svc]` (replay: alert_time như thẻ Train; live: mốc chia của nghi phạm). Service không có
    chuỗi nào → không dòng; có chuỗi mà không nhóm nào tăng → "không rõ".
    """
    for svc in sorted(cuts):
        own = [ms for ms in series if ms.service == svc]
        if not own:
            continue
        strengths = group_strengths(own, cuts[svc]).get(svc, {})
        fault, reason = fault_hint(strengths, params)
        ledger.add(
            "metrics",
            f"Gợi ý thống kê loại lỗi cho {svc}: {fault or 'không rõ'} ({reason}) — chỉ là gợi ý, kiểm với bằng chứng khác",
            service=svc,
            ref={"tool": "fault_hint", "fault": fault,
                 "strengths": {g: round(v, 3) for g, v in sorted(strengths.items())}},
        )
