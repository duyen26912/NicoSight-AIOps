"""Xem kho tri thức RAG và thu hồi lý do reject (G4-14, F9 / PRD v2.5). API ở `src/api/knowledge.py`.

- Đọc: tổng quan kho, lý do reject (kèm proposal / incident gốc và số incident đã trích), runbook. Chỉ SELECT, chạy
  bằng role backend `aiops_runtime`.
- Thu hồi (chỉ Team Lead, lý do bắt buộc): memory chỉ thêm, nên không sửa / xoá dòng `rejection_reasons` mà thêm
  một dòng `rejection_retractions` (migration 004; `aiops_runtime` chỉ có SELECT + INSERT, khoá chính = tối đa 1 lần).
  `KnowledgeStore` bỏ qua lý do đã thu hồi, nên lần chẩn đoán live sau không thấy nó nữa.
- Audit `knowledge.retract` cho mọi kết quả, kể cả bị chặn (INV-3, tests/safety/SCENARIOS.md). Lần thành công ghi
  dòng thu hồi và audit trong CÙNG transaction. Lỗi bị chặn mang `audited = True`: `Database.transaction` commit
  bản ghi `blocked` rồi mới raise.
- Không cấu hình DB (chạy in-memory): kho tri thức không có, đọc / thu hồi trả 503 KNOWLEDGE_UNAVAILABLE.
- Post-mortem làm memory (G5-29.1): revision mới nhất của mỗi incident, có dùng làm kinh nghiệm hay không, số incident
  đã trích. Sửa = SRE lưu revision mới ở trang incident (không có thu hồi riêng).
"""

from __future__ import annotations

import re
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime

from src.models.knowledge import (
    KnowledgeSummary,
    PostMortemMemoryItem,
    PostMortemMemoryPage,
    RejectionMemoryItem,
    RejectionPage,
    RejectionStatus,
    Retraction,
    RunbookDetail,
    RunbookSection,
    RunbookSectionRef,
    RunbookSummary,
    SourceStats,
    TrainBucket,
)
from src.services.knowledge_guard import record_leaks
from src.services.vector_store import postmortem_hit

ACTION_RETRACT = "knowledge.retract"
MAX_PAGE = 100
MIN_REASON_CHARS = 3
MAX_REASON_CHARS = 1000
# 5 mục cố định của runbook, theo thứ tự (knowledge/README.md): tiêu đề `##` → phần sau dấu # của citation id.
# scripts/ingest_knowledge.py dùng chung bảng này.
RUNBOOK_SECTIONS: dict[str, str] = {
    "Triệu chứng": "trieu-chung",
    "Cần xem": "can-xem",
    "Phân biệt với lỗi giống": "phan-biet",
    "Khắc phục (trong allowlist)": "khac-phuc",
    "Khi nào đưa cho người": "dua-cho-nguoi",
}
_SECTION_ORDER = {slug: i for i, slug in enumerate(RUNBOOK_SECTIONS.values())}
_SECTION_HEADING = {slug: heading for heading, slug in RUNBOOK_SECTIONS.items()}
_RUNBOOK_ID = re.compile(r"^rb-[a-z0-9-]{1,80}$")

# Số incident có RCA đang lưu trích từng tài liệu của một nguồn (citation, G4-08 / G4-10 / G5-29.1).
def _cites(source: str) -> str:
    assert source in ("rejection", "postmortem")
    return _CITES_TEMPLATE.replace("{source}", source)


_CITES_TEMPLATE = """
cites AS (
    SELECT c->>'ref' AS ref, count(DISTINCT i.id) AS n,
           max(COALESCE(i.rca->>'finished_at', i.rca->>'started_at')::timestamptz) AS last_at,
           (array_agg(i.id ORDER BY COALESCE(i.rca->>'finished_at', i.rca->>'started_at')::timestamptz DESC
                      NULLS LAST, i.id))[1] AS last_incident
    FROM incidents i
    CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(i.rca->'citations') = 'array' THEN i.rca->'citations' ELSE '[]'::jsonb END) c
    WHERE c->>'source' = '{source}'
    GROUP BY 1
)"""
_CITES = _cites("rejection")
# Revision mới nhất của post-mortem mỗi incident (bảng chỉ thêm, migration 006 / 010).
_LATEST_PM = """
latest AS (
    SELECT DISTINCT ON (incident_id) incident_id, revision, sections, memory, saved_by, saved_at
    FROM postmortems ORDER BY incident_id, revision DESC
)"""


class KnowledgeError(Exception):
    """Lỗi nghiệp vụ, route đổi thành `ApiError`. `audited`: đã ghi audit (route không ghi lần nữa)."""

    def __init__(self, status: int, code: str, message: str, *, audited: bool = False):
        super().__init__(message)
        self.status, self.code, self.message, self.audited = status, code, message, audited


def _unavailable() -> KnowledgeError:
    return KnowledgeError(503, "KNOWLEDGE_UNAVAILABLE", "Chưa cấu hình cơ sở dữ liệu nên chưa có kho tri thức")


class KnowledgeCatalog:
    """`database`: `src.services.db.Database` (None = chạy in-memory, không có kho). `audit`: `src.hitl.audit.AuditLog`."""

    def __init__(self, database, audit, clock=lambda: datetime.now(UTC)):
        self.database = database
        self.audit = audit
        self._clock = clock

    # ---------------- đọc ----------------
    @contextmanager
    def _conn(self):
        if self.database is None:
            raise _unavailable()
        with self.database.transaction() as conn:
            yield conn

    def summary(self) -> KnowledgeSummary:
        with self._conn() as conn:
            stats = []
            for source, table in (("runbook", "runbooks"), ("train_incident", "train_incidents"),
                                  ("rejection", "rejection_reasons")):
                n, vec, last = conn.execute(
                    f"SELECT count(*), count(embedding), max(updated_at) FROM {table}"  # noqa: S608 - tên bảng cố định
                ).fetchone()
                stats.append(SourceStats(source=source, count=n, with_vector=vec, last_updated_at=last))
            docs = conn.execute("SELECT count(DISTINCT COALESCE(metadata->>'runbook_id', split_part(id, '#', 1))) "
                                "FROM runbooks").fetchone()[0]
            retracted = conn.execute("SELECT count(*) FROM rejection_retractions").fetchone()[0]
            breakdown = [TrainBucket(dataset=d, fault=f, count=n, with_vector=vec) for d, f, n, vec in conn.execute(
                "SELECT COALESCE(metadata->>'dataset', 'unknown') AS d, COALESCE(metadata->>'fault', 'unknown') AS f, "
                "count(*), count(embedding) FROM train_incidents GROUP BY 1, 2 ORDER BY 1, 2").fetchall()]
            pm_saved, pm_used = conn.execute(
                f"WITH {_LATEST_PM} SELECT count(*), count(*) FILTER (WHERE memory->>'use' = 'true') FROM latest"
            ).fetchone()
            models = [r[0] for r in conn.execute(
                "SELECT DISTINCT embedding_model FROM (SELECT embedding_model FROM runbooks UNION ALL "
                "SELECT embedding_model FROM train_incidents UNION ALL SELECT embedding_model FROM rejection_reasons) m "
                "WHERE embedding_model IS NOT NULL ORDER BY 1").fetchall()]
        by = {s.source: s for s in stats}
        ingested = [t for t in (by["runbook"].last_updated_at, by["train_incident"].last_updated_at) if t]
        return KnowledgeSummary(
            sources=stats,
            train_breakdown=breakdown,
            runbook_documents=docs,
            rejections_active=by["rejection"].count - retracted,
            rejections_retracted=retracted,
            embedding_models=models,
            last_ingest_at=max(ingested) if ingested else None,
            postmortems_saved=pm_saved,
            postmortems_in_memory=pm_used,
        )

    def rejections(
        self,
        *,
        service: str | None = None,
        action: str | None = None,
        rejected_by: str | None = None,
        status: RejectionStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> RejectionPage:
        limit, offset = max(1, min(int(limit), MAX_PAGE)), max(0, int(offset))
        where, params = ["TRUE"], {}
        if service:
            where.append("(r.metadata->>'service' = %(service)s OR r.metadata->>'target' = %(service)s)")
            params["service"] = service
        if action:
            where.append("r.metadata->>'action' = %(action)s")
            params["action"] = action
        if rejected_by:
            where.append("r.metadata->>'rejected_by' = %(rejected_by)s")
            params["rejected_by"] = rejected_by
        if status == "active":
            where.append("x.rejection_id IS NULL")
        elif status == "retracted":
            where.append("x.rejection_id IS NOT NULL")
        cond = " AND ".join(where)
        base = "FROM rejection_reasons r LEFT JOIN rejection_retractions x ON x.rejection_id = r.id"
        with self._conn() as conn:
            total = conn.execute(f"SELECT count(*) {base} WHERE {cond}", params).fetchone()[0]  # noqa: S608
            rows = conn.execute(
                f"WITH {_CITES} SELECT r.id, r.title, r.content, r.metadata, x.retracted_by, x.retracted_at, x.reason, "
                f"COALESCE(c.n, 0), c.last_at, c.last_incident {base} LEFT JOIN cites c ON c.ref = r.id "
                f"WHERE {cond} ORDER BY r.metadata->>'rejected_at' DESC NULLS LAST, r.id "
                f"LIMIT %(limit)s OFFSET %(offset)s",  # noqa: S608 - điều kiện ghép từ chuỗi cố định, giá trị là tham số
                {**params, "limit": limit, "offset": offset},
            ).fetchall()
        return RejectionPage(items=[_item(r) for r in rows], total=total, limit=limit, offset=offset)

    def rejection(self, rejection_id: str) -> RejectionMemoryItem | None:
        with self._conn() as conn:
            row = conn.execute(
                f"WITH {_CITES} SELECT r.id, r.title, r.content, r.metadata, x.retracted_by, x.retracted_at, x.reason, "
                "COALESCE(c.n, 0), c.last_at, c.last_incident FROM rejection_reasons r "
                "LEFT JOIN rejection_retractions x ON x.rejection_id = r.id LEFT JOIN cites c ON c.ref = r.id "
                "WHERE r.id = %s",
                (rejection_id,),
            ).fetchone()
        return _item(row) if row else None

    def postmortems(
        self,
        *,
        service: str | None = None,
        fault_type: str | None = None,
        in_memory: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PostMortemMemoryPage:
        """Revision mới nhất của post-mortem mỗi incident, mới lưu trước; lọc theo service / loại lỗi đã xác nhận."""
        limit, offset = max(1, min(int(limit), MAX_PAGE)), max(0, int(offset))
        where, params = ["TRUE"], {}
        if service:
            where.append("l.memory->>'service' = %(service)s")
            params["service"] = service
        if fault_type:
            where.append("l.memory->>'fault_type' = %(fault_type)s")
            params["fault_type"] = fault_type
        if in_memory is True:
            where.append("l.memory->>'use' = 'true'")
        elif in_memory is False:
            where.append("COALESCE(l.memory->>'use', 'false') <> 'true'")
        cond = " AND ".join(where)
        with self._conn() as conn:
            total = conn.execute(f"WITH {_LATEST_PM} SELECT count(*) FROM latest l WHERE {cond}",  # noqa: S608
                                 params).fetchone()[0]
            rows = conn.execute(
                f"WITH {_LATEST_PM}, {_cites('postmortem')} "
                "SELECT l.incident_id, l.revision, l.sections, l.memory, l.saved_by, l.saved_at, i.data->>'status', "
                "COALESCE(c.n, 0), c.last_at, c.last_incident FROM latest l "
                "LEFT JOIN incidents i ON i.id = l.incident_id "
                "LEFT JOIN cites c ON c.ref = 'pm-' || l.incident_id "
                f"WHERE {cond} ORDER BY l.saved_at DESC, l.incident_id "
                "LIMIT %(limit)s OFFSET %(offset)s",  # noqa: S608 - điều kiện ghép từ chuỗi cố định, giá trị là tham số
                {**params, "limit": limit, "offset": offset},
            ).fetchall()
        return PostMortemMemoryPage(items=[_pm_item(r) for r in rows], total=total, limit=limit, offset=offset)

    def runbooks(self) -> list[RunbookSummary]:
        return [_runbook_summary(doc_id, chunks) for doc_id, chunks in self._runbook_chunks(None).items()]

    def runbook(self, runbook_id: str) -> RunbookDetail | None:
        doc_id = (runbook_id or "").split("#", 1)[0]  # nhận cả ID citation của một mục
        if not _RUNBOOK_ID.match(doc_id):
            return None
        chunks = self._runbook_chunks(doc_id).get(doc_id)
        return _runbook_detail(doc_id, chunks) if chunks else None

    def _runbook_chunks(self, doc_id: str | None) -> dict[str, list[tuple]]:
        sql = ("SELECT id, source, title, content, metadata, embedding IS NOT NULL, updated_at FROM runbooks "
               "WHERE %(doc)s::text IS NULL OR COALESCE(metadata->>'runbook_id', split_part(id, '#', 1)) = %(doc)s "
               "ORDER BY id")
        with self._conn() as conn:
            rows = conn.execute(sql, {"doc": doc_id}).fetchall()
        docs: dict[str, list[tuple]] = {}
        for row in rows:
            docs.setdefault((row[4] or {}).get("runbook_id") or row[0].split("#", 1)[0], []).append(row)
        for chunks in docs.values():
            chunks.sort(key=lambda r: (_SECTION_ORDER.get(_slug(r), len(_SECTION_ORDER)), r[0]))
        return dict(sorted(docs.items()))

    # ---------------- thu hồi ----------------
    def retract(self, rejection_id: str, actor: str, role: str | None, reason: str) -> RejectionMemoryItem:
        """Team Lead thu hồi một lý do reject. Lỗi: 403 ROLE_FORBIDDEN, 422 VALIDATION_ERROR / KNOWLEDGE_LEAK,
        404 NOT_FOUND, 409 ALREADY_RETRACTED, 503 KNOWLEDGE_UNAVAILABLE. Mọi kết quả đều có audit."""
        reason = (reason or "").strip()
        tx = self.database.transaction() if self.database is not None else nullcontext()
        with tx as conn:
            try:
                if role != "lead":
                    raise KnowledgeError(403, "ROLE_FORBIDDEN", "Chỉ Team Lead được thu hồi lý do reject")
                if not MIN_REASON_CHARS <= len(reason) <= MAX_REASON_CHARS:
                    raise KnowledgeError(422, "VALIDATION_ERROR",
                                         f"Bắt buộc ghi lý do thu hồi ({MIN_REASON_CHARS}–{MAX_REASON_CHARS} ký tự)")
                if conn is None:
                    raise _unavailable()
                row = conn.execute("SELECT metadata FROM rejection_reasons WHERE id = %s", (rejection_id,)).fetchone()
                if row is None:
                    raise KnowledgeError(404, "NOT_FOUND", "Lý do reject không tồn tại")
                if record_leaks("retraction", rejection_id, content=reason, metadata={"retracted_by": actor}):
                    raise KnowledgeError(422, "KNOWLEDGE_LEAK",
                                         "Lý do thu hồi nhắc case đề đánh giá hoặc inject_time, không được lưu")
                cur = conn.execute(
                    "INSERT INTO rejection_retractions (rejection_id, retracted_by, retracted_at, reason) "
                    "VALUES (%s, %s, %s, %s) ON CONFLICT (rejection_id) DO NOTHING",
                    (rejection_id, actor, self._clock(), reason),
                )
                if not cur.rowcount:
                    raise KnowledgeError(409, "ALREADY_RETRACTED", "Lý do reject này đã được thu hồi")
            except KnowledgeError as e:
                self.audit.append(actor, ACTION_RETRACT, rejection_id, "blocked",
                                  {"code": e.code, "message": e.message}, role=role)
                e.audited = True
                raise
            meta = row[0] or {}
            self.audit.append(actor, ACTION_RETRACT, rejection_id, "ok", {
                "reason": reason,
                "rejection": {k: meta.get(k) for k in ("service", "action", "target", "incident_id", "proposal_id",
                                                       "rejected_by")},
            }, role=role)
        item = self.rejection(rejection_id)
        assert item is not None
        return item


# ---------------- dựng model ----------------
def _item(row) -> RejectionMemoryItem:
    rid, title, content, meta, by, at, why, n, last_at, last_inc = row
    meta = meta or {}
    return RejectionMemoryItem(
        id=rid, title=title or "", content=content, reason=meta.get("reason") or "",
        action=meta.get("action"), target=meta.get("target"), replicas=meta.get("replicas"),
        service=meta.get("service"), root_cause=meta.get("root_cause"), fault_type=meta.get("fault_type"),
        incident_id=meta.get("incident_id"), proposal_id=meta.get("proposal_id"),
        rejected_by=meta.get("rejected_by"), requester=meta.get("requester"),
        rejected_at=meta.get("rejected_at"),
        status="retracted" if by else "active",
        retraction=Retraction(retracted_by=by, retracted_at=at, reason=why) if by else None,
        cited_count=n, last_cited_at=last_at, last_cited_incident_id=last_inc,
    )


def _pm_item(row) -> PostMortemMemoryItem:
    inc, rev, sections, memory, by, at, status, n, last_at, last_inc = row
    memory = memory or {}
    hit = postmortem_hit(inc, rev, sections or {}, memory, by, at)
    return PostMortemMemoryItem(
        id=hit.id, incident_id=inc, revision=rev, in_memory=memory.get("use") is True,
        service=memory.get("service"), fault_type=memory.get("fault_type"), remediation=memory.get("remediation"),
        content=hit.content, saved_by=by, saved_at=at, incident_status=status,
        cited_count=n, last_cited_at=last_at, last_cited_incident_id=last_inc,
    )


def _slug(row) -> str:
    return (row[4] or {}).get("section") or row[0].split("#", 1)[-1]


def _doc_title(row) -> str:
    return (row[2] or "").rsplit(" · ", 1)[0] or row[0]


def _runbook_summary(doc_id: str, chunks: list[tuple]) -> RunbookSummary:
    meta = chunks[0][4] or {}
    return RunbookSummary(
        id=doc_id, title=_doc_title(chunks[0]), source=chunks[0][1],
        fault_type=list(meta.get("fault_type") or []), signals=list(meta.get("signals") or []),
        allowed_actions=list(meta.get("allowed_actions") or []),
        sections=[RunbookSectionRef(id=r[0], section=_slug(r), heading=_SECTION_HEADING.get(_slug(r), _slug(r)))
                  for r in chunks],
        with_vector=all(r[5] for r in chunks), updated_at=max((r[6] for r in chunks if r[6]), default=None),
    )


def _split_chunk(content: str) -> tuple[str, str]:
    """Chunk = '# tiêu đề\\n\\n<mở đầu>\\n\\n## <mục>\\n\\n<nội dung>' (ingest) → (mở đầu, nội dung mục)."""
    parts = re.split(r"^## +.*$", content or "", maxsplit=1, flags=re.M)
    head, body = (parts[0], parts[1]) if len(parts) == 2 else ("", parts[0])
    intro = re.sub(r"^# +.+$", "", head, count=1, flags=re.M).strip()
    return intro, body.strip()


def _runbook_detail(doc_id: str, chunks: list[tuple]) -> RunbookDetail:
    summary = _runbook_summary(doc_id, chunks)
    intro, sections = "", []
    for ref, row in zip(summary.sections, chunks, strict=True):
        part_intro, body = _split_chunk(row[3])
        intro = intro or part_intro
        sections.append(RunbookSection(**ref.model_dump(), body=body))
    markdown = "\n\n".join([f"# {summary.title}", *([intro] if intro else []),
                            *(f"## {s.heading}\n\n{s.body}" for s in sections)]) + "\n"
    return RunbookDetail(**summary.model_dump(exclude={"sections"}), intro=intro, sections=sections, markdown=markdown)


def get_knowledge_catalog() -> KnowledgeCatalog:
    """Catalog của tiến trình (DATABASE_URL, role aiops_runtime). Test thay bằng `app.dependency_overrides`."""
    from src.config import get_settings
    from src.hitl.audit import get_audit_log
    from src.services.db import get_database, is_configured

    s = get_settings()
    return KnowledgeCatalog(get_database(s.database_url) if is_configured(s) else None, get_audit_log())
