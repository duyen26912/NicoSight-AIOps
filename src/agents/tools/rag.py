"""Tool RAG chỉ đọc `search_knowledge` + phần tra cứu tự động của investigator `single` (G4-08, F9).

`search_knowledge(ctx, query, k, sources)` đọc kho tri thức (`KnowledgeStore`, Postgres + pgvector, G4-06): runbook,
thẻ sự cố tập Train (G4-07), lý do reject (G4-10). Không bao giờ có case Dev / Test (luật eval; chặn trong DB và ở
ingest). Mọi kết quả tra được ghi vào `ctx.retrievals` (`RetrievalLog`) của lượt chẩn đoán: Verifier
(`evidence/grounding.py`) chỉ giữ citation có trong sổ này, và `diagnose()` cộng chi phí embedding vào incident.
Mỗi lần tra là một span Langfuse (`search_knowledge`, loại retriever).

Investigator ReAct (G4-12) gọi lại đúng phần lõi này làm tool `search_knowledge` (`search_knowledge_sync`: cùng
kiểm tra, cùng sổ tra cứu, cùng span, chỉ khác là đồng bộ vì tool chạy trong thread); investigator `single` (1 lời gọi
LLM) gọi `retrieve_for_prompt()`: code tự dựng truy vấn từ dấu hiệu của top-5 và đưa kết quả vào prompt.

Cách dựng truy vấn theo bài học G4-07 (đo LOO trên Train bằng text-embedding-3-small):
- Truy vấn thẻ Train sinh bằng CÙNG hàm mô tả với thẻ (`src/evidence/signature.py`), chỉ có dấu hiệu, không câu hỏi.
  Mỗi nghi phạm một truy vấn: "nếu nghi phạm này là service gốc thì dấu hiệu trông như thế nào".
- Tìm RIÊNG từng nguồn (thẻ Train k=3 / nghi phạm, runbook k=2): truy vấn dạng dấu hiệu không bao giờ kéo runbook
  lên top khi trộn chung.

Memory live (G4-10, G5-29.1, chỉ `ctx.mode == "live"`): lý do Team Lead từng từ chối đề xuất cho cùng service
(`rejection_reasons`) và post-mortem SRE đã lưu, đánh dấu dùng làm kinh nghiệm, có service đã xác nhận thuộc top-5
(`postmortems`), khớp có cấu trúc (không cần embedding). Cả hai ghi vào sổ tra cứu nên trích được (`rej-…`, `pm-…`).
Từ G5-29.1 không còn đưa kết luận AI của incident resolved (chưa được người xác nhận) vào prompt. Replay (RCAEval)
KHÔNG tra memory live: giữ Dev / Test sạch và tất định.

Lỗi kho (DB không với tới, embedding lỗi) không chặn chẩn đoán: ghi vào `RetrievalLog.errors`, agent chạy tiếp
không có tri thức tham khảo.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from src.evidence.signature import Deviation, describe, deviations, level, signature_query, split_root
from src.models.postmortem import REMEDIATION_VI
from src.models.rca import Citation
from src.services import tracing
from src.services.vector_store import SOURCE_TABLES, KnowledgeHit, SearchResult

if TYPE_CHECKING:
    from src.agents.diagnose import InvestigationContext

logger = logging.getLogger("itops.agents.tools.rag")

MAX_K = 5  # tối đa mỗi lần tra (prompt không phình)
EXCERPT_CHARS = 600  # khớp Citation.excerpt
KNOWLEDGE_SOURCES: tuple[str, ...] = tuple(SOURCE_TABLES)  # runbook | train_incident | rejection


class RagDisabledError(RuntimeError):
    """`config.use_rag = False` (ablation): tool không được gọi kho."""


@dataclass
class RetrievalLog:
    """Sổ tra cứu của MỘT lượt chẩn đoán: mọi tài liệu đã tra được + chi phí. Verifier đối chiếu citation với sổ này."""

    hits: dict[str, KnowledgeHit] = field(default_factory=dict)
    searches: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cost_usd: float = 0.0
    input_tokens: int = 0

    @property
    def ids(self) -> set[str]:
        return set(self.hits)

    def record(self, query: str, k: int, sources: Sequence[str] | None, result: SearchResult) -> None:
        for h in result.hits:
            old = self.hits.get(h.id)
            if old is None or h.score > old.score:
                self.hits[h.id] = h
        self.cost_usd += result.cost_usd
        self.input_tokens += result.input_tokens
        self.searches.append({"query": query[:200], "k": k, "sources": list(sources or KNOWLEDGE_SOURCES),
                              "mode": result.mode, "hits": [h.id for h in result.hits]})

    def citations(self, refs: Sequence[str]) -> list[Citation]:
        """Citation cho các ID đã qua Verifier (ID không có trong sổ bị bỏ qua)."""
        out = []
        for ref in refs:
            h = self.hits.get(ref)
            if h is None:
                continue
            out.append(Citation(source=h.kind, ref=h.id, title=h.title[:300], excerpt=_excerpt(h.content),
                                location=h.source, score=round(h.score, 4)))
        return out


def _excerpt(text: str, limit: int = EXCERPT_CHARS) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _check_search(ctx: InvestigationContext, k: int, sources: Sequence[str] | None) -> int:
    """Kiểm chung cho hai bản `search_knowledge`: RAG bật, nguồn hợp lệ. Trả `k` đã kẹp vào [1, MAX_K]."""
    if not ctx.config.use_rag:
        raise RagDisabledError("RAG đang tắt (config.use_rag = False)")
    if sources is not None:
        unknown = set(sources) - set(KNOWLEDGE_SOURCES)
        if unknown:
            raise ValueError(f"nguồn tri thức không hợp lệ: {sorted(unknown)}; chọn trong {list(KNOWLEDGE_SOURCES)}")
    return max(1, min(int(k), MAX_K))


def _search_failed(ctx: InvestigationContext, sp, exc: Exception) -> SearchResult:
    """DB / mạng lỗi: chẩn đoán vẫn chạy, không có tri thức tham khảo; lỗi ghi vào sổ tra cứu."""
    msg = f"{type(exc).__name__}: {str(exc)[:150]}"
    logger.warning("search_knowledge lỗi: %s", msg)
    ctx.retrievals.errors.append(msg)
    sp.update(output={"error": msg}, level="WARNING")
    return SearchResult([], "none")


def _search_done(ctx: InvestigationContext, sp, query: str, k: int, sources: Sequence[str] | None,
                 result: SearchResult) -> SearchResult:
    ctx.retrievals.record(query, k, sources, result)
    sp.update(output={"mode": result.mode, "hits": [{"id": h.id, "score": round(h.score, 4)} for h in result.hits],
                      "cost_usd": result.cost_usd, "input_tokens": result.input_tokens})
    return result


def _span(query: str, k: int, sources: Sequence[str] | None):
    return tracing.observe("search_knowledge", as_type="retriever",
                           input={"query": query[:500], "k": k, "sources": list(sources or KNOWLEDGE_SOURCES)})


async def search_knowledge(
    ctx: InvestigationContext, query: str, k: int = 3, sources: Sequence[str] | None = None
) -> SearchResult:
    """Tra kho tri thức (chỉ đọc). `sources` ⊆ {runbook, train_incident, rejection}; None = cả ba.

    Kết quả ghi vào `ctx.retrievals`. Không có kho / kho lỗi → `SearchResult([], "none")`, không raise.
    Raise `RagDisabledError` khi RAG bị tắt bằng config và `ValueError` khi `sources` lạ (lỗi của người gọi tool).
    """
    k = _check_search(ctx, k, sources)
    store = ctx.knowledge
    if store is None:
        return SearchResult([], "none")
    with _span(query, k, sources) as sp:
        try:
            result = await store.asearch(query, k, sources)
        except Exception as exc:  # noqa: BLE001
            return _search_failed(ctx, sp, exc)
        return _search_done(ctx, sp, query, k, sources, result)


def search_knowledge_sync(
    ctx: InvestigationContext, query: str, k: int = 3, sources: Sequence[str] | None = None
) -> SearchResult:
    """Bản đồng bộ của `search_knowledge` (cùng kiểm tra, cùng sổ tra cứu, cùng span) cho tool `search_knowledge` của
    investigator ReAct (G4-12): tool chạy trong thread của `run_tool`, nên gọi `store.search` thay vì `asearch`."""
    k = _check_search(ctx, k, sources)
    store = ctx.knowledge
    if store is None:
        return SearchResult([], "none")
    with _span(query, k, sources) as sp:
        try:
            result = store.search(query, k, sources)
        except Exception as exc:  # noqa: BLE001
            return _search_failed(ctx, sp, exc)
        return _search_done(ctx, sp, query, k, sources, result)


# ---------------- investigator single: tra tự động, đưa vào prompt ----------------
def incident_time(ctx: InvestigationContext) -> datetime:
    """Mốc chia nền / sau sự cố cho truy vấn, cùng thứ tự ưu tiên như ranking: `alert_time` của replay (thẻ Train
    cũng tính theo mốc này), không thì bất thường sớm nhất của top-5, alert sớm nhất, cuối cùng 2/3 cửa sổ."""
    w = ctx.window
    candidates = [getattr(ctx.ds, "alert_time", None)]
    candidates.append(min((s.first_anomaly_at for s in ctx.top5 if s.first_anomaly_at), default=None))
    candidates.append(min((a.starts_at for a in ctx.alerts), default=None))
    for t in candidates:
        if t is not None and w.start < t < w.end:
            return t
    return w.start + w.duration * 2 / 3


def incident_deviations(ctx: InvestigationContext) -> list[Deviation]:
    """Độ lệch mọi tín hiệu của mọi service (cần cả service không nằm trong top-5 cho mục "service khác")."""
    series = list(ctx.ds.metrics(ctx.window))
    resources = getattr(ctx.ds, "resources", None)
    if callable(resources):
        series += resources(ctx.window)
    return deviations(series, incident_time(ctx))


def runbook_query(devs: list[Deviation], suspects: Sequence[str], alerts: Sequence[str]) -> str:
    """Truy vấn runbook: tên alert + dấu hiệu lệch (không tên service) của các nghi phạm đầu, bỏ trùng.

    Runbook viết theo triệu chứng chung (không theo service), nên truy vấn cũng không cần tên service."""
    lines: list[str] = [f"Alert {a}" for a in dict.fromkeys(alerts)]
    for svc in suspects:
        root_devs, _ = split_root(devs, svc)
        lines += [describe(d) for d in root_devs if level(d) > 0]
    lines = list(dict.fromkeys(lines))
    return ("Triệu chứng:\n" + "\n".join(f"- {ln}" for ln in lines)) if lines else ""


@dataclass
class PromptKnowledge:
    text: str  # khối đưa vào placeholder {{knowledge}}
    train: dict[str, list[KnowledgeHit]] = field(default_factory=dict)  # theo nghi phạm
    runbooks: list[KnowledgeHit] = field(default_factory=list)
    rejections: list[KnowledgeHit] = field(default_factory=list)  # memory live (G4-10)
    postmortems: list[KnowledgeHit] = field(default_factory=list)  # memory live (G5-29.1)


async def recall_live_memory(ctx: InvestigationContext, services: Sequence[str], *, limit: int = 5
                             ) -> tuple[list[KnowledgeHit], list[KnowledgeHit]]:
    """Memory live cho `services`: (lý do reject, post-mortem đã xác nhận). Replay / RAG tắt / không kho → rỗng."""
    if ctx.mode != "live" or not ctx.config.use_rag or ctx.knowledge is None:
        return [], []
    store = ctx.knowledge
    with tracing.observe("recall_live_memory", as_type="retriever", input={"services": list(services)}) as sp:
        try:
            rejections = await asyncio.to_thread(store.rejections, services, limit)
            postmortems = await asyncio.to_thread(store.postmortems, services, exclude=ctx.incident_id, limit=3)
        except Exception as exc:  # memory lỗi: chẩn đoán vẫn chạy
            msg = f"memory live: {type(exc).__name__}: {str(exc)[:150]}"
            logger.warning(msg)
            ctx.retrievals.errors.append(msg)
            sp.update(output={"error": msg}, level="WARNING")
            return [], []
        ctx.retrievals.record("memory:" + ",".join(services), limit, ["rejection", "postmortem"],
                              SearchResult([*rejections, *postmortems], "structured"))
        sp.update(output={"rejections": [h.id for h in rejections], "postmortems": [h.id for h in postmortems]})
    return rejections, postmortems


DISABLED_TEXT = "(RAG tắt trong lần chạy này: không có tri thức tham khảo.)"
UNAVAILABLE_TEXT = "(Không tra được kho tri thức: chẩn đoán chỉ dựa trên bằng chứng.)"


async def retrieve_for_prompt(
    ctx: InvestigationContext, *, k_train: int = 3, k_runbook: int = 2, n_suspects: int = 5
) -> PromptKnowledge:
    """Bản `single`: tra thẻ Train cho từng nghi phạm (k_train) + runbook (k_runbook), render cho prompt."""
    if not ctx.config.use_rag:
        return PromptKnowledge(DISABLED_TEXT)
    if ctx.knowledge is None:
        return PromptKnowledge(UNAVAILABLE_TEXT)
    try:
        devs = await asyncio.to_thread(incident_deviations, ctx)
    except Exception as exc:  # đọc metrics lỗi: không có truy vấn dấu hiệu, vẫn tra runbook theo alert
        logger.warning("RAG: không tính được dấu hiệu: %s", exc)
        ctx.retrievals.errors.append(f"dấu hiệu: {type(exc).__name__}")
        devs = []
    suspects = [s.service for s in ctx.top5][:n_suspects]
    rejections, postmortems = await recall_live_memory(ctx, suspects)
    queries = {svc: signature_query(devs, svc) for svc in suspects if any(d.service == svc for d in devs)}
    rb_query = runbook_query(devs, suspects[:3], [a.name for a in ctx.alerts])
    jobs = [search_knowledge(ctx, q, k_train, ["train_incident"]) for q in queries.values()]
    if rb_query and k_runbook > 0:
        jobs.append(search_knowledge(ctx, rb_query, k_runbook, ["runbook"]))
    results = await asyncio.gather(*jobs)
    train = {svc: r.hits for svc, r in zip(queries, results, strict=False)}
    runbooks = results[len(queries)].hits if len(results) > len(queries) else []
    if not any(train.values()) and not runbooks and not rejections and not postmortems:
        return PromptKnowledge(UNAVAILABLE_TEXT if ctx.retrievals.errors else "(Kho tri thức không có tài liệu khớp.)")
    text = "\n\n".join(t for t in (render_memory(rejections, postmortems), render_knowledge(train, runbooks)) if t)
    return PromptKnowledge(text, train, runbooks, rejections, postmortems)


def _signature_lines(content: str) -> list[str]:
    """Các dòng của mục '## Dấu hiệu ở service gốc' trong thẻ Train."""
    out, inside = [], False
    for line in content.splitlines():
        if line.startswith("## "):
            inside = line.startswith("## Dấu hiệu ở service gốc")
            continue
        if inside and line.startswith("- "):
            out.append(line[2:])
    return out


def render_memory(rejections: list[KnowledgeHit], postmortems: list[KnowledgeHit]) -> str:
    """Memory live: đặt TRƯỚC tri thức chung vì nói về chính hệ thống này, chính các service này."""
    parts: list[str] = []
    if rejections:
        parts += ["### Đề xuất khắc phục từng bị Team Lead từ chối (cùng service, hệ thống này)", ""]
        for h in rejections:
            m = h.metadata
            what = m.get("action", "?") + (f" {m.get('replicas')} replica" if m.get("replicas") else "")
            verdict = (f"kết luận lúc đó {m.get('root_cause')} / {m.get('fault_type') or '?'}" if m.get("root_cause")
                       else "chưa có kết luận")
            parts.append(f"- [{h.id}] {what} {m.get('target', '?')} (incident {m.get('incident_id', '?')}, {verdict}), "
                         f"{m.get('rejected_by', '?')} từ chối lúc {str(m.get('rejected_at', '?'))[:16]}: "
                         f"\"{_excerpt(str(m.get('reason', '')), 400)}\"")
        parts.append("")
    if postmortems:
        # Tiêu đề giữ cụm "Incident live đã xử lý xong" mà luật tĩnh của prompt (rca_*.md) nhắc tới.
        parts += ["### Incident live đã xử lý xong: post-mortem SRE đã xác nhận (cùng service, hệ thống này)", ""]
        for h in postmortems:
            m = h.metadata
            parts.append(f"- [{h.id}] incident {m.get('incident_id', '?')}, SRE xác nhận {m.get('service', '?')} / "
                         f"{m.get('fault_type') or '?'}, cách xử lý {REMEDIATION_VI.get(m.get('remediation'), '?')} "
                         f"({m.get('saved_by', '?')} lưu lúc {str(m.get('saved_at') or '?')[:16]}):")
            parts += [f"  {ln}" for ln in h.content.splitlines() if ln.strip()]
        parts.append("")
    return "\n".join(parts).strip()


def render_knowledge(train: dict[str, list[KnowledgeHit]], runbooks: list[KnowledgeHit]) -> str:
    parts: list[str] = []
    if any(train.values()):
        parts += ["### Sự cố tương tự trong tập Train, theo từng nghi phạm",
                  "Mỗi nghi phạm: các sự cố Train có dấu hiệu ở service gốc giống nhất với dấu hiệu của nghi phạm đó "
                  "(độ tương đồng cosine, càng gần 1 càng giống). Sự cố Train là hệ thống / lần chạy khác.", ""]
        for svc, hits in train.items():
            if not hits:
                continue
            faults = Counter(str(h.metadata.get("fault", "?")) for h in hits)
            parts.append(f"Nếu {svc} là service gốc — loại lỗi của {len(hits)} sự cố gần nhất: "
                         + ", ".join(f"{f} ×{n}" for f, n in faults.most_common()))
            for h in hits:
                sig = "; ".join(_signature_lines(h.content)) or "(không có dấu hiệu)"
                parts.append(f"- [{h.id}] tương đồng {h.score:.2f}, loại lỗi {h.metadata.get('fault', '?')} "
                             f"({h.metadata.get('system', '?')}): {sig}")
            parts.append("")
    if runbooks:
        parts += ["### Runbook", ""]
        for h in runbooks:
            body = h.content.split("\n## ", 1)[-1] if "\n## " in h.content else h.content
            parts.append(f"- [{h.id}] {h.title} (tương đồng {h.score:.2f})")
            parts += [f"  {ln}" for ln in _excerpt(body, 700).splitlines() if ln.strip()]
        parts.append("")
    return "\n".join(parts).strip()
