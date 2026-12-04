"""Thay đổi trong kết luận RCA (G5-26.2): mỗi thay đổi `c-…` trong sổ evidence liên quan thế nào tới kết luận.

Code phân loại, không LLM, không ảnh hưởng xếp hạng hay confidence (change event chỉ là bằng chứng, không vào RRF):
- `remediation`: hành động khắc phục qua HITL (`source=hitl`): không bao giờ là nguyên nhân;
- `root_cause` / `propagation_path`: thay đổi trên root cause / service trên đường lan truyền (chỉ khi đã kết luận);
- `suspect`: trên nghi phạm top-5 hoặc service agent đã loại (`ruled_out`) nhưng không phải gốc;
- `not_involved`: service không dính tới kết luận: giả thuyết "do thay đổi này" đã bị loại.
Thứ tự: liên quan nhất trước, rồi mới nhất trước.
"""

from __future__ import annotations

from src.evidence.ledger import EvidenceLedger
from src.models.rca import ChangeNote, RunResult, Suspect

_ORDER = {"root_cause": 0, "propagation_path": 1, "suspect": 2, "not_involved": 3, "remediation": 4}


def classify_changes(ledger: EvidenceLedger, run: RunResult | None, top5: list[Suspect],
                     concluded: bool) -> list[ChangeNote]:
    root = run.root_cause if run is not None and concluded else None
    path = set(run.propagation_path) if run is not None and concluded else set()
    cited = set(run.evidence_ids) if run is not None else set()
    if run is not None:
        cited |= {i for r in run.ruled_out for i in r.evidence_ids}
    suspects = {s.service for s in top5} | ({r.service for r in run.ruled_out} if run is not None else set())
    notes = []
    for e in ledger.all():
        if e.source != "changes":
            continue
        if e.ref.get("source") == "hitl":
            relation = "remediation"
        elif root is not None and e.service == root:
            relation = "root_cause"
        elif e.service in path:
            relation = "propagation_path"
        elif e.service in suspects:
            relation = "suspect"
        else:
            relation = "not_involved"
        notes.append(ChangeNote(evidence_id=e.id, service=e.service, at=e.observed_at, text=e.text,
                                source=e.ref.get("source"), relation=relation, cited=e.id in cited))
    notes.sort(key=lambda n: (_ORDER[n.relation], -(n.at.timestamp() if n.at else 0)))
    return notes
