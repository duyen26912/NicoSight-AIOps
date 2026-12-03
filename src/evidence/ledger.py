"""Sổ evidence có ID (US02-S0, C3) — gốc của grounding.

Mỗi lần một tool chỉ đọc trả dữ liệu, tool ghi các quan sát vào sổ và đưa cho LLM
CHỈ phần tóm tắt kèm ID (`m-3`, `l-1`...). LLM trích ID trong `RunResult.evidence_ids`;
Verifier (`grounding.py`) giữ lại những ID có trong sổ, bỏ phần còn lại. Nhờ vậy
"evidence bịa" đo được tự động (grounding rate, PRD §9).

Một sổ cho một lần chẩn đoán (một incident / một case). Khi chạy self-consistency
×3, ba lần chạy dùng chung một sổ: cùng quan sát thì cùng ID.

Xác định, không LLM.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime

from src.models.rca import Evidence, EvidenceSource

_PREFIX: dict[str, str] = {"metrics": "m", "logs": "l", "traces": "t", "topology": "g", "changes": "c"}


class EvidenceLedger:
    def __init__(self) -> None:
        self._items: dict[str, Evidence] = {}
        self._counters: dict[str, int] = {p: 0 for p in _PREFIX.values()}
        self._dedup: dict[str, str] = {}  # khóa nội dung → id

    def add(
        self,
        source: EvidenceSource,
        text: str,
        *,
        service: str | None = None,
        observed_at: datetime | None = None,
        ref: dict | None = None,
    ) -> Evidence:
        """Ghi một quan sát; quan sát trùng (cùng source/service/text/ref) trả lại ID cũ."""
        ref = ref or {}
        key = json.dumps([source, service, text, ref], sort_keys=True, default=str)
        if key in self._dedup:
            return self._items[self._dedup[key]]
        prefix = _PREFIX[source]
        self._counters[prefix] += 1
        ev = Evidence(
            id=f"{prefix}-{self._counters[prefix]}",
            source=source,
            service=service,
            text=text[:500],
            observed_at=observed_at,
            ref=ref,
        )
        self._items[ev.id] = ev
        self._dedup[key] = ev.id
        return ev

    def get(self, evidence_id: str) -> Evidence | None:
        return self._items.get(evidence_id)

    def __contains__(self, evidence_id: object) -> bool:
        return evidence_id in self._items

    def __len__(self) -> int:
        return len(self._items)

    def all(self) -> list[Evidence]:
        return list(self._items.values())

    def resolve(self, ids: Iterable[str]) -> tuple[list[Evidence], list[str]]:
        """Tách ID thành (evidence có thật, ID không có trong sổ). Giữ thứ tự, bỏ trùng."""
        found: list[Evidence] = []
        missing: list[str] = []
        seen: set[str] = set()
        for i in ids:
            if i in seen:
                continue
            seen.add(i)
            ev = self._items.get(i)
            if ev is None:
                missing.append(i)
            else:
                found.append(ev)
        return found, missing

    def for_service(self, service: str) -> list[Evidence]:
        return [e for e in self._items.values() if e.service == service]

    def render(self, ids: Iterable[str] | None = None) -> str:
        """Dạng gọn đưa vào prompt: mỗi dòng `[id] (source, service) text`."""
        items = self.all() if ids is None else self.resolve(ids)[0]
        return "\n".join(f"[{e.id}] ({e.source}, {e.service or '-'}) {e.text}" for e in items)
