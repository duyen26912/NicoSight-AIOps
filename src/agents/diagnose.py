"""Điểm vào duy nhất của chẩn đoán (US02-S0, contract C4).

Live (`api/` → khi có incident mới / `POST /incidents/{id}/diagnose`) và Replay
(`eval/bench/run_bench.py`, mỗi case RCAEval) đều gọi `diagnose()` với một
`DataSource`; không bên nào gọi thẳng graph hay tầng evidence.

Luồng (PRD Hình 5, bước 2–6) chạy trên graph LangGraph ở `agents/graph.py`:

    topology → rank → investigate → verify → finalize
    (evidence/topology.py, evidence/ranking.py, investigator chỉ đọc, evidence/grounding.py, RCAResult)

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

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from src.datasources.base import DataSource, TimeWindow
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import ROOT_CLIENT, ServiceGraph
from src.models.incident import Alert
from src.models.proposal import allowed_namespace, protected_reason
from src.models.rca import DiagnoseMode, NoAction, RCAResult, Recommendation, RunResult, Suspect, utcnow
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


# Investigator (node `investigate` của graph) có chữ ký này. Inject được để test bằng mock.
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
    from src.agents.graph import run_diagnosis_graph  # import muộn: graph.py import module này

    return await run_diagnosis_graph({
        "ds": ds,
        "incident_id": incident_id,
        "mode": mode,
        "window": window or ds.window(),
        "alerts": alerts or [],
        "config": config,
        "investigator": investigator,
        "knowledge": knowledge,
        "started_at": utcnow(),
        "t0": time.monotonic(),
    })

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


UNDO_CHANGE_KINDS = frozenset({"image", "env", "resources"})


def undo_evidence(rec: Recommendation, run: RunResult, ledger: EvidenceLedger | None):
    """Thay đổi làm căn cứ cho `rollout_undo` (G5-27), hoặc None. Code quyết, không tin LLM:

    - target là root cause, và agent đã trích một thay đổi `c-…` trên chính target đó, loại image / env / resources
      (thay đổi pod template mà restart không bỏ được), không do HITL (hành động khắc phục không bao giờ là nguyên nhân);
    - thay đổi đó là thay đổi **mới nhất** trên target trong sổ (mọi nguồn, kể cả HITL). Đợt bd2 (G5-28, c02): incident
      mở trễ sau khi bản deploy lỗi đã được undo qua HITL; agent trích bản deploy lỗi (cũ hơn bản undo) và gợi ý undo
      lần nữa → "revision trước" lúc đó chính là bản lỗi, undo áp lại lỗi. Có thay đổi mới hơn thì bỏ gợi ý.

    Replay không có sổ thay đổi → luôn None."""
    if ledger is None or rec.target != run.root_cause:
        return None
    cited = set(run.evidence_ids)
    on_target = [e for e in ledger.all() if e.source == "changes" and e.service == rec.target]
    if not on_target:
        return None
    floor = datetime.min.replace(tzinfo=UTC)
    latest = max(on_target, key=lambda e: e.observed_at or floor)
    candidates = [e for e in on_target if e.id in cited and e.ref.get("source") != "hitl"
                  and e.ref.get("kind") in UNDO_CHANGE_KINDS]
    if not candidates:
        return None
    chosen = max(candidates, key=lambda e: e.observed_at or floor)
    if chosen.id != latest.id and (latest.observed_at or floor) > (chosen.observed_at or floor):
        return None
    return chosen


def undo_grounded(rec: Recommendation, run: RunResult, ledger: EvidenceLedger | None) -> bool:
    return undo_evidence(rec, run, ledger) is not None


def _expected_revision(evidence) -> int | None:
    """Revision Deployment của thay đổi được trích (sổ k8s ghi số revision); nguồn khác (CI/CD) không có → None."""
    rev = str((evidence.ref or {}).get("revision") or "")
    return int(rev) if rev.isdigit() else None


def _check_recommendation(
    rec: Recommendation | None, root_cause: str | None, graph: ServiceGraph, top5: list[Suspect],
    run: RunResult | None = None, ledger: EvidenceLedger | None = None,
) -> Recommendation | None:
    """Giữ gợi ý chỉ khi target là service thật đã biết và không bị app profile cấm với hành động đó (`protected_reason`).
    `rollout_undo` cần thêm bằng chứng thay đổi (`undo_grounded`). Allowlist hành động / replicas đã nằm ở schema;
    policy đầy đủ (namespace, SoD, dry-run) do `src/hitl/` kiểm lại khi tạo proposal."""
    if rec is None:
        return None
    # `expected_revision` chỉ do code điền (từ thay đổi được trích), giá trị LLM tự khai luôn bị bỏ.
    rec = rec.model_copy(update={"expected_revision": None, "change_evidence_id": None})
    if rec.action == "rollout_undo":
        evidence = undo_evidence(rec, run, ledger) if run is not None else None
        if evidence is None:
            logger.info("Bỏ recommendation rollout_undo %s: không có thay đổi image / env / resources mới nhất được "
                        "trích trên root cause", rec.target)
            return None
        rec = rec.model_copy(update={"expected_revision": _expected_revision(evidence),
                                     "change_evidence_id": evidence.id})
    known = (graph.nodes | {s.service for s in top5}) - {ROOT_CLIENT}
    if rec.target not in known:
        logger.info("Bỏ recommendation: target %s không có trong topology/top-5 (%s)", rec.target, allowed_namespace())
        return None
    reason = protected_reason(rec.action, rec.target)
    if reason:  # G4-16: policy cũng chặn, nhưng bỏ sớm để không sinh audit blocked vô ích
        logger.info("Bỏ recommendation %s %s: %s", rec.action, rec.target, reason)
        return None
    return rec


def _decide_action(
    run: RunResult, graph: ServiceGraph, top5: list[Suspect], ledger: EvidenceLedger | None = None
) -> tuple[Recommendation | None, NoAction | None]:
    """Kết luận chắc → đúng một trong (gợi ý hợp lệ, no_action) (G5-19). Gọi chỉ khi không uncertain.

    - Gợi ý qua `_check_recommendation` → giữ, bỏ `no_action` của LLM nếu có (gợi ý thắng).
    - Gợi ý bị lọc → no_action do code điền (`protected_target` / `no_safe_action`, source `system`): SRE thấy vì sao.
    - Không gợi ý: dùng `no_action` của LLM; LLM bỏ trống cả hai → `no_safe_action` (`system`).
    """
    rec = run.recommendation
    if rec is not None:
        kept = _check_recommendation(rec, run.root_cause, graph, top5, run, ledger)
        if kept is not None:
            return kept, None
        reason = protected_reason(rec.action, rec.target)
        if reason:
            return None, NoAction(
                reason="protected_target", source="system",
                explanation=f"Agent gợi ý {rec.action} {rec.target} nhưng bị cấm: {reason}"[:500],
                suggested_steps=["SRE đánh giá thao tác khác trong allowlist hoặc xử lý thủ công ngoài hệ thống"],
            )
        if rec.action == "rollout_undo" and rec.target in (graph.nodes | {s.service for s in top5}):
            return None, NoAction(
                reason="no_safe_action", source="system",
                explanation=f"Agent gợi ý rollout_undo {rec.target} nhưng không trích thay đổi image / env / resources "
                            "mới nhất nào trên root cause đó (không có, hoặc đã có thay đổi mới hơn, vd. bản undo HITL), "
                            "nên gợi ý bị bỏ."[:500],
                suggested_steps=["SRE xem tab Tổng quan (Vừa thay đổi gì) và tự tạo đề xuất nếu cần"],
            )
        return None, NoAction(
            reason="no_safe_action", source="system",
            explanation=f"Agent gợi ý {rec.action} {rec.target} nhưng target không có trong topology / top-5 "
                        f"(namespace {allowed_namespace()}), nên gợi ý bị bỏ."[:500],
        )
    if run.no_action is not None:
        return None, run.no_action.model_copy(update={"source": "agent"})
    return None, NoAction(
        reason="no_safe_action", source="system",
        explanation="Agent không đề xuất thao tác nào trong allowlist (rollout_restart, scale, delete_pod, rollout_undo) cho "
                    "nguyên nhân này. SRE xử lý tiếp.",
    )


async def _investigate_stub(ctx: InvestigationContext) -> RunResult:
    """Không LLM: lấy nguyên thứ tự top-5, không kết luận."""
    return RunResult(
        ranking=[s.service for s in ctx.top5],
        evidence_ids=[e.id for e in ctx.ledger.all()],
        summary="Stub S0: chưa có agent điều tra; ranking = top-5 của tầng thống kê.",
    )
