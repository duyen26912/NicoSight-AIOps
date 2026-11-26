"""Memory lý do reject (G4-10, F9 / US08): Team Lead từ chối đề xuất → lưu vào kho tri thức `rejection_reasons`.

Lần chẩn đoán live sau có cùng service tra lại (`src/agents/tools/rag.py`) và đưa vào prompt: "lần trước đề xuất X
bị từ chối vì …", để agent không lặp lại đề xuất đã bị bác vì cùng lý do.

- Một dòng / proposal bị reject, id `rej-<proposal id>`, `source_split = 'live'` (bảng chỉ nhận 'train' | 'live').
- Ghi bằng role backend (`aiops_runtime` có INSERT, không có UPDATE / DELETE: memory append-only, migration 002).
- Ghi trong CÙNG transaction với proposal + audit (`ProposalService.reject`), trong một savepoint: ghi memory lỗi
  không làm hỏng quyết định reject đã có audit (audit ghi lại `memory: error`).
- Chưa nhúng vector lúc ghi (không gọi OpenAI trong transaction của reject): tra lại theo service (khớp có cấu trúc trên
  metadata), và theo từ khoá nhờ cột `tsv`.
- Nội dung nhắc case đề đánh giá / `inject_time` (`knowledge_guard`) → không ghi (DB cũng chặn, migration 003).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from psycopg.types.json import Jsonb

from src.models.proposal import Proposal
from src.models.rca import RCAResult
from src.services.knowledge_guard import record_leaks

logger = logging.getLogger("itops.services.rejection_memory")

MAX_REASON_CHARS = 1000


@dataclass(frozen=True)
class RejectionRecord:
    id: str
    source: str
    title: str
    content: str
    metadata: dict = field(default_factory=dict)


def build_record(p: Proposal, rca: RCAResult | None, *, rejected_by: str, at: datetime) -> RejectionRecord:
    """Bản ghi memory của một proposal bị reject. `service` = root cause đã kết luận (nếu có), không thì target."""
    root = rca.root_cause if rca else None
    fault = rca.fault_type if rca else None
    action = p.action + (f" về {p.replicas} replica" if p.action == "scale" and p.replicas else "")
    verdict = f"kết luận root cause {root} ({fault or 'chưa rõ loại lỗi'})" if root else "chưa có kết luận root cause"
    reason = (p.reject_reason or "").strip()[:MAX_REASON_CHARS]
    content = (
        f"Đề xuất {action} Deployment {p.target} cho incident {p.incident_id} ({verdict}) bị Team Lead {rejected_by} "
        f"từ chối lúc {at:%Y-%m-%d %H:%M} UTC.\nLý do từ chối: {reason}"
    )
    return RejectionRecord(
        id=f"rej-{p.id}",
        source=f"proposal:{p.id}",
        title=f"Từ chối {p.action} {p.target} ({p.incident_id})",
        content=content,
        metadata={
            "incident_id": p.incident_id,
            "proposal_id": p.id,
            "action": p.action,
            "target": p.target,
            "replicas": p.replicas,
            "service": root or p.target,
            "root_cause": root,
            "fault_type": fault,
            "reason": reason,
            "rejected_by": rejected_by,
            "requester": p.requester,
            "created_by": p.created_by,
            "rejected_at": at.isoformat(),
        },
    )


class RejectionMemory:
    """Ghi memory vào Postgres. `database` là `src.services.db.Database` (dùng lại transaction đang mở nếu có)."""

    def __init__(self, database):
        self.database = database

    def save(self, record: RejectionRecord) -> str:
        """Ghi một bản ghi; trả trạng thái cho audit: `saved` | `exists` | `skipped_leak` | `error`. Không raise."""
        leaks = record_leaks("rejection", record.id, source=record.source, title=record.title,
                             content=record.content, metadata=record.metadata)
        if leaks:
            logger.warning("Không lưu lý do reject %s vào memory: %s", record.id, "; ".join(map(str, leaks[:3])))
            return "skipped_leak"
        try:
            with self.database.transaction() as conn, conn.transaction():  # savepoint khi đã có transaction ngoài
                cur = conn.execute(
                    "INSERT INTO rejection_reasons (id, content, source, source_split, title, metadata) "
                    "VALUES (%s, %s, %s, 'live', %s, %s) ON CONFLICT (id) DO NOTHING",
                    (record.id, record.content, record.source, record.title, Jsonb(record.metadata)),
                )
                return "saved" if cur.rowcount else "exists"
        except Exception as exc:  # memory lỗi không được làm hỏng quyết định reject
            logger.warning("Lưu lý do reject %s lỗi: %s", record.id, type(exc).__name__)
            return "error"
