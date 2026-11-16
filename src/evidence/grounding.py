"""Grounding + confidence theo luật (US02-S0 contract; hiện thực ở US02-S5 Verifier).

Kiểm tra một `RunResult` so với `EvidenceLedger` và `ServiceGraph`:

- evidence_ids có trong sổ (grounded) hay bịa (dropped);
- evidence grounded phủ ≥ 2 nguồn tín hiệu (metrics / logs / traces);
- mỗi cạnh của propagation path có trong topology (theo chiều lỗi lan: callee → caller,
  tức cạnh gọi `caller → callee` phải tồn tại);
- evidence nói về root cause có thời điểm nằm trong cửa sổ.

`decide_confidence` biến các báo cáo (1 hoặc 3 lần chạy) thành confidence + lý do
uncertain. Không LLM: luật nằm hết ở đây để test được.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.datasources.base import TimeWindow
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import ServiceGraph
from src.models.rca import Confidence, RunResult, UncertainReason


@dataclass
class GroundingReport:
    grounded_ids: list[str] = field(default_factory=list)
    dropped_ids: list[str] = field(default_factory=list)  # ID không có trong sổ (bịa)
    sources: set[str] = field(default_factory=set)  # nguồn tín hiệu của evidence grounded
    path_valid: bool = False
    bad_edges: list[tuple[str, str]] = field(default_factory=list)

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
) -> GroundingReport:
    """Kiểm một lần chạy. Hiện thực ở US02-S5."""
    raise NotImplementedError("US02-S5: Verifier")


def decide_confidence(
    runs: list[RunResult], reports: list[GroundingReport]
) -> tuple[Confidence, UncertainReason | None]:
    """Luật confidence.

    1 lần chạy: report.ok → "medium" (chưa có đồng thuận nên không cho "high").
    3 lần chạy (F11): top-1 trùng 3/3 và ok → "high"; 2/3 → "medium"; còn lại → uncertain/no_consensus.
    Không ok → uncertain kèm lý do (insufficient_sources / path_invalid).
    Hiện thực ở US02-S5 (1 lần chạy) và US02-S7 (3 lần chạy).
    """
    raise NotImplementedError("US02-S5/S7: confidence theo luật")
