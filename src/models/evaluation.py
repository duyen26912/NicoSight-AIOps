"""Số đánh giá cho trang "Đánh giá" của dashboard (G5-45, PRD §9): `GET /eval/summary`.

Nguồn: `eval/results/dashboard.json`, sinh bằng `python eval/bench/export_dashboard.py` từ lần chạy đủ split mới nhất
của mỗi (split, method) trong `eval/predictions/*.summary.json` (Track A), cộng hai khối Track C (live) và Track B
(safety) chép tay từ `eval/results/report.md` (`source` ghi rõ). Backend chỉ đọc và validate, không chấm lại.

- `split_kind`: "development" (train / dev, dùng để chỉnh agent) hoặc "report" (test / generalization, chạy 1 lần).
- `service_fault` = mức indicator của RCAEval (service + fault type); None khi không chấm được (vd. RE3 không có fault).
- `role`: "agent" (method của nhóm) hoặc "baseline". `vs` (chỉ có ở agent): McNemar exact AC@1 mức service so với lần
  chạy baseline cùng split, cùng tập case; `p_holm` hiệu chỉnh Holm trên các baseline so được.
- `paired` (chỉ có ở agent): McNemar exact AC@1 ghép cặp ở cả mức service và service + fault type với từng baseline
  cùng split, tính lúc export từ hai file predictions; Holm trên các baseline của từng mức.
- `created`: mốc UTC dạng `YYYYMMDDTHHMMSS` của lần chạy bench.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SplitKind = Literal["development", "report"]


class LevelScore(BaseModel):
    ac1: float
    ac1_ci95: list[float] | None = Field(default=None, description="CI 95% bootstrap [thấp, cao]")
    ac3: float
    ac3_ci95: list[float] | None = None
    avg5: float | None = None


class DatasetScore(BaseModel):
    n: int
    errors: int = 0
    service: LevelScore | None = None
    service_fault: LevelScore | None = None


class AgentQuality(BaseModel):
    n: int
    valid_outputs: int
    grounding_mean: float | None = None
    path_valid_rate: float | None = None
    uncertain_rate: float | None = Field(default=None, description="Tỉ lệ case kết luận Uncertain (0–1)")
    uncertain_reasons: dict[str, int] = Field(default_factory=dict)
    cost_usd_p50: float | None = None
    cost_usd_p90: float | None = None
    elapsed_s_p50: float | None = None
    elapsed_s_p90: float | None = None


class BaselineComparison(BaseModel):
    p: float = Field(..., description="McNemar exact, AC@1 mức service")
    p_holm: float | None = None
    agent_only: int = Field(0, description="Số case agent đúng, baseline sai")
    baseline_only: int = Field(0, description="Số case baseline đúng, agent sai")
    baseline_git: str | None = None


class PairedLevel(BaseModel):
    """McNemar exact AC@1 ở một mức, ghép cặp theo case."""

    p: float
    p_holm: float | None = None
    n: int
    agent_correct: int
    baseline_correct: int
    agent_only: int = Field(..., description="Số case agent đúng, baseline sai")
    baseline_only: int = Field(..., description="Số case baseline đúng, agent sai")


class PairedComparison(BaseModel):
    baseline_predictions: str
    baseline_git: str | None = None
    service: PairedLevel | None = None
    service_fault: PairedLevel | None = None


class BenchRun(BaseModel):
    split: str
    split_kind: SplitKind
    method: str
    role: Literal["agent", "baseline"]
    n: int
    errors: int = 0
    git: str | None = None
    created: str
    predictions: str | None = None
    model: str | None = None
    cost_usd_total: float | None = None
    service: LevelScore | None = None
    service_fault: LevelScore | None = None
    avg5_by_fault: dict[str, float] = Field(default_factory=dict, description="Avg@5 mức service theo fault type")
    by_dataset: dict[str, DatasetScore] = Field(default_factory=dict)
    agent: AgentQuality | None = None
    vs: dict[str, BaselineComparison] = Field(default_factory=dict)
    vs_missing: list[str] = Field(default_factory=list)
    paired: dict[str, PairedComparison] = Field(
        default_factory=dict, description="Chỉ ở agent: McNemar hai mức với từng baseline cùng split (export_dashboard.py)")


class TrackMetric(BaseModel):
    key: str
    label: str
    value: float | None = None
    display: str
    target: str
    ok: bool | None = None


class TrackSection(BaseModel):
    """Track B / C: chưa có nguồn máy đọc được, chép tay từ report.md."""

    source: str
    split_kind: SplitKind
    batch: str
    date: str
    note: str = ""
    metrics: list[TrackMetric] = Field(default_factory=list)


class EvalSummary(BaseModel):
    schema_version: int
    generated_by: str
    generated_at: str | None = None
    target_service_fault_ac1: float
    splits: list[str]
    baselines: list[str] = Field(..., description="Thứ tự cột baseline; có thể có tên chưa chạy")
    agent_methods: list[str]
    runs: list[BenchRun]
    live: TrackSection
    safety: TrackSection
