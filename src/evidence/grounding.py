"""Grounding + confidence theo luật (US02-S0 contract; hiện thực ở US02-S5 Verifier).

Kiểm tra một `RunResult` so với `EvidenceLedger` và `ServiceGraph`:

- evidence_ids có trong sổ (grounded) hay bịa (dropped);
- evidence grounded phủ ≥ 2 nguồn tín hiệu (metrics / logs / traces), chỉ tính quan sát thật (`signal_source`, G6-17:
  không tính alert, điểm xếp hạng thống kê, gợi ý loại lỗi, quan sát bình thường);
- ID evidence của `ruled_out` cũng phải có trong sổ (G6-17): ID không có thật bị bỏ khỏi lý do loại trừ;
- mỗi cạnh của propagation path có trong topology (theo chiều lỗi lan: callee → caller,
  tức cạnh gọi `caller → callee` phải tồn tại);
- evidence nói về root cause có thời điểm nằm trong cửa sổ;
- tài liệu RAG agent trích (`references`) có trong kết quả tra cứu của chính lượt chạy (G4-08): ID không tra được
  (bịa, nhớ từ lần trước, chép từ log) bị bỏ. Citation không ảnh hưởng confidence: nó là tài liệu tham khảo,
  không phải bằng chứng của sự cố.

`decide_confidence` biến các báo cáo (1 hoặc 3 lần chạy) thành confidence + lý do
uncertain. Không LLM: luật nằm hết ở đây để test được.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field

from src.datasources.base import TimeWindow
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import ServiceGraph
from src.models.rca import (
    Confidence,
    DroppedEvidence,
    PathEdge,
    RunResult,
    UncertainReason,
    Verification,
    signal_source,
)


@dataclass
class GroundingReport:
    grounded_ids: list[str] = field(default_factory=list)
    dropped_ids: list[str] = field(default_factory=list)  # ID không có trong sổ (bịa) hoặc ngoài cửa sổ
    # G6-17: lý do bỏ từng ID (của kết luận lẫn ruled_out): "missing" = không có trong sổ, "out_of_window" = có thật
    # nhưng thời điểm nằm ngoài cửa sổ của incident.
    dropped_reasons: dict[str, str] = field(default_factory=dict)
    ruled_out_grounded_ids: list[str] = field(default_factory=list)  # ID của ruled_out có trong sổ (thứ tự trích)
    ruled_out_dropped_ids: list[str] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)  # nguồn tín hiệu của evidence grounded
    path_valid: bool = False
    bad_edges: list[tuple[str, str]] = field(default_factory=list)
    cited_refs: list[str] = field(default_factory=list)  # ID tài liệu RAG có trong kết quả tra cứu
    dropped_refs: list[str] = field(default_factory=list)  # ID tài liệu RAG không tra được trong lượt chạy

    @property
    def grounding_rate(self) -> float:
        total = len(self.grounded_ids) + len(self.dropped_ids)
        return 1.0 if total == 0 else len(self.grounded_ids) / total

    @property
    def ok(self) -> bool:
        """Đủ điều kiện kết luận: ≥ 2 nguồn và path khớp topology."""
        return len(self.sources) >= 2 and self.path_valid


def check_grounding(
    run: RunResult,
    ledger: EvidenceLedger,
    graph: ServiceGraph,
    window: TimeWindow | None = None,
    retrieved: Collection[str] | None = None,
) -> GroundingReport:
    """Kiểm một lần chạy so với sổ evidence và topology.

    Path `[root, a, b]` nghĩa là lỗi lan root → a → b, tức a gọi root, b gọi a: cần cạnh gọi
    (a, root) và (b, a). Path 1 phần tử hợp lệ khi root có trong topology hoặc có evidence riêng
    (service không có tracing vẫn có thể là root cause).

    `retrieved`: ID mọi tài liệu RAG mà lượt chạy đã tra được (`RetrievalLog.ids`). None = lượt chạy không tra
    (RAG tắt / không có kho): mọi `references` đều bị bỏ.
    """
    reasons: dict[str, str] = {}

    def resolve(ids: list[str]) -> tuple[list, list[str]]:
        found, missing = ledger.resolve(ids)
        reasons.update(dict.fromkeys(missing, "missing"))
        if window is not None:  # evidence có thời điểm ngoài cửa sổ không tính
            late = [e.id for e in found if e.observed_at is not None and not window.start <= e.observed_at <= window.end]
            reasons.update(dict.fromkeys(late, "out_of_window"))
            found = [e for e in found if e.id not in late]
        kept = {e.id for e in found}
        return found, [i for i in dict.fromkeys(ids) if i not in kept]

    found, dropped = resolve(run.evidence_ids)
    ruled_found, ruled_dropped = resolve([i for r in run.ruled_out for i in r.evidence_ids])
    report = GroundingReport(
        grounded_ids=[e.id for e in found], dropped_ids=dropped, dropped_reasons=reasons,
        ruled_out_grounded_ids=[e.id for e in ruled_found], ruled_out_dropped_ids=ruled_dropped,
    )
    # Chỉ tính nguồn của evidence nói về root cause / service trên đường lan truyền: không cho
    # "đủ 2 nguồn" bằng cách trích quan sát về một service không liên quan.
    involved = set(run.propagation_path) | ({run.root_cause} if run.root_cause else set())
    report.sources = {s for e in found if (e.service is None or e.service in involved)
                      and (s := signal_source(e.source, e.ref))}
    report.cited_refs, report.dropped_refs = check_citations(run.references, retrieved)
    path = run.propagation_path
    if run.root_cause is None or not path:
        return report
    for callee, caller in zip(path, path[1:], strict=False):
        if not graph.has_edge(caller, callee):
            report.bad_edges.append((caller, callee))
    root_known = run.root_cause in graph.nodes or any(e.service == run.root_cause for e in found)
    report.path_valid = not report.bad_edges and root_known
    return report


def to_verification(run: RunResult, report: GroundingReport) -> Verification:
    """Kết quả Verifier có cấu trúc để lưu vào `RCAResult.verification` (G6-17): chỉ chép lại điều report đã quyết,
    `rule_reason` tính bằng đúng luật của `decide_confidence` cho một lần chạy."""
    def dropped(ids: list[str], scope: str) -> list[DroppedEvidence]:
        return [DroppedEvidence(id=i, reason=report.dropped_reasons.get(i, "missing"), scope=scope) for i in ids]

    return Verification(
        grounded_ids=list(report.grounded_ids),
        ruled_out_grounded_ids=list(report.ruled_out_grounded_ids),
        dropped=dropped(report.dropped_ids, "conclusion") + dropped(report.ruled_out_dropped_ids, "ruled_out"),
        sources_counted=sorted(report.sources),
        path_checked=run.root_cause is not None and bool(run.propagation_path),
        path_valid=report.path_valid,
        bad_edges=[PathEdge(caller=c, callee=s) for c, s in report.bad_edges],
        dropped_refs=list(report.dropped_refs),
        rule_reason=_single(run, report)[1],
    )


def check_citations(references: list[str], retrieved: Collection[str] | None) -> tuple[list[str], list[str]]:
    """(giữ, bỏ) theo thứ tự trích, bỏ trùng. Giữ = ID có trong kết quả tra cứu của lượt chạy."""
    allowed = set(retrieved or ())
    kept: list[str] = []
    dropped: list[str] = []
    for ref in dict.fromkeys(r.strip() for r in references if isinstance(r, str) and r.strip()):
        (kept if ref in allowed else dropped).append(ref)
    return kept, dropped


def decide_confidence(
    runs: list[RunResult], reports: list[GroundingReport]
) -> tuple[Confidence, UncertainReason | None]:
    """Luật confidence.

    1 lần chạy: report.ok → "medium" (chưa có đồng thuận nên không cho "high").
    3 lần chạy (F11): top-1 trùng 3/3 và ok → "high"; 2/3 → "medium"; còn lại → uncertain/no_consensus.
    Không ok → uncertain kèm lý do (insufficient_sources / path_invalid).
    """
    if not runs or len(runs) != len(reports):
        return "uncertain", "error"
    if len(runs) == 1:
        return _single(runs[0], reports[0])

    verdicts = [_single(r, rep) for r, rep in zip(runs, reports, strict=True)]
    roots = [r.root_cause for r, (conf, _) in zip(runs, verdicts, strict=True) if conf != "uncertain"]
    if not roots:
        return "uncertain", verdicts[0][1]
    top = max(set(roots), key=roots.count)
    agree = roots.count(top)
    if agree == len(runs):
        return "high", None
    if agree * 3 >= len(runs) * 2:
        return "medium", None
    return "uncertain", "no_consensus"


def _single(run: RunResult, report: GroundingReport) -> tuple[Confidence, UncertainReason | None]:
    if run.root_cause is None or len(report.sources) < 2:
        return "uncertain", "insufficient_sources"
    if not report.path_valid:
        return "uncertain", "path_invalid"
    return "medium", None
