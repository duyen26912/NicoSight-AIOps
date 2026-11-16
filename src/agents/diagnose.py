"""Điểm vào duy nhất của chẩn đoán (US02-S0, contract C4).

Live (`api/` → khi có incident mới / `POST /incidents/{id}/diagnose`) và Replay
(`eval/bench/run_bench.py`, mỗi case RCAEval) đều gọi `diagnose()` với một
`DataSource`; không bên nào gọi thẳng graph hay tầng evidence.

Luồng đích (PRD Hình 5, bước 2–6):

    topology = build_service_graph(ds.topology(window))           # evidence/topology.py
    top5     = rank_suspects(ds, window, graph=..., alerts=...)   # evidence/ranking.py   (S2)
    ledger   = EvidenceLedger()                                   # evidence/ledger.py
    runs     = [investigate(...) × n]                             # agents/ graph          (S3, S4)
    reports  = [check_grounding(run, ledger, topology)]           # evidence/grounding.py  (S5)
    conf     = decide_confidence(runs, reports)                   # S5 / S7 (×3)
    → RCAResult

Bản S0: chạy topology + top-5 thật (placeholder ranking), ghi evidence metrics cho
top-5, rồi trả `uncertain / not_implemented` với ranking = thứ tự top-5. Đủ để API,
dashboard và bench nối vào ngay; S3 thay `_investigate_stub` bằng graph thật.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from src.datasources.base import DataSource, TimeWindow
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import ServiceGraph, build_service_graph
from src.models.incident import Alert
from src.models.rca import DiagnoseMode, RCAResult, RunResult, Suspect, utcnow


@dataclass(frozen=True)
class DiagnoseConfig:
    """Cấu hình một lần chẩn đoán. Mọi giá trị chỉnh trên Dev, ghi vào file kết quả bench."""

    runs: int = 1  # 3 khi bật self-consistency (F11)
    budget_usd: float = 1.0  # hard cap / incident (PRD §6) — vượt → uncertain/budget_exceeded
    timeout_s: float = 150.0  # mục tiêu p90 < 3 phút cho cả pipeline
    max_iterations: int = 12  # số vòng reason→act tối đa mỗi lần chạy
    top_k: int = 5
    use_rag: bool = True  # tắt để ablation (F9)
    model: str = "mock"


@dataclass
class InvestigationContext:
    """Mọi thứ một lần điều tra (S3) được đọc. Chỉ đọc — không có handle nào ghi được."""

    ds: DataSource
    window: TimeWindow
    graph: ServiceGraph
    top5: list[Suspect]
    ledger: EvidenceLedger
    alerts: list[Alert]
    config: DiagnoseConfig
    run_index: int = 0


# S3 cung cấp hàm có chữ ký này (bọc LangGraph). Inject được để test bằng mock.
Investigator = Callable[[InvestigationContext], Awaitable[RunResult]]


async def diagnose(
    ds: DataSource,
    *,
    incident_id: str,
    mode: DiagnoseMode,
    window: TimeWindow | None = None,
    alerts: list[Alert] | None = None,
    config: DiagnoseConfig | None = None,
    investigator: Investigator | None = None,
) -> RCAResult:
    """Chẩn đoán một incident/case. Không bao giờ raise vì lỗi nghiệp vụ: lỗi → uncertain/error."""
    config = config or DiagnoseConfig()
    window = window or ds.window()
    alerts = alerts or []
    started_at = utcnow()
    t0 = time.monotonic()

    def _done(**fields) -> RCAResult:
        return RCAResult(
            incident_id=incident_id,
            mode=mode,
            model=config.model,
            started_at=started_at,
            finished_at=utcnow(),
            elapsed_s=round(time.monotonic() - t0, 3),
            **fields,
        )

    try:
        graph = build_service_graph(ds.topology(window))
        top5 = rank_suspects(ds, window, graph=graph, alerts=alerts, k=config.top_k)
    except Exception as exc:  # datasource lỗi: không chặn pipeline, trả uncertain
        return _done(uncertain_reason="error", summary=f"Không đọc được dữ liệu: {exc}")

    if not top5:
        return _done(uncertain_reason="no_suspects", summary="Tầng thống kê không thấy service bất thường.")

    ledger = EvidenceLedger()
    for s in top5:
        ledger.add(
            "metrics",
            f"Tầng thống kê xếp hạng {s.rank}, điểm {s.score:.3f}",
            service=s.service,
            observed_at=s.first_anomaly_at,
            ref={"tool": "rank_suspects", "per_method": s.per_method},
        )

    ctx = InvestigationContext(ds=ds, window=window, graph=graph, top5=top5, ledger=ledger, alerts=alerts, config=config)
    run = await (investigator or _investigate_stub)(ctx)

    # TODO(US02-S5): reports = [check_grounding(...)]; confidence = decide_confidence(...)
    # TODO(US02-S7): config.runs > 1 → chạy song song, gộp Borda.
    evidence, _ = ledger.resolve(run.evidence_ids)
    return _done(
        uncertain_reason="not_implemented",
        top5=top5,
        ranking=run.ranking or [s.service for s in top5],
        evidence=evidence,
        propagation_path=run.propagation_path,
        ruled_out=run.ruled_out,
        root_cause=run.root_cause,
        fault_type=run.fault_type,
        summary=run.summary,
        references=run.references,
        runs=[run],
        cost_usd=run.cost_usd,
    )


async def _investigate_stub(ctx: InvestigationContext) -> RunResult:
    """Không LLM: lấy nguyên thứ tự top-5, không kết luận."""
    return RunResult(
        ranking=[s.service for s in ctx.top5],
        evidence_ids=[e.id for e in ctx.ledger.all()],
        summary="Stub S0: chưa có agent điều tra; ranking = top-5 của tầng thống kê.",
    )
