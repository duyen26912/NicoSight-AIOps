"""Investigator LLM bản MVP (MVP-03): thu thập bằng chứng bằng code → 1 lời gọi LLM → RunResult.

Thay `_investigate_stub` của `diagnose()`. Chưa phải ReAct đầy đủ (agent tự chọn tool,
self-consistency để sau MVP): code đọc sẵn mọi nguồn cho top-5 (`collect.py`), LLM chỉ suy luận
trên sổ evidence và trích ID. RAG (G4-08): code tự tra kho tri thức bằng dấu hiệu của top-5
(`tools/rag.retrieve_for_prompt`) và đưa kết quả vào prompt; LLM trích ID tài liệu vào `references`. JSON sai schema → gửi lại lỗi cho LLM sửa, tối đa `max_attempts` lần.

Không kiểm grounding / path / confidence ở đây: đó là việc của `diagnose()` + `evidence/grounding.py`,
để luật nằm ở một chỗ, áp dụng như nhau cho mọi investigator.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re

from pydantic import ValidationError

from src.agents.collect import CollectReport, collect_evidence
from src.agents.diagnose import InvestigationContext, Investigator
from src.agents.llm_client import ChatFn
from src.agents.prompts import has_changes, load_prompt, render_app_context, render_changes_rule, render_memory_rule
from src.agents.tools.rag import retrieve_for_prompt
from src.evidence.topology import ServiceGraph
from src.models.incident import SEVERITY_SEV
from src.models.rca import NoAction, Recommendation, RunResult
from src.services import tracing

logger = logging.getLogger("itops.agents.investigator")

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)
# Trường do code điền, LLM không được tự khai.
_CODE_OWNED = ("cost_usd", "tokens", "iterations", "confidence")
MAX_REFERENCES = 10


class InvestigationError(RuntimeError):
    """LLM không trả được kết quả dùng được. Mang theo chi phí đã tiêu để vẫn tính vào incident."""

    def __init__(self, message: str, *, cost_usd: float = 0.0, tokens: int = 0):
        super().__init__(message)
        self.cost_usd = cost_usd
        self.tokens = tokens


def make_llm_investigator(chat: ChatFn, *, max_attempts: int = 2) -> Investigator:
    async def investigate(ctx: InvestigationContext) -> RunResult:
        traced = tracing.traced_chat(chat)  # mỗi lần chạy một bộ đếm lời gọi riêng (G3-14)
        with tracing.observe("collect", as_type="tool", input={"suspects": [s.service for s in ctx.top5]}) as sp:
            report = await asyncio.to_thread(
                collect_evidence, ctx.ds, ctx.window, ctx.graph, ctx.top5, ctx.alerts, ctx.ledger
            )
            sp.update(output={"counts": report.counts, "notes": report.notes, "evidence": len(ctx.ledger)})
        with tracing.observe("rag", as_type="chain", metadata={"use_rag": ctx.config.use_rag}) as sp:
            knowledge = await retrieve_for_prompt(
                ctx, k_train=ctx.config.rag_k_train, k_runbook=ctx.config.rag_k_runbook, n_suspects=ctx.config.top_k)
            sp.update(output={"documents": sorted(ctx.retrievals.ids), "errors": ctx.retrievals.errors,
                              "cost_usd": ctx.retrievals.cost_usd})
        messages = [
            {"role": "system", "content": render_memory_rule(
                render_changes_rule(render_app_context(load_prompt("rca_mvp.md")), has_changes(ctx.ds)),
                bool(knowledge.postmortems))},
            {"role": "user", "content": render_context(ctx, report, knowledge.text)},
        ]
        cost, tokens, last_error = 0.0, 0, ""
        for attempt in range(1, max_attempts + 1):
            with tracing.observe(f"attempt-{attempt}", as_type="chain") as sp:
                reply = await traced(messages)
                cost += reply.cost_usd
                tokens += reply.input_tokens + reply.output_tokens
                try:
                    run = parse_run(reply.content)
                    sp.update(output={"valid": True, "cost_usd": round(cost, 6)})
                except (ValueError, ValidationError) as e:
                    run = None
                    last_error = _short_error(e)
                    sp.update(output={"valid": False, "error": last_error, "cost_usd": round(cost, 6)},
                              level="WARNING")
            if run is None:
                logger.warning("LLM trả JSON không hợp lệ (lần %d): %s", attempt, last_error)
                if cost >= ctx.config.budget_usd:
                    break
                messages += [
                    {"role": "assistant", "content": reply.content},
                    {"role": "user", "content": f"JSON không hợp lệ: {last_error}. Trả lại đúng một object JSON theo schema."},
                ]
                continue
            return run.model_copy(update={"cost_usd": round(cost, 6), "tokens": tokens, "iterations": attempt})
        raise InvestigationError(f"LLM không trả JSON hợp lệ sau {max_attempts} lần: {last_error}", cost_usd=cost, tokens=tokens)

    return investigate


def parse_run(content: str) -> RunResult:
    """JSON của LLM → RunResult. Sửa vài lỗi vô hại, còn lại để Pydantic báo lỗi."""
    data = json.loads(_FENCE.sub("", content.strip()))
    if not isinstance(data, dict):
        raise ValueError("cần một object JSON")
    for k in _CODE_OWNED:
        data.pop(k, None)
    root = data.get("root_cause") or None
    data["root_cause"] = root
    ranking = [s for s in data.get("ranking") or [] if isinstance(s, str)]
    if root:
        ranking = [root] + [s for s in ranking if s != root]
    data["ranking"] = list(dict.fromkeys(ranking))[:10]
    refs = data.get("references") or []
    # Chỉ giữ chuỗi; ID có thật hay không do Verifier (grounding.check_citations) quyết định, không phải ở đây.
    data["references"] = list(dict.fromkeys(r for r in refs if isinstance(r, str)))[:MAX_REFERENCES] \
        if isinstance(refs, list) else []
    if root is None:  # không kết luận: path / fault_type không có nghĩa
        data["propagation_path"] = []
        data["fault_type"] = None
        data["recommendation"] = None
        data["no_action"] = None
    rec = data.get("recommendation")
    if rec is not None:
        try:
            data["recommendation"] = Recommendation.model_validate(rec)
        except ValidationError as e:  # gợi ý sai không làm hỏng kết luận RCA
            logger.info("Bỏ recommendation không hợp lệ: %s", _short_error(e))
            data["recommendation"] = None
    no_action = data.get("no_action")
    if no_action is not None:
        if data.get("recommendation") is not None:  # LLM nêu cả hai: gợi ý thắng (G5-19)
            logger.info("Bỏ no_action vì đã có recommendation")
            data["no_action"] = None
        else:
            try:  # sai schema → bỏ trường; finalize tự điền no_safe_action
                data["no_action"] = NoAction.model_validate({**no_action, "source": "agent"}) \
                    if isinstance(no_action, dict) else NoAction.model_validate(no_action)
            except ValidationError as e:
                logger.info("Bỏ no_action không hợp lệ: %s", _short_error(e))
                data["no_action"] = None
    return RunResult.model_validate(data)


def _short_error(e: Exception) -> str:
    if isinstance(e, ValidationError):
        return "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()[:5])
    return str(e)[:300]


# ---------------- context cho prompt ----------------
def render_context(ctx: InvestigationContext, report: CollectReport, knowledge: str = "") -> str:
    alerts = "\n".join(
        f"- {a.starts_at:%H:%M:%S} {a.name} ({SEVERITY_SEV[a.severity]}, {a.status}) service={a.service or '?'}"
        + (f": {a.summary}" if a.summary else "")
        for a in ctx.alerts
    ) or "(không có alert: chẩn đoán theo yêu cầu hoặc replay)"
    suspects = "\n".join(
        f"{s.rank}. {s.service} — điểm {s.score:.3f}"
        + (f", bất thường từ {s.first_anomaly_at:%H:%M:%S}" if s.first_anomaly_at else "")
        for s in ctx.top5
    )
    values = {
        "incident_id": ctx.incident_id or "(chưa có id)",
        "window": f"{ctx.window.start:%Y-%m-%d %H:%M:%S} → {ctx.window.end:%H:%M:%S}",
        "alerts": alerts,
        "suspects": suspects,
        "topology": render_topology(ctx.graph, {s.service for s in ctx.top5} | {a.service for a in ctx.alerts if a.service}),
        "evidence": ctx.ledger.render() or "(trống)",
        "notes": "\n".join(f"- {n}" for n in report.notes) or "(không có)",
        "knowledge": knowledge or "(không có)",
    }
    out = load_prompt("rca_mvp_context.md")
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    return out


def render_topology(graph: ServiceGraph, focus: set[str]) -> str:
    """Cạnh có ít nhất một đầu là nghi phạm hoặc service có alert, cộng các cạnh nối chúng ra ngoài 1 bước."""
    lines = []
    for e in sorted(graph.edges.values(), key=lambda e: (e.client, e.server)):
        if not ({e.client, e.server} & focus):
            continue
        if e.static:
            lines.append(f"- {e.client} → {e.server} (theo kiến trúc, trace không đo được)")
        else:
            lines.append(f"- {e.client} → {e.server} ({e.requests:.0f} lời gọi, {e.failed:.0f} lỗi)")
    return "\n".join(lines) or "(không có dữ liệu topology)"
