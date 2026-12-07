"""Graph chẩn đoán (LangGraph) — PRD Hình 5, bước 2–6. `diagnose()` (agents/diagnose.py) là điểm vào duy nhất.

    topology → rank → investigate → verify → finalize → END
        │        │         │
        └────────┴─────────┴──→ END   (đặt `result` sớm: datasource lỗi, không nghi phạm, timeout, agent lỗi)

- `topology`, `rank`, `verify`, `finalize`: code, không LLM (Evidence & Statistical Layer + Verifier).
- `investigate`: investigator chỉ đọc (stub / single / ReAct có giới hạn, chọn theo `DiagnoseConfig`), có timeout.
- Không node nào thay đổi hệ thống. Đề xuất khắc phục (live) chỉ là gợi ý; mọi thao tác đi qua HITL ở `src/hitl/`.

Mở rộng sau (giữ nguyên router "có `result` thì END"):
- ReAct trên LangGraph: thay node `investigate` bằng subgraph reason → act (tool chỉ đọc) → assess, vòng có giới hạn.
- Self-consistency F11: fan-out `investigate` ×3 bằng `Send`, gộp Borda trong `verify` (`decide_confidence` nhận list).

Tên span Langfuse (`topology`, `ranking`, `investigate`, `grounding`) giữ như bản trước khi tách node.
Agent chat của template (`/api/v1/chat`) là graph khác, ở `chat_graph.py`.
"""

from __future__ import annotations

import asyncio
import logging
import time

from langgraph.graph import END, StateGraph

from src.agents import diagnose as dg
from src.agents.state import DiagnosisState
from src.evidence.changes import classify_changes
from src.evidence.grounding import GroundingReport, check_grounding, decide_confidence, to_verification
from src.evidence.known_topology import with_known_edges
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import build_service_graph
from src.models.rca import RCAResult, RuledOut, RunResult, utcnow
from src.services import tracing

logger = logging.getLogger("itops.agents.graph")

__all__ = ["build_diagnosis_graph", "diagnosis_graph", "run_diagnosis_graph"]


def _result(state: DiagnosisState, **fields) -> RCAResult:
    """RCAResult với phần chung của mọi lối ra (id, mode, model, thời gian)."""
    return RCAResult(
        incident_id=state["incident_id"],
        mode=state["mode"],
        model=state["config"].model,
        started_at=state["started_at"],
        finished_at=utcnow(),
        elapsed_s=round(time.monotonic() - state["t0"], 3),
        **fields,
    )


def _base(state: DiagnosisState) -> dict:
    top5 = state["top5"]
    return {"top5": top5, "ranking": [s.service for s in top5]}


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

async def topology_node(state: DiagnosisState) -> dict:
    window = state["window"]
    try:
        with tracing.observe("topology", input={"window": [window.start.isoformat(), window.end.isoformat()]}) as sp:
            graph = build_service_graph(state["ds"].topology(window))
            if state["mode"] == "live":
                graph = with_known_edges(graph)
            sp.update(output={"nodes": len(graph.nodes), "edges": len(graph.edges),
                              "static_edges": sum(1 for e in graph.edges.values() if e.static)})
    except Exception as exc:  # datasource lỗi: không chặn pipeline, trả uncertain
        return {"result": _result(state, uncertain_reason="error", summary=f"Không đọc được dữ liệu: {exc}")}
    return {"graph": graph}


async def rank_node(state: DiagnosisState) -> dict:
    config, alerts = state["config"], state["alerts"]
    try:
        with tracing.observe("ranking", input={"k": config.top_k, "alerts": len(alerts)}) as sp:
            top5 = rank_suspects(state["ds"], state["window"], graph=state["graph"], alerts=alerts, k=config.top_k)
            sp.update(output=[{"rank": s.rank, "service": s.service, "score": round(s.score, 4),
                               "per_method": s.per_method} for s in top5])
    except Exception as exc:
        return {"result": _result(state, uncertain_reason="error", summary=f"Không đọc được dữ liệu: {exc}")}

    if not top5:
        return {"result": _result(state, uncertain_reason="no_suspects",
                                  summary="Tầng thống kê không thấy service bất thường.")}

    ledger = EvidenceLedger()
    for s in top5:
        ledger.add(
            "metrics",
            f"Tầng thống kê xếp hạng {s.rank}, điểm {s.score:.3f}",
            service=s.service,
            observed_at=s.first_anomaly_at,
            ref={"tool": "rank_suspects", "per_method": s.per_method},
        )
    return {"top5": top5, "ledger": ledger}


async def investigate_node(state: DiagnosisState) -> dict:
    config = state["config"]
    knowledge = state.get("knowledge")
    if knowledge is None and config.use_rag and config.model != "mock":
        knowledge = dg._default_knowledge()
    ctx = dg.InvestigationContext(
        ds=state["ds"], window=state["window"], graph=state["graph"], top5=state["top5"], ledger=state["ledger"],
        alerts=state["alerts"], config=config, incident_id=state["incident_id"], mode=state["mode"],
        knowledge=knowledge if config.use_rag else None,
    )
    investigator = state.get("investigator")
    if investigator is None:
        investigator = dg._investigate_stub if config.model == "mock" else dg.default_investigator(config)
    try:
        with tracing.observe("investigate", as_type="chain", metadata={"run_index": ctx.run_index,
                                                                      "timeout_s": config.timeout_s}) as sp:
            run = await asyncio.wait_for(investigator(ctx), timeout=config.timeout_s)
            sp.update(output={"root_cause": run.root_cause, "ranking": run.ranking, "cost_usd": run.cost_usd,
                              "tokens": run.tokens, "iterations": run.iterations,
                              "tool_calls": len(ctx.tool_trace)})
    except TimeoutError:
        return {"result": _result(state, **_base(state), uncertain_reason="timeout",
                                  summary=f"Chẩn đoán quá {config.timeout_s:.0f}s.")}
    except Exception as exc:  # LLM / mạng lỗi: giao SRE, vẫn tính chi phí đã tiêu
        logger.warning("investigator lỗi: %s", exc)
        return {"result": _result(state, **_base(state), uncertain_reason="error", summary=f"Agent lỗi: {exc}",
                                  cost_usd=round(getattr(exc, "cost_usd", 0.0) + ctx.retrievals.cost_usd, 6))}

    # Chi phí embedding của các lần tra RAG tính vào incident (hard cap gồm cả phần này).
    if ctx.retrievals.cost_usd:
        run = run.model_copy(update={"cost_usd": round(run.cost_usd + ctx.retrievals.cost_usd, 6)})
    return {"ctx": ctx, "investigator_used": investigator, "run": run}


async def verify_node(state: DiagnosisState) -> dict:
    """Verifier (code): bỏ evidence / citation không có thật, kiểm path theo topology, confidence theo luật, hard cap."""
    config, run, ctx, ledger = state["config"], state["run"], state["ctx"], state["ledger"]
    with tracing.observe("grounding", as_type="guardrail") as sp:
        report = check_grounding(run, ledger, state["graph"], state["window"], retrieved=ctx.retrievals.ids)
        citations = ctx.retrievals.citations(report.cited_refs)
        # G6-17: lưu cả evidence mà ruled_out trích (đã qua Verifier), để lý do loại trừ kiểm lại được trên UI.
        evidence, _ = ledger.resolve(list(dict.fromkeys(report.grounded_ids + report.ruled_out_grounded_ids)))
        if config.model == "mock" and state["investigator_used"] is dg._investigate_stub:
            confidence, reason = "uncertain", "not_implemented"
        else:
            confidence, reason = decide_confidence([run], [report])
        # Hard cap / incident tính ở đây, không phụ thuộc Langfuse.
        over_budget = run.cost_usd > config.budget_usd
        if over_budget:
            confidence, reason = "uncertain", "budget_exceeded"
        verification = to_verification(run, report)
        sp.update(
            output={
                "confidence": confidence,
                "uncertain_reason": reason,
                "grounded": len(report.grounded_ids),
                "grounded_ids": report.grounded_ids[:30],
                "dropped_ids": report.dropped_ids,
                "dropped_reasons": report.dropped_reasons,
                "ruled_out_grounded": len(report.ruled_out_grounded_ids),
                "ruled_out_dropped_ids": report.ruled_out_dropped_ids,
                "bad_edges": [f"{c}→{s}" for c, s in report.bad_edges],
                # G6-17 (chủ đề B): nguồn được tính + kết quả luật, để tab Quá trình chẩn đoán hiện như rca.verification
                "sources": verification.sources_counted,
                "path_checked": verification.path_checked,
                "path_valid": verification.path_valid,
                "rule_reason": verification.rule_reason,
                "citations": report.cited_refs,
                "dropped_refs": report.dropped_refs,
                "cost_usd": run.cost_usd,
                "budget_usd": config.budget_usd,
            },
            level="WARNING" if over_budget or report.dropped_ids or report.ruled_out_dropped_ids or report.dropped_refs
            else "DEFAULT",
        )
    return {"report": report, "citations": citations, "evidence": evidence,
            "confidence": confidence, "uncertain_reason": reason}


def _dropped_note(report: GroundingReport) -> str:
    """Ghi chú Verifier nối vào summary, tách lý do (G6-17): trước đây ID có thật nhưng ngoài cửa sổ cũng bị ghi là
    "không có thật"."""
    note = ""
    for reason, label in (("missing", "không có trong sổ"), ("out_of_window", "ngoài cửa sổ của incident")):
        ids = [i for i in report.dropped_ids if report.dropped_reasons.get(i) == reason]
        if ids:
            note += f" (Verifier bỏ {len(ids)} evidence {label}: {', '.join(ids[:5])})"
    if report.ruled_out_dropped_ids:
        ids = report.ruled_out_dropped_ids
        note += f" (Verifier bỏ {len(ids)} ID ở lý do loại trừ không kiểm được: {', '.join(ids[:5])})"
    return note


def _grounded_ruled_out(run: RunResult, report: GroundingReport) -> list[RuledOut]:
    """ruled_out chỉ giữ ID đã qua Verifier (G6-17); `runs[0]` vẫn giữ nguyên câu trả lời gốc của agent."""
    kept = set(report.ruled_out_grounded_ids)
    return [r.model_copy(update={"evidence_ids": [i for i in r.evidence_ids if i in kept]}) for r in run.ruled_out]


async def finalize_node(state: DiagnosisState) -> dict:
    run, report, confidence, reason = state["run"], state["report"], state["confidence"], state["uncertain_reason"]
    summary = run.summary
    summary += _dropped_note(report)
    if report.dropped_refs:
        summary += (f" (Verifier bỏ {len(report.dropped_refs)} trích dẫn không có trong kết quả tra cứu: "
                    f"{', '.join(report.dropped_refs[:5])})")
    if reason == "path_invalid" and report.bad_edges:
        summary += " (Cạnh không có trong topology: " + ", ".join(f"{c}→{s}" for c, s in report.bad_edges) + ")"

    recommendation = no_action = None
    # Replay (bench RCAEval) dừng sau kết luận (PRD Hình 5, bước 6): không gợi ý khắc phục, không HITL;
    # bỏ cả gợi ý thô trong `runs` để file kết quả bench không mang đề xuất nào.
    if state["mode"] == "replay":
        run = run.model_copy(update={"recommendation": None, "no_action": None})
    elif confidence != "uncertain":
        recommendation, no_action = dg._decide_action(run, state["graph"], state["top5"], state["ledger"])
    return {"result": _result(
        state,
        confidence=confidence,
        uncertain_reason=reason,
        top5=state["top5"],
        ranking=run.ranking or _base(state)["ranking"],
        evidence=state["evidence"],
        propagation_path=run.propagation_path,
        ruled_out=_grounded_ruled_out(run, report),
        root_cause=run.root_cause if confidence != "uncertain" else None,
        fault_type=run.fault_type if confidence != "uncertain" else None,
        summary=summary.strip(),
        references=report.cited_refs,
        citations=state["citations"],
        recommendation=recommendation,
        no_action=no_action,
        changes=classify_changes(state["ledger"], run, state["top5"], confidence != "uncertain"),
        runs=[run],
        verification=to_verification(run, report),  # G6-17: chỉ lưu thêm, không đổi quyết định
        cost_usd=run.cost_usd,
    )}


# ---------------------------------------------------------------------------
# Router + graph
# ---------------------------------------------------------------------------

def _next_or_end(next_node: str):
    def route(state: DiagnosisState) -> str:
        return END if "result" in state else next_node

    route.__name__ = f"route_to_{next_node}"
    return route


def build_diagnosis_graph():
    """Compile graph chẩn đoán. Không checkpointer: mỗi lần chạy một state mới, không resume."""
    g = StateGraph(DiagnosisState)
    g.add_node("topology", topology_node)
    g.add_node("rank", rank_node)
    g.add_node("investigate", investigate_node)
    g.add_node("verify", verify_node)
    g.add_node("finalize", finalize_node)

    g.set_entry_point("topology")
    g.add_conditional_edges("topology", _next_or_end("rank"), ["rank", END])
    g.add_conditional_edges("rank", _next_or_end("investigate"), ["investigate", END])
    g.add_conditional_edges("investigate", _next_or_end("verify"), ["verify", END])
    g.add_edge("verify", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


diagnosis_graph = build_diagnosis_graph()


async def run_diagnosis_graph(state: DiagnosisState) -> RCAResult:
    final = await diagnosis_graph.ainvoke(state)
    return final["result"]
