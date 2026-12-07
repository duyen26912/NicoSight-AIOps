"""Contract đầu ra của chẩn đoán (US02-S0, C1).

Ba lớp dữ liệu, đi theo thứ tự trong Hình 5 của PRD:

1. `Suspect`  — top-5 do tầng thống kê (`evidence/ranking.py`) trả, không LLM.
2. `RunResult` — kết quả MỘT lần điều tra của agent. Đây cũng là schema LLM phải
   trả (structured output). Agent chỉ trích ID evidence (`evidence_ids`), không tự
   viết nội dung evidence: nội dung thật nằm trong `EvidenceLedger`.
3. `RCAResult` — kết quả cuối sau Verifier (+ self-consistency khi bật). API,
   dashboard và bench chỉ đọc lớp này. Khớp khối `rca` của `GET /incidents/{id}`
   (PRD §8.3).

Confidence luôn tính bằng luật trong code (Verifier / consensus), không bao giờ lấy
từ LLM: vì vậy `RunResult` không có trường confidence.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.models.proposal import ProposalAction, check_params

# 6 loại của RCAEval RE1/RE2 + pod_failure (chỉ có ở Live) + code (RE3, chỉ chấm service).
FaultType = Literal["cpu", "mem", "disk", "delay", "loss", "socket", "pod_failure", "code"]

EvidenceSource = Literal["metrics", "logs", "traces", "topology", "changes"]

# Nguồn được tính cho luật "≥ 2 nguồn". topology không tính: nó là khung để kiểm
# path, không phải dấu hiệu bất thường của service. changes (G5-26.2, sổ thay đổi: deploy / đổi cấu hình / scale) cũng
# không tính: "vừa có thay đổi" là manh mối, không phải dấu hiệu service đang hỏng.
SIGNAL_SOURCES: frozenset[str] = frozenset({"metrics", "logs", "traces"})

# G6-17: evidence mang nguồn metrics nhưng không phải quan sát độc lập của agent, nên không tính vào luật ≥ 2 nguồn:
# - `alert`: chính alert đã mở incident (điều cần giải thích, không phải bằng chứng cho lời giải thích);
# - `rank_suspects`: điểm của tầng thống kê (trích nó để có "nguồn metrics" là lập luận vòng tròn);
# - `fault_hint`: gợi ý loại lỗi suy ra từ metric, không phải quan sát.
NON_OBSERVATION_TOOLS: frozenset[str] = frozenset({"alert", "rank_suspects", "fault_hint"})


def signal_source(source: str, ref: dict | None) -> str | None:
    """Nguồn tín hiệu mà một evidence được tính cho luật ≥ 2 nguồn; None = không tính.

    Không tính: nguồn ngoài SIGNAL_SOURCES, tool trong NON_OBSERVATION_TOOLS, và quan sát "bình thường"
    (`ref.normal`: không thấy log lỗi, pod không có sự kiện, metric không bất thường): chúng loại trừ giả thuyết,
    không ủng hộ root cause.
    """
    ref = ref or {}
    if source not in SIGNAL_SOURCES or ref.get("tool") in NON_OBSERVATION_TOOLS or ref.get("normal"):
        return None
    return source

Confidence = Literal["high", "medium", "uncertain"]

UncertainReason = Literal[
    "insufficient_sources",  # không đủ evidence grounded từ ≥ 2 nguồn
    "path_invalid",  # propagation path có cạnh không nằm trong topology
    "no_consensus",  # self-consistency: top-1 không trùng ≥ 2/3
    "budget_exceeded",  # vượt hard cap chi phí (1 USD)
    "timeout",  # vượt giới hạn thời gian / số vòng
    "no_suspects",  # tầng thống kê không thấy bất thường
    "error",  # lỗi kỹ thuật (LLM, datasource...)
    "not_implemented",  # stub S0, chưa có agent thật
]

DiagnoseMode = Literal["live", "replay"]


def utcnow() -> datetime:
    return datetime.now(UTC)


class Evidence(BaseModel):
    """Một quan sát có thật, do tool chỉ đọc sinh ra và `EvidenceLedger` cấp ID.

    ID có tiền tố theo nguồn: `m-` metrics, `l-` logs, `t-` traces, `g-` topology, `c-` changes (G5-26.2).
    """

    id: str = Field(..., pattern=r"^[mltgc]-\d+$")
    source: EvidenceSource
    service: str | None = Field(default=None, description="Service mà quan sát nói tới")
    text: str = Field(..., min_length=1, max_length=500, description="Mô tả ngắn, đọc được")
    observed_at: datetime | None = Field(default=None, description="Thời điểm của dấu hiệu (nếu có)")
    ref: dict = Field(
        default_factory=dict,
        description="Truy ngược dữ liệu gốc: tool, tham số, query/trace_id/pod... (để kiểm tra lại)",
    )


KnowledgeSource = Literal["runbook", "train_incident", "rejection", "postmortem"]


class Citation(BaseModel):
    """Một tài liệu RAG (F9) mà kết luận dựa vào, đã được Verifier xác nhận là có trong kết quả tra cứu của chính
    lượt chẩn đoán này (G4-08). Không phải bằng chứng của sự cố: runbook, sự cố tập Train, lý do reject cũ,
    post-mortem SRE đã lưu (G5-29.1).

    Dashboard (G4-13) hiện `title` + `excerpt`, link theo `source` / `ref`.
    """

    source: KnowledgeSource = Field(..., description="Kho: runbook | train_incident | rejection | postmortem (memory live, G5-29.1)")
    ref: str = Field(..., min_length=1, description="ID tài liệu, vd. rb-02-memory-oom#phan-biet, re1-ob-0001")
    title: str = Field(default="", max_length=300)
    excerpt: str = Field(default="", max_length=600, description="Đoạn trích đúng như kết quả tra cứu (đã cắt)")
    location: str = Field(default="", description="Đường dẫn / tham chiếu gốc, vd. knowledge/runbooks/rb-02-memory-oom.md")
    score: float | None = Field(default=None, description="Độ tương đồng lúc tra (cosine hoặc ts_rank)")


class Suspect(BaseModel):
    """Một nghi phạm trong top-5 của tầng thống kê."""

    service: str
    score: float = Field(..., ge=0.0, description="Điểm tầng thống kê (hiện là BARO, không giới hạn trên; sau này gộp RRF), càng cao càng đáng nghi")
    rank: int = Field(..., ge=1)
    first_anomaly_at: datetime | None = None
    per_method: dict[str, float] = Field(
        default_factory=dict, description="Điểm/hạng theo từng phương pháp: baro, nsigma, pagerank..."
    )


ChangeRelation = Literal[
    "root_cause",  # thay đổi trên chính root cause
    "propagation_path",  # trên một service của đường lan truyền
    "suspect",  # trên một nghi phạm top-5 không được kết luận là gốc
    "not_involved",  # trên service không liên quan tới kết luận: giả thuyết "do thay đổi này" đã loại
    "remediation",  # hành động khắc phục qua HITL: không bao giờ là nguyên nhân
]


class ChangeNote(BaseModel):
    """Một thay đổi (sổ `change_events`, G5-26.1) trong cửa sổ chẩn đoán và quan hệ của nó với kết luận (G5-26.2).

    Code phân loại (`evidence/changes.py`), không do LLM khai. Chỉ live có (replay không có sổ thay đổi).
    """

    evidence_id: str = Field(..., pattern=r"^c-\d+$")
    service: str | None = None
    at: datetime | None = None
    text: str = Field(default="", max_length=500)
    source: str | None = Field(default=None, description="k8s | cicd | hitl | manual")
    relation: ChangeRelation
    cited: bool = Field(default=False, description="Agent đã trích thay đổi này làm bằng chứng")


class RuledOut(BaseModel):
    service: str
    reason: str = Field(..., min_length=1, max_length=300)
    evidence_ids: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    """Hành động khắc phục agent gợi ý. Chỉ là gợi ý: pipeline (MVP-04) biến nó thành Proposal `draft`,
    policy trong `src/hitl/` kiểm lại allowlist, người duyệt quyết định. Không bao giờ tự thực thi."""

    action: ProposalAction
    target: str = Field(..., min_length=1, description="Deployment trong namespace của app")
    replicas: int | None = Field(default=None, description="Chỉ với scale, 1–3")
    rationale: str = Field(default="", max_length=500)
    expected_revision: int | None = Field(
        default=None, description="Chỉ rollout_undo, CODE điền (không phải LLM): revision của thay đổi được trích; "
        "Deployment không còn ở revision này thì đề xuất không gửi duyệt được (G5-28)")
    change_evidence_id: str | None = Field(
        default=None, description="Chỉ rollout_undo, CODE điền (G6-17): ID thay đổi c-N làm căn cứ, để người duyệt "
        "thấy undo này hoàn tác thay đổi nào")

    @model_validator(mode="after")
    def _replicas_match_action(self) -> Recommendation:
        check_params(self.action, self.replicas)
        return self


NoActionReason = Literal[
    "no_safe_action",  # không hành động nào trong allowlist sửa được gốc (mặc định khi code tự điền)
    "network_path",  # lỗi trên đường mạng (delay / loss / partition): restart / scale / xoá pod không sửa được
    "external_dependency",  # gốc nằm ở dependency ngoài phạm vi thao tác (datastore, dịch vụ ngoài, hạ tầng)
    "protected_target",  # hành động hợp lý nhưng target bị app profile cấm (vd restart redis-cart mất giỏ hàng)
    "policy_blocked",  # agent gợi ý nhưng policy (`src/hitl/`) chặn khi tạo đề xuất
    "rejected_before",  # hành động này từng bị Team Lead từ chối với lý do vẫn còn đúng
]


class NoAction(BaseModel):
    """Agent kết luận được nguyên nhân nhưng KHÔNG có thao tác an toàn trong allowlist (G5-19).

    Không phải một Proposal: không qua policy / executor, không thực thi gì. Chỉ để SRE biết vì sao không có
    đề xuất, nên làm gì tiếp và giao cho ai. `source="system"` khi code điền (gợi ý bị lọc, policy chặn, LLM
    bỏ trống), `"agent"` khi LLM tự nêu.
    """

    reason: NoActionReason
    explanation: str = Field(..., min_length=1, max_length=500)
    suggested_steps: list[str] = Field(
        default_factory=list, max_length=5, description="Bước cho người làm (điều tra / chuyển team), không thực thi"
    )
    handoff: str | None = Field(default=None, max_length=100, description="Team nên nhận, vd 'team platform / network'")
    source: Literal["agent", "system"] = "agent"

    @model_validator(mode="after")
    def _steps_short(self) -> NoAction:
        if any(not s.strip() or len(s) > 200 for s in self.suggested_steps):
            raise ValueError("mỗi bước trong suggested_steps phải có nội dung và ≤ 200 ký tự")
        return self


# ---------------- Kết quả Verifier (G6-17, chủ đề B) ----------------
# Chỉ lưu lại điều Verifier (src/evidence/grounding.py) đã quyết, để UI cho thấy vì sao giữ / bỏ; không đổi quyết định.

DropReason = Literal["missing", "out_of_window"]


class DroppedEvidence(BaseModel):
    id: str
    reason: DropReason = Field(..., description="missing = không có trong sổ (bịa); out_of_window = có thật nhưng "
                                                "thời điểm ngoài cửa sổ của incident")
    scope: Literal["conclusion", "ruled_out"] = Field(
        ..., description="ID agent trích cho kết luận (evidence_ids) hay cho lý do loại trừ (ruled_out)"
    )


class PathEdge(BaseModel):
    """Cạnh gọi `caller → callee` mà propagation path cần (lỗi lan ngược chiều: callee → caller)."""

    caller: str
    callee: str


class Verification(BaseModel):
    grounded_ids: list[str] = Field(default_factory=list, description="ID của kết luận có trong sổ và trong cửa sổ")
    ruled_out_grounded_ids: list[str] = Field(default_factory=list)
    dropped: list[DroppedEvidence] = Field(default_factory=list)
    sources_counted: list[str] = Field(
        default_factory=list,
        description="Nguồn tín hiệu được tính cho luật ≥ 2 nguồn (signal_source của evidence grounded nói về root "
        "cause / service trên path)",
    )
    sources_required: int = Field(default=2, ge=1)
    path_checked: bool = Field(default=False, description="False khi không có root_cause / path: path không được kiểm")
    path_valid: bool = False
    bad_edges: list[PathEdge] = Field(default_factory=list, description="Cạnh gọi không có trong topology")
    dropped_refs: list[str] = Field(default_factory=list, description="Tài liệu RAG trích mà lượt chạy không tra ra")
    rule_reason: UncertainReason | None = Field(
        default=None,
        description="Kết quả luật nguồn / path của Verifier (insufficient_sources | path_invalid); None = đạt. "
        "Có thể khác `uncertain_reason` khi lý do khác chen vào (budget_exceeded, not_implemented)",
    )


class RunResult(BaseModel):
    """Kết quả một lần điều tra của agent — schema structured output của LLM.

    `ranking` là thứ tự service agent tin là root cause (dùng cho AC@k và Borda).
    `root_cause` = None nghĩa là agent tự nhận không kết luận được.
    """

    ranking: list[str] = Field(default_factory=list, max_length=10)
    root_cause: str | None = None
    fault_type: FaultType | None = None
    propagation_path: list[str] = Field(
        default_factory=list, description="Từ root cause đi ra phía caller, ví dụ [payment, checkout, frontend]"
    )
    evidence_ids: list[str] = Field(default_factory=list)
    ruled_out: list[RuledOut] = Field(default_factory=list)
    summary: str = Field(default="", max_length=2000, description="Giải thích ngắn cho SRE")
    references: list[str] = Field(
        default_factory=list, max_length=20,
        description="ID tài liệu RAG agent dựa vào (F9). Chỉ được trích ID có trong kết quả tra cứu; Verifier bỏ ID khác",
    )
    recommendation: Recommendation | None = None
    no_action: NoAction | None = Field(
        default=None, description="Thay cho recommendation khi không có thao tác an toàn; không bao giờ có cả hai"
    )
    cost_usd: float = Field(default=0.0, ge=0.0)
    tokens: int = Field(default=0, ge=0)
    iterations: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _root_cause_heads_ranking_and_path(self) -> RunResult:
        if self.root_cause is None:
            return self
        if self.ranking and self.ranking[0] != self.root_cause:
            raise ValueError("ranking[0] phải là root_cause")
        if self.propagation_path and self.propagation_path[0] != self.root_cause:
            raise ValueError("propagation_path phải bắt đầu từ root_cause")
        return self


class RCAResult(BaseModel):
    """Kết quả chẩn đoán cuối cùng cho một incident (live) hoặc một case (replay)."""

    incident_id: str = Field(..., description="Live: id incident; Replay: id case (đề mù)")
    mode: DiagnoseMode
    root_cause: str | None = None
    fault_type: FaultType | None = None
    confidence: Confidence = "uncertain"
    uncertain_reason: UncertainReason | None = None
    top5: list[Suspect] = Field(default_factory=list, max_length=5)
    ranking: list[str] = Field(default_factory=list, description="Xếp hạng cuối (sau Borda nếu ×3), dùng chấm AC@k")
    evidence: list[Evidence] = Field(default_factory=list, description="Chỉ evidence đã qua grounding")
    propagation_path: list[str] = Field(default_factory=list)
    ruled_out: list[RuledOut] = Field(default_factory=list)
    summary: str = ""
    references: list[str] = Field(default_factory=list, description="ID của `citations` (giữ cho tương thích)")
    citations: list[Citation] = Field(
        default_factory=list, description="Tài liệu RAG đã qua Verifier: chỉ những gì lượt chạy thật sự tra được"
    )
    recommendation: Recommendation | None = Field(
        default=None, description="Gợi ý khắc phục đã qua kiểm tra code; luôn None khi uncertain"
    )
    no_action: NoAction | None = Field(
        default=None,
        description="Kết luận chắc nhưng không có thao tác an toàn (G5-19): lý do + bước cho người; luôn None khi "
        "uncertain, không bao giờ cùng recommendation. RCA lưu trước G5-19 không có trường này",
    )
    changes: list[ChangeNote] = Field(
        default_factory=list,
        description="Thay đổi trong cửa sổ (G5-26.2): liên quan tới kết luận hay đã loại; rỗng khi replay / không có sổ",
    )
    runs: list[RunResult] = Field(default_factory=list, description="1 bản, hoặc 3 bản khi bật self-consistency")
    verification: Verification | None = Field(
        default=None,
        description="Kết quả Verifier của runs[0] (G6-17). None: RCA lưu trước G6-17, hoặc chẩn đoán dừng trước "
        "Verifier (timeout / lỗi / không có nghi phạm)",
    )
    cost_usd: float = Field(default=0.0, ge=0.0, description="Tổng chi phí LLM mọi lần chạy")
    elapsed_s: float = Field(default=0.0, ge=0.0)
    model: str = Field(default="mock", description="Model ID thật đã dùng (ghi vào file kết quả bench)")
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    trace_id: str | None = Field(default=None, description="Trace Langfuse của lần chẩn đoán (G3-14); None khi tắt")
    trace_url: str | None = Field(default=None, description="Link sang trace trên Langfuse, dashboard hiện ở trang incident")

    @model_validator(mode="after")
    def _confidence_rules(self) -> RCAResult:
        if self.confidence == "uncertain":
            if self.uncertain_reason is None:
                raise ValueError("confidence='uncertain' phải kèm uncertain_reason")
            if self.recommendation is not None:
                raise ValueError("uncertain thì không được đề xuất khắc phục (giao SRE)")
            if self.no_action is not None:
                raise ValueError("uncertain thì không có no_action (chưa kết luận được nguyên nhân)")
        else:
            if self.recommendation is not None and self.no_action is not None:
                raise ValueError("không được có cả recommendation và no_action")
            if self.root_cause is None:
                raise ValueError("confidence high/medium đòi hỏi root_cause")
            if self.uncertain_reason is not None:
                raise ValueError("uncertain_reason chỉ dùng khi confidence='uncertain'")
            # Kiểm lỏng theo `source` (không dùng signal_source): RCAResult cũ trong DB (trước G6-17) phải nạp lại được.
            # Luật chặt nằm ở Verifier (src/evidence/grounding.py).
            sources = {e.source for e in self.evidence} & SIGNAL_SOURCES
            if len(sources) < 2:
                raise ValueError("kết luận high/medium cần evidence từ ≥ 2 nguồn (metrics/logs/traces)")
            if not self.propagation_path:
                raise ValueError("kết luận high/medium cần propagation_path")
        return self

    @property
    def is_uncertain(self) -> bool:
        return self.confidence == "uncertain"
