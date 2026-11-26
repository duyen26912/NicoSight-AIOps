"""Chặn rò rỉ đề đánh giá vào kho RAG (G4-09, hard rule F9 / PRD §7.4).

Kho tri thức chỉ được chứa runbook, sự cố tập Train (RCAEval RE1-OB + RE2-SS, cả hai bộ đều thuộc Train) và lý do
reject. Không được có case Dev / Test / Generalization Test, `inject_time`, hay đáp án của chúng.

Luật quét một bản ghi (id, source, title, content, metadata), dùng chung cho:
- `scripts/ingest_knowledge.py` (từ chối cả lô, exit ≠ 0, trước khi ghi DB);
- `scripts/check_knowledge_leak.py` (quét file đã commit và / hoặc bảng trong DB đang chạy);
- `KnowledgeStore` (bỏ hit vi phạm lúc tra, lớp phòng thủ cuối nếu DB bị ghi vòng qua ingest);
- migration 003 có cùng luật bằng SQL (`knowledge_leak()` + CHECK trên 3 bảng).

Luật:
1. Mọi mã case RCAEval (`re<n>-<hệ>-<4 số>`) phải thuộc bộ Train (re1-ob, re2-ss). Đúng tuyệt đối vì mọi tập đánh
   giá (re2-ob Dev/Test, re2-tt + re3-ob Generalization) nằm ở bộ khác, và không cần file split (image backend không
   có `eval/`). Có file split thì kiểm thêm: mã phải nằm trong split train.
2. Không có chuỗi `inject_time` (đề mù chỉ có `alert_time`, quyết định 19/11).
3. Thẻ `train_incident`: id phải là một mã case Train.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

TRAIN_DATASETS: tuple[str, ...] = ("re1-ob", "re2-ss")
CASE_ID = re.compile(r"(?<![a-z0-9])(re\d-[a-z]{2})-(\d{4})(?![0-9])", re.IGNORECASE)
FORBIDDEN_TERMS: tuple[str, ...] = ("inject_time",)


@dataclass(frozen=True)
class Leak:
    record: str  # "<kind>:<id>"
    reason: str

    def __str__(self) -> str:
        return f"{self.record}: {self.reason}"


def load_train_ids(path: Path) -> set[str] | None:
    """Mã case split train từ file split (script truyền đường dẫn vào: `src/` không nhắc file RCAEval, luật G3-15);
    None khi không có file (image backend) → chỉ kiểm theo bộ."""
    if not path.exists():
        return None
    return set(json.loads(path.read_text(encoding="utf-8"))["splits"]["train"])


def case_ids(text: str) -> list[str]:
    return [f"{m.group(1).lower()}-{m.group(2)}" for m in CASE_ID.finditer(text or "")]


def text_leaks(text: str, train_ids: Collection[str] | None = None) -> list[str]:
    """Lý do vi phạm trong một đoạn văn bản (rỗng = sạch)."""
    reasons: list[str] = []
    for cid in dict.fromkeys(case_ids(text)):
        if cid.rsplit("-", 1)[0] not in TRAIN_DATASETS:
            reasons.append(f"nhắc case ngoài Train {cid}")
        elif train_ids is not None and cid not in train_ids:
            reasons.append(f"nhắc {cid} không có trong split train")
    low = (text or "").lower()
    reasons += [f"chứa '{t}'" for t in FORBIDDEN_TERMS if t in low]
    return reasons


def record_leaks(
    kind: str,
    id: str,
    *,
    source: str = "",
    title: str = "",
    content: str = "",
    metadata: dict | str | None = None,
    train_ids: Collection[str] | None = None,
) -> list[Leak]:
    meta = metadata if isinstance(metadata, str) else json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True)
    blob = "\n".join([id, source, title, content, meta])
    leaks = [Leak(f"{kind}:{id}", r) for r in text_leaks(blob, train_ids)]
    if kind == "train_incident":
        ids = case_ids(id)
        if len(ids) != 1 or ids[0] != id.lower() or ids[0].rsplit("-", 1)[0] not in TRAIN_DATASETS:
            leaks.append(Leak(f"{kind}:{id}", "id thẻ Train phải là mã case của bộ Train (re1-ob / re2-ss)"))
    return leaks


def scan(records: Iterable[dict], train_ids: Collection[str] | None = None) -> list[Leak]:
    """`records`: dict có kind, id, source, title, content, metadata (thiếu khoá = rỗng)."""
    out: list[Leak] = []
    for r in records:
        out += record_leaks(r["kind"], str(r["id"]), source=r.get("source", "") or "", title=r.get("title", "") or "",
                            content=r.get("content", "") or "", metadata=r.get("metadata"), train_ids=train_ids)
    return out


def scan_database(conn, train_ids: Collection[str] | None = None) -> list[Leak]:
    """Quét cả 3 bảng tri thức + dòng thu hồi (role nào có SELECT cũng được). Dùng sau ingest / trên server đang chạy."""
    from src.services.vector_store import SOURCE_TABLES

    records = []
    for kind, table in SOURCE_TABLES.items():
        rows = conn.execute(f"SELECT id, source, title, content, metadata FROM {table}").fetchall()  # noqa: S608
        records += [{"kind": kind, "id": r[0], "source": r[1], "title": r[2], "content": r[3], "metadata": r[4]}
                    for r in rows]
    # Dòng thu hồi lý do reject (G4-14, migration 004): lý do do Team Lead gõ, cũng không được nhắc đề đánh giá.
    if conn.execute("SELECT to_regclass('rejection_retractions')").fetchone()[0] is not None:
        rows = conn.execute("SELECT rejection_id, retracted_by, reason FROM rejection_retractions").fetchall()
        records += [{"kind": "retraction", "id": r[0], "source": "", "title": "", "content": r[2],
                     "metadata": {"retracted_by": r[1]}} for r in rows]
    return scan(records, train_ids)
