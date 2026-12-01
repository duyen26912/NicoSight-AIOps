"""Audit log append-only có hash chain — contract MVP-02, hiện thực ở MVP-06.

Mọi endpoint thay đổi trạng thái ghi 1 bản ghi, kể cả khi bị chặn (`outcome="blocked"`).
`hash = sha256(prev_hash + JSON chuẩn hóa của các trường còn lại)`; bản ghi đầu có `prev_hash = "0" * 64`.
`scripts/verify_audit_chain.py` kiểm tra lại chuỗi.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AuditOutcome = Literal["ok", "blocked", "error"]
GENESIS_HASH = "0" * 64


class AuditRecord(BaseModel):
    id: int = Field(..., ge=1, description="Tăng dần, không bao giờ sửa/xoá")
    at: datetime
    actor: str = Field(..., description="username, 'agent', 'alertmanager' hoặc 'system'")
    action: str = Field(..., description="vd. auth.login, proposal.submit, proposal.approve, executor.run, chaos.inject")
    target: str | None = Field(default=None, description="vd. p_1a2b3c4d, inc-…, deployment/paymentservice")
    outcome: AuditOutcome
    detail: dict[str, Any] = Field(default_factory=dict, description="vd. {'code': 'SELF_APPROVAL_FORBIDDEN'}")
    prev_hash: str = Field(..., min_length=64, max_length=64)
    hash: str = Field(..., min_length=64, max_length=64)


class AuditLog(BaseModel):
    """GET /audit: bản ghi mới nhất trước, kèm kết quả kiểm tra hash chain trên toàn bộ log."""

    items: list[AuditRecord] = Field(default_factory=list)
    chain_ok: bool
    broken_at: int | None = Field(default=None, description="id bản ghi đầu tiên sai hash, nếu có")


def record_hash(prev_hash: str, record: dict[str, Any]) -> str:
    """Hash của một bản ghi: sha256(prev_hash + JSON chuẩn hóa của mọi trường trừ `hash`/`prev_hash`).

    Dùng chung cho nơi ghi (MVP-06) và nơi kiểm (`GET /audit`, `scripts/verify_audit_chain.py`).
    """
    body = {k: v for k, v in record.items() if k not in ("hash", "prev_hash")}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256((prev_hash + canonical).encode()).hexdigest()


def verify_chain(records: list[AuditRecord]) -> int | None:
    """Trả id bản ghi đầu tiên sai (hash hoặc liên kết), None nếu cả chuỗi đúng. `records` theo id tăng dần."""
    prev = GENESIS_HASH
    for r in records:
        if r.prev_hash != prev or r.hash != record_hash(prev, r.model_dump(mode="json")):
            return r.id
        prev = r.hash
    return None


# ---------------- audit theo incident (US06, contract G5-03; G5-04 hiện thực GET /audit?incident_id=) ----------------
ACTION_INCIDENT_VIEW = "incident.view"  # G5-04: ghi lần đầu mỗi user mở chi tiết incident (target = incident id)


def concerns_incident(record: AuditRecord, incident_id: str, proposal_ids: set[str] | frozenset[str]) -> bool:
    """Bản ghi thuộc incident: target là incident hoặc một proposal của nó, hoặc `detail.incident_id` là incident.

    Một định nghĩa cho cả `GET /audit?incident_id=` (G5-04) và post-mortem (G5-03).
    """
    return (
        record.target == incident_id
        or (record.target is not None and record.target in proposal_ids)
        or record.detail.get("incident_id") == incident_id
    )
