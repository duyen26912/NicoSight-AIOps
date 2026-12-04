"""Contract trang Memory (G4-14, F9 / PRD v2.5 §8.3): xem kho tri thức RAG và thu hồi lý do reject.

    GET  /knowledge/summary                    KnowledgeSummary          SRE, Team Lead
    GET  /knowledge/rejections                 RejectionPage             SRE, Team Lead
    GET  /knowledge/runbooks                   list[RunbookSummary]      SRE, Team Lead
    GET  /knowledge/runbooks/{id}              RunbookDetail             SRE, Team Lead
    POST /knowledge/rejections/{id}/retract    RejectionMemoryItem       chỉ Team Lead, có audit
    GET  /knowledge/postmortems                PostMortemMemoryPage      SRE, Team Lead (G5-29.1, PRD v2.27)

Memory chỉ thêm: thu hồi không sửa / xoá lý do gốc mà thêm một dòng `rejection_retractions`; agent bỏ qua lý do
đã thu hồi. Giao diện ở G4-15, mở runbook từ citation ở G4-13.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.models.postmortem import RemediationEffect
from src.models.rca import KnowledgeSource

RejectionStatus = Literal["active", "retracted"]


class SourceStats(BaseModel):
    source: KnowledgeSource
    count: int = Field(..., description="Số bản ghi (runbook: số mục, mỗi mục là một chunk tra cứu)")
    with_vector: int = Field(..., description="Số bản ghi đã có embedding (tra theo vector); còn lại tra theo từ khoá")
    last_updated_at: datetime | None = Field(None, description="Lần ghi gần nhất (ingest, hoặc reject với nguồn rejection)")


class TrainBucket(BaseModel):
    """Số thẻ sự cố Train theo một cặp (bộ, loại lỗi); tab "Sự cố Train" của trang Memory tự cộng theo bộ / loại lỗi."""

    dataset: str = Field(..., description="Bộ dữ liệu Train của thẻ, vd. re1-ob, re2-ss ('unknown' nếu metadata thiếu)")
    fault: str = Field(..., description="Loại lỗi, vd. cpu, mem, delay, loss, disk, socket ('unknown' nếu thiếu)")
    count: int
    with_vector: int = Field(..., description="Số thẻ trong nhóm đã có embedding")


class KnowledgeSummary(BaseModel):
    sources: list[SourceStats]
    train_breakdown: list[TrainBucket] = Field(
        default_factory=list, description="Thẻ Train theo (bộ, loại lỗi), sắp theo bộ rồi loại lỗi; tổng = count của train_incident"
    )
    runbook_documents: int = Field(..., description="Số file runbook (mỗi file 5 mục)")
    rejections_active: int
    rejections_retracted: int
    embedding_models: list[str] = Field(default_factory=list, description="Model embedding đang có trong kho")
    last_ingest_at: datetime | None = Field(None, description="Lần ingest runbook / sự cố Train gần nhất")
    postmortems_saved: int = Field(0, description="Số incident có post-mortem đã lưu (G5-29.1)")
    postmortems_in_memory: int = Field(
        0, description="Số post-mortem agent đang dùng làm kinh nghiệm (revision mới nhất đánh dấu dùng)")


class Retraction(BaseModel):
    retracted_by: str
    retracted_at: datetime
    reason: str


class RejectionMemoryItem(BaseModel):
    """Một lý do reject trong memory, kèm proposal / incident gốc và mức agent đã dùng nó."""

    id: str = Field(..., description="ID citation, vd. rej-p_1a2b3c4d")
    title: str
    content: str = Field(..., description="Đúng đoạn agent đọc khi tra memory")
    reason: str = Field(..., description="Lý do Team Lead ghi khi từ chối")
    action: str | None = None
    target: str | None = None
    replicas: int | None = None
    service: str | None = Field(None, description="Service dùng để tra lại (root cause đã kết luận, không thì target)")
    root_cause: str | None = None
    fault_type: str | None = None
    incident_id: str | None = None
    proposal_id: str | None = None
    rejected_by: str | None = None
    requester: str | None = None
    rejected_at: datetime | None = None
    status: RejectionStatus
    retraction: Retraction | None = None
    cited_count: int = Field(0, description="Số incident có RCA đang lưu trích lý do này (citation nguồn rejection)")
    last_cited_at: datetime | None = None
    last_cited_incident_id: str | None = None


class RejectionPage(BaseModel):
    items: list[RejectionMemoryItem]
    total: int = Field(..., description="Tổng số bản ghi khớp bộ lọc (trước phân trang)")
    limit: int
    offset: int


class RetractRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=1000, description="Bắt buộc: vì sao lý do reject không còn đúng")


class PostMortemMemoryItem(BaseModel):
    """Revision mới nhất của post-mortem một incident và việc agent có dùng nó làm kinh nghiệm không (G5-29.1)."""

    id: str = Field(..., description="ID citation, vd. pm-inc-9a0b1c2d3e")
    incident_id: str
    revision: int
    in_memory: bool = Field(..., description="Agent đang dùng (memory.use của revision mới nhất)")
    service: str | None = Field(None, description="Service gốc SRE xác nhận")
    fault_type: str | None = None
    remediation: RemediationEffect | None = Field(None, description="Cách xử lý có hiệu quả không; null = chưa xác nhận")
    content: str = Field(..., description="Đúng đoạn agent đọc (nguyên nhân / cách xử lý / kết quả, đã cắt)")
    saved_by: str
    saved_at: datetime
    incident_status: str | None = None
    cited_count: int = Field(0, description="Số incident có RCA đang lưu trích post-mortem này (citation nguồn postmortem)")
    last_cited_at: datetime | None = None
    last_cited_incident_id: str | None = None


class PostMortemMemoryPage(BaseModel):
    items: list[PostMortemMemoryItem]
    total: int = Field(..., description="Tổng số bản ghi khớp bộ lọc (trước phân trang)")
    limit: int
    offset: int


class RunbookSectionRef(BaseModel):
    id: str = Field(..., description="ID citation của mục, vd. rb-02-memory-oom#phan-biet")
    section: str = Field(..., description="vd. phan-biet")
    heading: str = Field(..., description="vd. Phân biệt với lỗi giống")


class RunbookSummary(BaseModel):
    id: str = Field(..., description="vd. rb-02-memory-oom")
    title: str
    source: str = Field(..., description="Đường dẫn file trong repo, vd. knowledge/runbooks/rb-02-memory-oom.md")
    fault_type: list[str] = Field(default_factory=list)
    signals: list[str] = Field(default_factory=list)
    allowed_actions: list[str] = Field(default_factory=list)
    sections: list[RunbookSectionRef]
    with_vector: bool = Field(..., description="Mọi mục đã có embedding")
    updated_at: datetime | None = None


class RunbookSection(RunbookSectionRef):
    body: str = Field(..., description="Nội dung markdown của mục (không gồm dòng tiêu đề ##)")


class RunbookDetail(RunbookSummary):
    intro: str = Field("", description="Đoạn mở đầu dưới tiêu đề #")
    sections: list[RunbookSection]  # type: ignore[assignment]
    markdown: str = Field(..., description="Toàn văn dựng lại từ các mục, để hiển thị")
