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

Bản MVP-03: investigator LLM (`investigator.py`: code thu thập bằng chứng cho top-5 → 1 lời gọi
gpt-6-luna) khi `config.model != "mock"`; `"mock"` giữ stub không LLM (test, chạy không API key).
G4-02: `config.investigator = "react"` chọn investigator ReAct có giới hạn (`react_investigator.py`: lượt 0 như
bản 1 lần, rồi LLM tự gọi tool chỉ đọc + tra runbook). Mặc định `"single"` cho đến quyết định 03/12.
RAG (G4-08, F9): khi `config.use_rag`, investigator được đọc kho tri thức qua `ctx.knowledge` (tool
`agents/tools/rag.py`); mọi kết quả tra ghi vào `ctx.retrievals`. Verifier chỉ giữ citation có trong sổ đó.
Sau investigator, code (không LLM) quyết định: bỏ evidence bịa, bỏ citation không tra được, kiểm path theo topology (live: bù
call graph công khai của Online Boutique), confidence theo luật, chặn ngân sách / thời gian, và chỉ
giữ gợi ý khắc phục hợp lệ khi kết luận không uncertain.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from src.datasources.base import DataSource, TimeWindow
from src.evidence.grounding import check_grounding, decide_confidence
from src.evidence.known_topology import with_known_edges
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import ROOT_CLIENT, ServiceGraph, build_service_graph
from src.models.incident import Alert
from src.models.proposal import allowed_namespace, protected_reason
from src.models.rca import DiagnoseMode, RCAResult, Recommendation, RunResult, Suspect, utcnow
from src.services import tracing

if TYPE_CHECKING:
    from src.agents.tools.rag import RetrievalLog
    from src.services.vector_store import KnowledgeStore

logger = logging.getLogger("itops.agents.diagnose")


@dataclass(frozen=True)
class DiagnoseConfig:
    """Cấu hình một lần chẩn đoán. Mọi giá trị chỉnh trên Dev, ghi vào file kết quả bench."""

    runs: int = 1  # 3 khi bật self-consistency (F11)
    budget_usd: float = 1.0  # hard cap / incident (PRD §6) — vượt → uncertain/budget_exceeded
    timeout_s: float = 150.0  # mục tiêu p90 < 3 phút cho cả pipeline
    max_iterations: int = 12  # ReAct: số vòng gọi tool tối đa mỗi lần chạy; 0 ≡ bản 1 lần gọi
    top_k: int = 5
    use_rag: bool = True  # tắt để ablation (F9); settings RAG_ENABLED
    rag_k_train: int = 3  # số thẻ sự cố Train mỗi nghi phạm (investigator single)
    rag_k_runbook: int = 2  # số mục runbook (tra riêng, không trộn với thẻ Train)
    model: str = "mock"  # "mock" = stub không LLM; còn lại = model ID thật (gpt-6-luna)
    investigator: Literal["single", "react"] = "react"  # G4-02: react từ 27/11; "single" / max_iterations=0 = đường lùi
    tool_protocol: Literal["json", "native"] = "json"  # ReAct: giao thức JSON trên ChatFn hay native tool calling

    @classmethod
    def from_settings(cls, **overrides) -> DiagnoseConfig:
        """Cấu hình cho live / bench: model thật nếu có API key, không thì stub."""
        from src.agents.llm_client import llm_configured
        from src.config import get_settings

        s = get_settings()
        base = {"model": s.model_rca if llm_configured(s) else "mock", "use_rag": s.rag_enabled,
                "investigator": s.diagnose_investigator,
                "tool_protocol": s.diagnose_tool_protocol}
        return cls(**(base | overrides))


def _new_retrieval_log() -> RetrievalLog:
    """Import muộn: `import diagnose` không kéo package tools (LangChain) theo."""
    from src.agents.tools.rag import RetrievalLog

    return RetrievalLog()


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
    incident_id: str = ""
    mode: DiagnoseMode = "replay"  # live mới tra memory live (rejection, incident đã xử lý; G4-10)
    knowledge: KnowledgeStore | None = None  # kho RAG chỉ đọc; None = không có kho (RAG tắt / chưa cấu hình DB)
    retrievals: RetrievalLog = field(default_factory=_new_retrieval_log)
    # G4-02: investigator ReAct ghi mỗi tool call (tên, tham số, ok / lỗi, evidence ID) — đếm bằng code, không do LLM khai.
    tool_trace: list[dict] = field(default_factory=list)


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
    split: str | None = None,
    knowledge: KnowledgeStore | None = None,
) -> RCAResult:
    """Chẩn đoán một incident/case. Không bao giờ raise vì lỗi nghiệp vụ: lỗi → uncertain/error.

    `knowledge`: kho RAG; None thì tự lấy kho của backend (DATABASE_URL) khi `config.use_rag` và model thật.

    Langfuse (G3-14): một trace / lần chẩn đoán (session = `incident_id`, tag mode + `split`), hoặc span con
    khi caller đã mở trace (pipeline live). Id + URL trace lưu vào `RCAResult` để dashboard link sang.
    """
    config = config or DiagnoseConfig()
    with tracing.diagnosis_trace(
        incident_id, mode=mode, split=split, metadata={"model": config.model, "runs": config.runs},
        input={"incident_id": incident_id, "alerts": len(alerts or [])},
    ) as trace:
        rca = await _diagnose(
            ds, incident_id=incident_id, mode=mode, window=window, alerts=alerts, config=config,
            investigator=investigator, knowledge=knowledge,
        )
        trace.update(output=_trace_output(rca))
        return rca.model_copy(update=tracing.current_trace_ref())


def _trace_output(rca: RCAResult) -> dict:
    return {
        "root_cause": rca.root_cause,
        "fault_type": rca.fault_type,
        "confidence": rca.confidence,
        "uncertain_reason": rca.uncertain_reason,
        "ranking": rca.ranking,
        "propagation_path": rca.propagation_path,
        "citations": [c.ref for c in rca.citations],
        "cost_usd": rca.cost_usd,
        "elapsed_s": rca.elapsed_s,
    }


async def _diagnose(
    ds: DataSource,
    *,
    incident_id: str,
    mode: DiagnoseMode,
    window: TimeWindow | None,
    alerts: list[Alert] | None,
    config: DiagnoseConfig,
    investigator: Investigator | None,
    knowledge: KnowledgeStore | None = None,
) -> RCAResult:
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
        with tracing.observe("topology", input={"window": [window.start.isoformat(), window.end.isoformat()]}) as sp:
            graph = build_service_graph(ds.topology(window))
            if mode == "live":
                graph = with_known_edges(graph)
            sp.update(output={"nodes": len(graph.nodes), "edges": len(graph.edges),
                              "static_edges": sum(1 for e in graph.edges.values() if e.static)})
        with tracing.observe("ranking", input={"k": config.top_k, "alerts": len(alerts)}) as sp:
            top5 = rank_suspects(ds, window, graph=graph, alerts=alerts, k=config.top_k)
            sp.update(output=[{"rank": s.rank, "service": s.service, "score": round(s.score, 4),
                               "per_method": s.per_method} for s in top5])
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

    if knowledge is None and config.use_rag and config.model != "mock":
        knowledge = _default_knowledge()
    ctx = InvestigationContext(
        ds=ds, window=window, graph=graph, top5=top5, ledger=ledger, alerts=alerts, config=config,
        incident_id=incident_id, mode=mode, knowledge=knowledge if config.use_rag else None,
    )
    if investigator is None:
        investigator = _investigate_stub if config.model == "mock" else default_investigator(config)
    base = {"top5": top5, "ranking": [s.service for s in top5]}
    try:
        with tracing.observe("investigate", as_type="chain", metadata={"run_index": ctx.run_index,
                                                                      "timeout_s": config.timeout_s}) as sp:
            run = await asyncio.wait_for(investigator(ctx), timeout=config.timeout_s)
            sp.update(output={"root_cause": run.root_cause, "ranking": run.ranking, "cost_usd": run.cost_usd,
                              "tokens": run.tokens, "iterations": run.iterations,
                              "tool_calls": len(ctx.tool_trace)})
    except TimeoutError:
        return _done(**base, uncertain_reason="timeout", summary=f"Chẩn đoán quá {config.timeout_s:.0f}s.")
    except Exception as exc:  # LLM / mạng lỗi: giao SRE, vẫn tính chi phí đã tiêu
        logger.warning("investigator lỗi: %s", exc)
        return _done(**base, uncertain_reason="error", summary=f"Agent lỗi: {exc}",
                     cost_usd=round(getattr(exc, "cost_usd", 0.0) + ctx.retrievals.cost_usd, 6))

    # Chi phí embedding của các lần tra RAG tính vào incident (hard cap gồm cả phần này).
    if ctx.retrievals.cost_usd:
        run = run.model_copy(update={"cost_usd": round(run.cost_usd + ctx.retrievals.cost_usd, 6)})

    with tracing.observe("grounding", as_type="guardrail") as sp:
        report = check_grounding(run, ledger, graph, window, retrieved=ctx.retrievals.ids)
        citations = ctx.retrievals.citations(report.cited_refs)
        evidence, _ = ledger.resolve(report.grounded_ids)
        if config.model == "mock" and investigator is _investigate_stub:
            confidence, reason = "uncertain", "not_implemented"
        else:
            confidence, reason = decide_confidence([run], [report])
        # Hard cap / incident tính ở đây, không phụ thuộc Langfuse.
        over_budget = run.cost_usd > config.budget_usd
        if over_budget:
            confidence, reason = "uncertain", "budget_exceeded"
        sp.update(
            output={
                "confidence": confidence,
                "uncertain_reason": reason,
                "grounded": len(report.grounded_ids),
                "dropped_ids": report.dropped_ids,
                "bad_edges": [f"{c}→{s}" for c, s in report.bad_edges],
                "citations": report.cited_refs,
                "dropped_refs": report.dropped_refs,
                "cost_usd": run.cost_usd,
                "budget_usd": config.budget_usd,
            },
            level="WARNING" if over_budget or report.dropped_ids or report.dropped_refs else "DEFAULT",
        )

    summary = run.summary
    if report.dropped_ids:
        summary += f" (Verifier bỏ {len(report.dropped_ids)} evidence không có thật: {', '.join(report.dropped_ids[:5])})"
    if report.dropped_refs:
        summary += (f" (Verifier bỏ {len(report.dropped_refs)} trích dẫn không có trong kết quả tra cứu: "
                    f"{', '.join(report.dropped_refs[:5])})")
    if reason == "path_invalid" and report.bad_edges:
        summary += " (Cạnh không có trong topology: " + ", ".join(f"{c}→{s}" for c, s in report.bad_edges) + ")"

    recommendation = None
    # Replay (bench RCAEval) dừng sau kết luận (PRD Hình 5, bước 6): không gợi ý khắc phục, không HITL;
    # bỏ cả gợi ý thô trong `runs` để file kết quả bench không mang đề xuất nào.
    if mode == "replay":
        run = run.model_copy(update={"recommendation": None})
    elif confidence != "uncertain":
        recommendation = _check_recommendation(run.recommendation, run.root_cause, graph, top5)
    return _done(
        confidence=confidence,
        uncertain_reason=reason,
        top5=top5,
        ranking=run.ranking or base["ranking"],
        evidence=evidence,
        propagation_path=run.propagation_path,
        ruled_out=run.ruled_out,
        root_cause=run.root_cause if confidence != "uncertain" else None,
        fault_type=run.fault_type if confidence != "uncertain" else None,
        summary=summary.strip(),
        references=report.cited_refs,
        citations=citations,
        recommendation=recommendation,
        runs=[run],
        cost_usd=run.cost_usd,
    )


def _default_knowledge() -> KnowledgeStore | None:
    """Kho RAG của backend (DATABASE_URL, role chỉ đọc). Không cấu hình / lỗi dựng → None (chẩn đoán vẫn chạy)."""
    try:
        from src.services.vector_store import get_knowledge_store

        return get_knowledge_store()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Không dựng được kho tri thức RAG: %s", exc)
        return None


def default_investigator(config: DiagnoseConfig | None = None) -> Investigator:
    """Investigator LLM thật (gpt-6-luna gọi thẳng OpenAI API), chọn theo `config.investigator`."""
    from src.agents.investigator import make_llm_investigator
    from src.agents.llm_client import openai_chat

    if config is None or config.investigator == "single":
        return make_llm_investigator(openai_chat())
    from src.agents.react_investigator import make_react_investigator
    from src.agents.tools.observability import openai_tools

    if config.tool_protocol == "native":  # vòng ép kết luận: vẫn khai tools (lịch sử có tool call) nhưng cấm gọi
        tools = openai_tools()
        return make_react_investigator(openai_chat(tools=tools, json_mode=False), protocol="native",
                                       final_chat=openai_chat(tools=tools, tool_choice="none", json_mode=False))
    return make_react_investigator(openai_chat(), protocol="json")


def _check_recommendation(
    rec: Recommendation | None, root_cause: str | None, graph: ServiceGraph, top5: list[Suspect]
) -> Recommendation | None:
    """Giữ gợi ý chỉ khi target là service thật đã biết và không bị app profile cấm với hành động đó (`protected_reason`).
    Allowlist hành động / replicas đã nằm ở schema;
    policy đầy đủ (namespace, SoD, dry-run) do `src/hitl/` kiểm lại khi tạo proposal."""
    if rec is None:
        return None
    known = (graph.nodes | {s.service for s in top5}) - {ROOT_CLIENT}
    if rec.target not in known:
        logger.info("Bỏ recommendation: target %s không có trong topology/top-5 (%s)", rec.target, allowed_namespace())
        return None
    reason = protected_reason(rec.action, rec.target)
    if reason:  # G4-16: policy cũng chặn, nhưng bỏ sớm để không sinh audit blocked vô ích
        logger.info("Bỏ recommendation %s %s: %s", rec.action, rec.target, reason)
        return None
    return rec


async def _investigate_stub(ctx: InvestigationContext) -> RunResult:
    """Không LLM: lấy nguyên thứ tự top-5, không kết luận."""
    return RunResult(
        ranking=[s.service for s in ctx.top5],
        evidence_ids=[e.id for e in ctx.ledger.all()],
        summary="Stub S0: chưa có agent điều tra; ranking = top-5 của tầng thống kê.",
    )
