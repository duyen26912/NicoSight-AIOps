"""Tầng thống kê → top-5 nghi phạm (US02-S0, contract C2; hiện thực thật ở US02-S2).

Đích (PRD §8.1): BARO, MM-BARO, NSigma, PDiagnose, personalized PageRank trên
topology, gộp bằng RRF → top-5. Xác định, không LLM; tham số fit trên Train.

Hiện tại `rank_suspects` dùng `_placeholder_scores` (so mức tín hiệu cuối cửa sổ với
đầu cửa sổ) để agent/bench chạy được đầu-cuối trong lúc S2 làm. S2 thay phần thân,
GIỮ chữ ký và kiểu trả về.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from statistics import fmean, pstdev

from src.datasources.base import DataSource, MetricSeries, TimeWindow
from src.evidence.topology import ServiceGraph
from src.models.incident import Alert
from src.models.rca import Suspect

TOP_K = 5


def rank_suspects(
    ds: DataSource,
    window: TimeWindow,
    *,
    graph: ServiceGraph | None = None,
    alerts: list[Alert] | None = None,
    k: int = TOP_K,
) -> list[Suspect]:
    """Xếp hạng service đáng nghi trong `window`, trả tối đa `k` nghi phạm.

    - `graph`: topology đã làm sạch (dùng cho PageRank); None thì bỏ qua phương pháp cần topology.
    - `alerts`: alert của incident (live); replay truyền None. Chỉ dùng làm tín hiệu
      phụ, không bắt buộc.
    - Trả `[]` khi không thấy bất thường nào → `diagnose()` trả uncertain/no_suspects.
    - Thứ tự: điểm giảm dần; `rank` bắt đầu từ 1.
    """
    series = ds.metrics(window)
    scores, first_at = _placeholder_scores(series)
    ranked = sorted((s for s in scores.items() if s[1] > 0), key=lambda kv: (-kv[1], kv[0]))[:k]
    return [
        Suspect(
            service=svc,
            score=round(score, 6),
            rank=i,
            first_anomaly_at=first_at.get(svc),
            per_method={"placeholder": round(score, 6)},
        )
        for i, (svc, score) in enumerate(ranked, start=1)
    ]


def _placeholder_scores(series: list[MetricSeries]) -> tuple[dict[str, float], dict[str, datetime]]:
    """Điểm tạm: độ tăng tương đối của phần ba cuối so với phần ba đầu (baseline).

    Không phải BARO; chỉ để có thứ tự hợp lý trên dữ liệu có một bước nhảy rõ.
    """
    scores: dict[str, float] = defaultdict(float)
    first_at: dict[str, datetime] = {}
    for ms in series:
        vals = [s.value for s in ms.samples]
        if len(vals) < 6:
            continue
        third = len(vals) // 3
        base, late = vals[:third], vals[-third:]
        mu, sd = fmean(base), pstdev(base)
        rel = (fmean(late) - mu) / (abs(mu) + 1e-9)
        if ms.signal == "request_rate":
            rel = abs(rel)  # traffic giảm cũng là dấu hiệu
        scores[ms.service] = max(scores[ms.service], max(rel, 0.0))
        threshold = mu + 3 * max(sd, abs(mu) * 0.05, 1e-9)
        for s in ms.samples[third:]:
            if s.value > threshold:
                prev = first_at.get(ms.service)
                if prev is None or s.ts < prev:
                    first_at[ms.service] = s.ts
                break
    return dict(scores), first_at
