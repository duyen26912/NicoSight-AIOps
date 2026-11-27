"""Audit log append-only + hash chain (MVP-06, PRD F6).

- Mỗi hành động (kể cả bị chặn) ghi đúng 1 bản ghi `AuditRecord`; không có hàm sửa / xoá.
- `hash = sha256(prev_hash + JSON chuẩn hóa)` (`models.audit.record_hash`), bản ghi đầu nối với
  `GENESIS_HASH`. Sửa một bản ghi làm đứt mọi mắt xích phía sau → `verify()` / `GET /audit` /
  `scripts/verify_audit_chain.py` chỉ ra id đầu tiên sai.
- DATABASE_URL có giá trị: Postgres (ưu tiên hơn JSONL). Không cấu hình DB: lưu trong bộ nhớ;
  `AUDIT_LOG_PATH` có giá trị thì ghi thêm mỗi bản ghi một dòng JSONL (mở file ở chế độ
  append, flush ngay) và nạp lại khi khởi động để chuỗi nối tiếp qua các lần restart.
- Vai trò của người làm nằm trong `detail["role"]` (contract MVP-02 không có cột riêng).
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.config import get_settings
from src.models.audit import GENESIS_HASH, AuditOutcome, AuditRecord, record_hash, verify_chain
from src.services.db import AuditRepository, get_database

logger = logging.getLogger("itops.hitl.audit")


def _now() -> datetime:
    return datetime.now(UTC)


class AuditLog:
    def __init__(self, path: str | Path | None = None, clock=_now, *, repository: AuditRepository | None = None):
        self._repository = repository
        self._lock = threading.Lock()
        self._records: list[AuditRecord] = []
        self._path = Path(path) if path else None
        self._clock = clock
        if self._path and self._path.exists():
            self._records = load_records(self._path)
            if (broken := verify_chain(self._records)) is not None:
                logger.error("Audit log %s bị sửa từ bản ghi id=%s; vẫn ghi tiếp nối bản ghi cuối", self._path, broken)

    def append(
        self,
        actor: str,
        action: str,
        target: str | None = None,
        outcome: AuditOutcome = "ok",
        detail: dict[str, Any] | None = None,
        *,
        role: str | None = None,
    ) -> AuditRecord:
        detail = json.loads(json.dumps(detail or {}, default=str))
        if role:
            detail.setdefault("role", role)
        if self._repository is not None:
            return self._repository.append(actor, action, target, outcome, detail, self._clock())
        with self._lock:
            prev = self._records[-1].hash if self._records else GENESIS_HASH
            record = AuditRecord(
                id=(self._records[-1].id + 1) if self._records else 1,
                at=self._clock(),
                actor=actor,
                action=action,
                target=target,
                outcome=outcome,
                detail=json.loads(json.dumps(detail, default=str)),  # chỉ giữ kiểu JSON để hash ổn định
                prev_hash=prev,
                hash=GENESIS_HASH,  # tạm, tính ngay dưới
            )
            # Hash trên đúng dạng mà verify_chain đọc lại (model_dump mode=json).
            record = record.model_copy(update={"hash": record_hash(prev, record.model_dump(mode="json"))})
            if self._path:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a", encoding="utf-8") as f:
                    f.write(record.model_dump_json() + "\n")
                    f.flush()
            self._records.append(record)
        logger.info("audit #%d %s %s %s %s", record.id, actor, action, target or "-", outcome)
        return record

    def __call__(self, actor: str, action: str, target: str | None, outcome: AuditOutcome, detail: dict) -> None:
        """Cùng chữ ký `AuditFn` của `services/chaos.py`."""
        self.append(actor, action, target, outcome, detail)

    def records(self) -> list[AuditRecord]:
        """Toàn bộ log theo id tăng dần (bản sao)."""
        if self._repository is not None:
            return self._repository.records()
        with self._lock:
            return [r.model_copy(deep=True) for r in self._records]

    def latest(self, limit: int = 200) -> list[AuditRecord]:
        if self._repository is not None:
            return self._repository.records(limit)
        if limit <= 0:
            return []
        with self._lock:
            return [r.model_copy(deep=True) for r in reversed(self._records[-limit:])]

    def verify(self) -> int | None:
        """Id bản ghi đầu tiên sai, None nếu chuỗi đúng."""
        return verify_chain(self.records())

    def __len__(self) -> int:
        if self._repository is not None:
            return len(self._repository)
        return len(self._records)


def load_records(path: Path) -> list[AuditRecord]:
    with path.open(encoding="utf-8") as f:
        return [AuditRecord.model_validate_json(line) for line in f if line.strip()]


# ---------------- instance dùng chung ----------------
_default: AuditLog | None = None
_default_lock = threading.Lock()


def get_audit_log() -> AuditLog:
    """Audit log của tiến trình (chaos, auth, proposal cùng ghi vào đây)."""
    global _default
    with _default_lock:
        if _default is None:
            settings = get_settings()
            repository = AuditRepository(get_database(settings.database_url)) if settings.database_url else None
            _default = AuditLog(
                None if repository is not None else settings.audit_log_path or None, repository=repository
            )
        return _default


def set_audit_log(log: AuditLog | None) -> None:
    """Test thay log riêng; None → dựng lại từ settings ở lần gọi sau."""
    global _default
    with _default_lock:
        _default = log


def audit_fn(actor: str, action: str, target: str | None, outcome: AuditOutcome, detail: dict) -> None:
    """`AuditFn` cho `ChaosService`: luôn ghi vào log hiện tại (kể cả khi test đổi log)."""
    get_audit_log().append(actor, action, target, outcome, detail)
