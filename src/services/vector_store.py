"""Kho tri thức RAG trên Postgres + pgvector (G4-06, F9).

Ba nguồn, mỗi nguồn một bảng (db/migrations/001 + 002), ràng buộc split nằm trong DB:
    runbook         runbooks           knowledge/runbooks/*.md (scripts/ingest_knowledge.py)
    train_incident  train_incidents    sự cố tập Train RCAEval (G4-07)
    rejection       rejection_reasons  lý do Team Lead từ chối đề xuất (G4-10)
Không bao giờ có case Dev / Test (luật eval; test chống rò rỉ G4-09).
Memory live (chỉ chẩn đoán live, khớp có cấu trúc theo service, không qua `search`): lý do reject (`rejections`) và
post-mortem SRE đã lưu, đánh dấu dùng làm kinh nghiệm (`postmortems`, bảng `postmortems`, G5-29.1).

Embedding: OpenAI `text-embedding-3-small` (1536 chiều, quyết định 26/11), gọi thẳng OpenAI API bằng
OPENAI_API_KEY. Không có key, hoặc chưa có vector của đúng model → tìm theo từ khoá (tsvector), không gọi mạng.
Backend (aiops_runtime) chỉ đọc runbook / Train; ghi hai bảng đó chỉ bằng script ingest với aiops_app.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from psycopg import sql

from src.config import Settings, get_settings

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 1536
SourceKind = Literal["runbook", "train_incident", "rejection"]
SOURCE_TABLES: dict[str, str] = {
    "runbook": "runbooks",
    "train_incident": "train_incidents",
    "rejection": "rejection_reasons",
}
# G4-14: lý do reject đã bị Team Lead thu hồi (migration 004) không bao giờ trả cho agent.
NOT_RETRACTED = "NOT EXISTS (SELECT 1 FROM rejection_retractions x WHERE x.rejection_id = rejection_reasons.id)"
_ACTIVE: dict[str, str] = {"rejection_reasons": f" AND {NOT_RETRACTED}"}
MAX_QUERY_CHARS = 2000
MAX_K = 20


# ---------------------------------------------------------------- embedding


@dataclass(frozen=True)
class EmbeddingBatch:
    vectors: list[list[float]]
    model: str
    input_tokens: int = 0
    cost_usd: float = 0.0


class Embedder(Protocol):
    model: str

    def embed(self, texts: Sequence[str]) -> EmbeddingBatch: ...


class OpenAIEmbedder:
    """Gọi OpenAI embeddings API (đồng bộ; trong code async dùng `KnowledgeStore.asearch`)."""

    BATCH = 96

    def __init__(self, settings: Settings | None = None, *, timeout_s: float = 30.0):
        from openai import OpenAI  # import muộn: test không cần SDK / mạng

        s = settings or get_settings()
        self.model = s.model_embedding
        self._price = s.llm_price_embedding_per_mtok
        self._client = OpenAI(
            api_key=s.openai_api_key, base_url=s.llm_base_url or None, timeout=timeout_s, max_retries=s.llm_max_retries
        )

    def embed(self, texts: Sequence[str]) -> EmbeddingBatch:
        """Mỗi lô gửi đi là một dòng trong sổ chi phí `llm_usage` (G5-02), kể cả lô lỗi."""
        from src.services import llm_usage

        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), self.BATCH):
            chunk = list(texts[start : start + self.BATCH])
            t0 = time.monotonic()
            try:
                resp = self._client.embeddings.create(model=self.model, input=chunk)
            except Exception as exc:
                llm_usage.record(llm_usage.error_event("embedding", self.model, exc, latency_ms=llm_usage.elapsed_ms(t0)))
                raise
            used = resp.usage.prompt_tokens if resp.usage else 0
            llm_usage.record(llm_usage.UsageEvent(
                kind="embedding", model=self.model, ok=True, input_tokens=used, cost_usd=used * self._price / 1_000_000,
                latency_ms=llm_usage.elapsed_ms(t0),
            ))
            data = sorted(resp.data, key=lambda d: d.index)
            for item in data:
                if len(item.embedding) != EMBEDDING_DIM:
                    raise ValueError(
                        f"{self.model} trả {len(item.embedding)} chiều, DB cần {EMBEDDING_DIM} (migration mới nếu đổi model)"
                    )
                vectors.append(list(item.embedding))
            tokens += used
        return EmbeddingBatch(vectors, self.model, tokens, tokens * self._price / 1_000_000)


class HashEmbedder:
    """Embedding giả tất định (feature hashing theo từ) cho test / CI, không gọi mạng.

    Cùng từ → cùng chiều, nên văn bản chung từ vựng vẫn gần nhau. Model riêng (`hash-1536`) nên vector giả
    không bao giờ bị so với vector thật của OpenAI.
    """

    model = "hash-1536"

    def embed(self, texts: Sequence[str]) -> EmbeddingBatch:
        return EmbeddingBatch([_hash_vector(t) for t in texts], self.model)


def _hash_vector(text: str) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    for word in _words(text):
        digest = hashlib.blake2b(word.encode(), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % EMBEDDING_DIM
        vec[idx] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def make_embedder(settings: Settings | None = None) -> Embedder | None:
    """Embedder thật nếu có OPENAI_API_KEY, không thì None (RAG tìm theo từ khoá)."""
    from src.agents.llm_client import llm_configured

    s = settings or get_settings()
    return OpenAIEmbedder(s) if llm_configured(s) else None


def vector_literal(vec: Sequence[float]) -> str:
    """Định dạng text của pgvector ('[x,y,...]'), dùng với `%s::vector`."""
    return "[" + ",".join(f"{v:.7g}" for v in vec) + "]"


def content_hash(title: str, content: str, metadata_json: str = "") -> str:
    return hashlib.sha256(f"{title}\x00{content}\x00{metadata_json}".encode()).hexdigest()


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if len(w) > 1]


# ---------------------------------------------------------------- tìm kiếm


@dataclass(frozen=True)
class KnowledgeHit:
    id: str  # citation id, vd. rb-02-memory-oom#phan-biet
    kind: str  # runbook | train_incident | rejection
    source: str  # đường dẫn file / tham chiếu gốc
    title: str
    content: str
    score: float
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SearchResult:
    hits: list[KnowledgeHit]
    mode: Literal["vector", "keyword", "structured", "none"]
    embedding_model: str = ""
    input_tokens: int = 0
    cost_usd: float = 0.0


class KnowledgeStore:
    """Đọc kho tri thức. `database` là `src.services.db.Database` (role nào cũng được, chỉ SELECT)."""

    def __init__(self, database, embedder: Embedder | None = None):
        self.database = database
        self.embedder = embedder

    def search(self, query: str, k: int = 5, sources: Sequence[str] | None = None) -> SearchResult:
        query = (query or "").strip()[:MAX_QUERY_CHARS]
        k = max(1, min(int(k), MAX_K))
        tables = _tables(sources)
        if not query or not tables:
            return SearchResult([], "none")
        tokens, cost, model = 0, 0.0, ""
        if self.embedder is not None:
            try:
                batch = self.embedder.embed([query])
                tokens, cost, model = batch.input_tokens, batch.cost_usd, batch.model
                hits = self._vector(batch.vectors[0], batch.model, k, tables)
                if hits:
                    return SearchResult(hits, "vector", model, tokens, cost)
            except Exception as exc:  # lỗi mạng / API: vẫn trả kết quả theo từ khoá
                logger.warning("embedding truy vấn lỗi (%s), chuyển sang tìm theo từ khoá", type(exc).__name__)
        hits = self._keyword(query, k, tables)
        return SearchResult(hits, "keyword" if hits else "none", model, tokens, cost)

    async def asearch(self, query: str, k: int = 5, sources: Sequence[str] | None = None) -> SearchResult:
        return await asyncio.to_thread(self.search, query, k, sources)

    # ---- memory live (G4-10): khớp có cấu trúc theo service, không cần embedding ----
    # ---- memory live (G4-10, G5-29.1): khớp có cấu trúc theo service, không cần embedding ----
    def rejections(self, services: Sequence[str], limit: int = 5) -> list[KnowledgeHit]:
        """Lý do reject live (chưa bị thu hồi, G4-14) của đề xuất nhắm / kết luận một trong `services`, mới nhất trước."""
        services = [s for s in dict.fromkeys(services) if s]
        if not services:
            return []
        stmt = sql.SQL(
            "SELECT 'rejection' AS kind, id, source, title, content, metadata, 1.0 AS score FROM rejection_reasons "
            "WHERE source_split = 'live' AND (metadata->>'service' = ANY(%(s)s) OR metadata->>'target' = ANY(%(s)s)) "
            f"AND {NOT_RETRACTED} "
            "ORDER BY metadata->>'rejected_at' DESC NULLS LAST, id LIMIT %(k)s"
        )
        return self._run(stmt, {"s": services, "k": max(1, min(int(limit), MAX_K))})

    def postmortems(self, services: Sequence[str], *, exclude: str = "", limit: int = 3) -> list[KnowledgeHit]:
        """Post-mortem SRE đã lưu và đánh dấu dùng làm kinh nghiệm (G5-29.1, PRD v2.27), service đã xác nhận thuộc
        `services`: revision MỚI NHẤT của mỗi incident (bỏ chọn ở revision sau là thôi dùng), mới nhất trước.

        Thay nguồn cũ của G4-10 (kết luận AI của incident resolved): chỉ nội dung người đã xác nhận mới thành memory.
        """
        services = [s for s in dict.fromkeys(services) if s]
        if not services:
            return []
        with self.database.transaction() as conn:
            rows = conn.execute(
                "SELECT incident_id, revision, sections, memory, saved_by, saved_at FROM ("
                "  SELECT DISTINCT ON (incident_id) incident_id, revision, sections, memory, saved_by, saved_at "
                "  FROM postmortems ORDER BY incident_id, revision DESC) p "
                "WHERE p.memory->>'use' = 'true' AND p.memory->>'service' = ANY(%s) AND p.incident_id <> %s "
                "ORDER BY p.saved_at DESC, p.incident_id LIMIT %s",
                (services, exclude, max(1, min(int(limit), MAX_K))),
            ).fetchall()
        hits = [postmortem_hit(*r) for r in rows]
        return [h for h in hits if not _leaks(h)]

    def _vector(self, vec: Sequence[float], model: str, k: int, tables: list[tuple[str, str]]) -> list[KnowledgeHit]:
        parts = [
            sql.SQL(
                "SELECT {kind} AS kind, id, source, title, content, metadata, "
                "1 - (embedding <=> %(q)s::vector) AS score FROM {table} "
                "WHERE embedding IS NOT NULL AND embedding_model = %(model)s{active}"
            ).format(kind=sql.Literal(kind), table=sql.Identifier(table), active=sql.SQL(_ACTIVE.get(table, "")))
            for kind, table in tables
        ]
        stmt = sql.SQL("SELECT * FROM ({}) h ORDER BY score DESC, id LIMIT %(k)s").format(
            sql.SQL(" UNION ALL ").join(parts)
        )
        return self._run(stmt, {"q": vector_literal(vec), "model": model, "k": k})

    def _keyword(self, query: str, k: int, tables: list[tuple[str, str]]) -> list[KnowledgeHit]:
        words = list(dict.fromkeys(_words(query)))[:64]
        if not words:
            return []
        # Chỉ ký tự \w nên an toàn với cú pháp tsquery; OR để câu hỏi dài vẫn khớp.
        tsquery = " | ".join(words)
        parts = [
            sql.SQL(
                "SELECT {kind} AS kind, id, source, title, content, metadata, "
                "ts_rank(tsv, to_tsquery('simple', %(q)s)) AS score FROM {table} "
                "WHERE tsv @@ to_tsquery('simple', %(q)s){active}"
            ).format(kind=sql.Literal(kind), table=sql.Identifier(table), active=sql.SQL(_ACTIVE.get(table, "")))
            for kind, table in tables
        ]
        stmt = sql.SQL("SELECT * FROM ({}) h ORDER BY score DESC, id LIMIT %(k)s").format(
            sql.SQL(" UNION ALL ").join(parts)
        )
        return self._run(stmt, {"q": tsquery, "k": k})

    def _run(self, stmt, params) -> list[KnowledgeHit]:
        with self.database.transaction() as conn:
            rows = conn.execute(stmt, params).fetchall()
        hits = [
            KnowledgeHit(
                id=r[1], kind=r[0], source=r[2], title=r[3], content=r[4], metadata=r[5] or {}, score=float(r[6])
            )
            for r in rows
        ]
        return [h for h in hits if not _leaks(h)]


POSTMORTEM_SECTION_CHARS = 400  # mỗi phần đưa vào prompt (nguyên nhân / cách xử lý / kết quả)


def postmortem_hit(incident_id: str, revision: int, sections: dict, memory: dict, saved_by: str, saved_at) -> KnowledgeHit:
    """Một post-mortem dùng làm memory → hit có citation id `pm-<incident>`. Nội dung là 3 phần (bỏ timeline), mỗi
    phần gộp một dòng và cắt ngắn: chữ do người / alert viết, chỉ là dữ liệu."""
    from src.models.postmortem import SECTION_TITLES

    def one_line(text: str) -> str:
        t = " ".join(str(text or "").split())
        return t if len(t) <= POSTMORTEM_SECTION_CHARS else t[: POSTMORTEM_SECTION_CHARS - 1].rstrip() + "…"

    content = "\n".join(f"{SECTION_TITLES[k]}: {one_line(sections.get(k, '')) or '(trống)'}"
                         for k in ("root_cause", "remediation", "outcome"))
    meta = {"incident_id": incident_id, "revision": revision, "service": memory.get("service"),
            "fault_type": memory.get("fault_type"), "remediation": memory.get("remediation", "unknown"),
            "saved_by": saved_by, "saved_at": saved_at.isoformat() if hasattr(saved_at, "isoformat") else saved_at}
    return KnowledgeHit(id=f"pm-{incident_id}", kind="postmortem", source=f"incidents/{incident_id}/postmortem@r{revision}",
                        title=f"Post-mortem {incident_id} (revision {revision})", content=content, score=1.0,
                        metadata=meta)


def _leaks(hit: KnowledgeHit) -> bool:
    """Lớp phòng thủ cuối (G4-09): DB đã chặn (migration 003) và ingest đã chặn, nhưng nếu bản ghi rò rỉ đề đánh giá
    vẫn lọt vào (ghi tay bằng superuser, DB cũ chưa migrate) thì không trả cho agent."""
    from src.services.knowledge_guard import record_leaks

    leaks = record_leaks(hit.kind, hit.id, source=hit.source, title=hit.title, content=hit.content,
                         metadata=hit.metadata)
    if leaks:
        logger.error("Bỏ tài liệu RAG rò rỉ đề đánh giá: %s", "; ".join(map(str, leaks[:3])))
    return bool(leaks)


def _tables(sources: Sequence[str] | None) -> list[tuple[str, str]]:
    if sources is None:
        return list(SOURCE_TABLES.items())
    unknown = set(sources) - set(SOURCE_TABLES)
    if unknown:
        raise ValueError(f"Nguồn tri thức không hợp lệ: {sorted(unknown)}")
    return [(kind, SOURCE_TABLES[kind]) for kind in dict.fromkeys(sources)]


def get_knowledge_store(settings: Settings | None = None) -> KnowledgeStore | None:
    """Store của backend (DATABASE_URL, role aiops_runtime). None khi không cấu hình DB."""
    from src.services.db import get_database, is_configured

    s = settings or get_settings()
    if not is_configured(s):
        return None
    return KnowledgeStore(get_database(s.database_url), make_embedder(s))
