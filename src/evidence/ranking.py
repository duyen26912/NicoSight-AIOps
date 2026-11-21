"""Tầng thống kê → top-5 nghi phạm (US02-S0, contract C2).

Đích (PRD §8.1): BARO, MM-BARO, NSigma, PDiagnose, personalized PageRank trên
topology, gộp bằng RRF → top-5. Xác định, không LLM; tham số fit trên Train.

Hiện tại (MVP-08): chỉ BARO (`src/evidence/baro.py`). Điểm service = điểm RobustScorer
của metric cao nhất; `per_method={"baro": score}`. Khi thêm phương pháp khác, gộp ở đây
và GIỮ chữ ký, kiểu trả về.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from src.datasources.base import DataSource, MetricSeries, TimeWindow
from src.evidence.baro import FIRST_AT_THRESHOLD, MetricScore, detect_change_point, robust_scores
from src.evidence.topology import ServiceGraph
from src.models.incident import Alert
from src.models.rca import Suspect

TOP_K = 5
ALERT_LEAD = timedelta(minutes=2)  # alert firing trễ hơn lúc lỗi ~1–3 phút (for: 1m + rate 2m)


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

    t̂_A: datasource có `alert_time` (replay RCAEval, quyết định 19/11 G3-12: = inject_time, cùng mốc với
    BARO / MM-BARO) thì dùng luôn; không thì change point BOCPD trên Latency + Errors; không thấy thì lấy
    `starts_at` sớm nhất của `alerts` (alert đã firing nghĩa là có bất thường); không có cả ba → `[]`.
    """
    series = _all_series(ds, window)
    t_a = getattr(ds, "alert_time", None) or detect_change_point(series) or _earliest_alert(alerts, window)
    if t_a is None:
        return []
    by_service: dict[str, list[MetricScore]] = {}
    for m in robust_scores(series, t_a):
        if m.score > 0:
            by_service.setdefault(m.service, []).append(m)
    best = {svc: max(ms, key=lambda m: m.score) for svc, ms in by_service.items()}
    ranked = sorted(best.values(), key=lambda m: (-m.score, m.service))[:k]
    return [
        Suspect(
            service=m.service,
            score=round(m.score, 6),
            rank=i,
            first_anomaly_at=_first_anomaly(by_service[m.service], m),
            per_method={"baro": round(m.score, 6)},
        )
        for i, m in enumerate(ranked, start=1)
    ]


def _first_anomaly(metrics: list[MetricScore], best: MetricScore) -> datetime | None:
    """Mốc sớm nhất mà một metric của service vượt ngưỡng; không metric nào vượt thì lấy của metric cao nhất."""
    crossed = [m.first_at for m in metrics if m.score >= FIRST_AT_THRESHOLD and m.first_at is not None]
    return min(crossed) if crossed else best.first_at


def _all_series(ds: DataSource, window: TimeWindow) -> list[MetricSeries]:
    """Golden signals + tín hiệu tài nguyên (CPU / mem pod) nếu datasource có `resources()`."""
    series = list(ds.metrics(window))
    resources = getattr(ds, "resources", None)
    if callable(resources):
        series += resources(window)
    return series


def _earliest_alert(alerts: list[Alert] | None, window: TimeWindow) -> datetime | None:
    """Alert sớm nhất, lùi `ALERT_LEAD` (alert firing trễ hơn lỗi do `for:` + cửa sổ rate), kẹp trong cửa sổ."""
    starts = [a.starts_at for a in alerts or () if a.starts_at <= window.end]
    if not starts:
        return None
    return max(min(starts) - ALERT_LEAD, window.start)
