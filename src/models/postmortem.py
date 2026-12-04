"""Post-mortem của incident (G5-03, PRD F8, §8.3 `GET` · `PUT /incidents/{id}/postmortem`).

- Chỉ có cho incident đã kết thúc (`ENDED_STATUSES`); còn lại 409 `INCIDENT_NOT_ENDED`.
- Chưa ai lưu: `GET` trả bản nháp sinh bằng code (`services/postmortem.py`) từ timeline, RCA, đề xuất và audit của
  incident, `status="draft"`, `revision=0`. Đã lưu: trả revision mới nhất, `status="saved"`.
- 4 phần là Markdown. Dashboard render KHÔNG cho HTML thô: nội dung có thể chứa chữ lấy từ alert bên ngoài.
- `PUT` (chỉ SRE): gửi cả 4 phần + `base_revision` = `revision` đang xem. Có người lưu trước đó (lệch) → 409
  `POSTMORTEM_CONFLICT`, không ghi đè. Mỗi lần lưu là một revision mới (chỉ thêm) + audit `postmortem.save`.
- `memory` (G5-29.1, PRD v2.27): SRE xác nhận service gốc / loại lỗi / xử lý có hiệu quả không và chọn dùng post-mortem
  làm kinh nghiệm cho agent (memory live, `KnowledgeStore.postmortems`). Bản nháp điền sẵn từ RCA; revision lưu trước
  v2.27 hoặc không gửi khối này có `memory = None` (không dùng).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.rca import FaultType

PostMortemStatus = Literal["draft", "saved"]
ENDED_STATUSES: frozenset[str] = frozenset({"resolved", "failed", "rejected", "expired"})
MAX_SECTION_CHARS = 20_000
SECTION_TITLES: dict[str, str] = {
    "timeline": "Timeline",
    "root_cause": "Nguyên nhân gốc",
    "remediation": "Cách xử lý",
    "outcome": "Kết quả",
}


class PostMortemSections(BaseModel):
    """4 phần của post-mortem (PRD F8), mỗi phần là Markdown."""

    model_config = ConfigDict(extra="forbid")

    timeline: str = Field(..., max_length=MAX_SECTION_CHARS, description="Các mốc theo thời gian (UTC)")
    root_cause: str = Field(..., max_length=MAX_SECTION_CHARS, description="Root cause, loại lỗi, bằng chứng")
    remediation: str = Field(..., max_length=MAX_SECTION_CHARS, description="Đề xuất, ai gửi / duyệt, thực thi")
    outcome: str = Field(..., max_length=MAX_SECTION_CHARS, description="Trạng thái cuối, thời gian xử lý")


RemediationEffect = Literal["effective", "not_effective", "unknown"]
REMEDIATION_VI: dict[str, str] = {
    "effective": "có hiệu quả",
    "not_effective": "không hiệu quả",
    "unknown": "chưa rõ hiệu quả",
}


class PostMortemMemory(BaseModel):
    """Phần SRE xác nhận để agent dùng post-mortem làm kinh nghiệm (F9, PRD v2.27)."""

    model_config = ConfigDict(extra="forbid")

    use: bool = Field(..., strict=True,  # "yes" / 1 không được ép thành true
                      description="Dùng post-mortem này làm kinh nghiệm cho các lần chẩn đoán live sau")
    service: str | None = Field(
        None, max_length=63, pattern=r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$",
        description="Service gốc SRE xác nhận (tên Deployment); agent tra theo service này",
    )
    fault_type: FaultType | None = Field(None, description="Loại lỗi SRE xác nhận")
    remediation: RemediationEffect = Field("unknown", description="Cách xử lý đã làm có hiệu quả không")

    @model_validator(mode="after")
    def _service_when_used(self) -> PostMortemMemory:
        if self.use and not self.service:
            raise ValueError("Dùng làm kinh nghiệm thì phải xác nhận service gốc")
        return self


class PostMortemUpdate(BaseModel):
    """Body của `PUT /incidents/{id}/postmortem`."""

    model_config = ConfigDict(extra="forbid")

    sections: PostMortemSections
    base_revision: int = Field(..., ge=0, description="`revision` của bản đang sửa (0 = bản nháp chưa lưu)")
    memory: PostMortemMemory | None = Field(None, description="Thiếu = không dùng làm kinh nghiệm cho agent")


class PostMortem(BaseModel):
    """`GET` / `PUT /incidents/{id}/postmortem`."""

    incident_id: str
    status: PostMortemStatus
    revision: int = Field(..., ge=0, description="0 = bản nháp chưa lưu; mỗi lần lưu +1")
    sections: PostMortemSections
    markdown: str = Field(..., description="Cả bài ghép từ 4 phần (để copy / xuất file)")
    generated_at: datetime = Field(..., description="Lúc sinh bản nháp mà các revision dựa vào")
    saved_by: str | None = Field(default=None, description="SRE lưu revision này; null khi là bản nháp")
    saved_at: datetime | None = None
    memory: PostMortemMemory | None = Field(
        None, description="Bản nháp: gợi ý từ RCA; đã lưu: đúng như SRE lưu (null = không dùng làm kinh nghiệm)")


def render_markdown(incident_id: str, sections: PostMortemSections) -> str:
    parts = [f"# Post-mortem {incident_id}"]
    for key, title in SECTION_TITLES.items():
        body = getattr(sections, key).strip() or "_(trống)_"
        parts.append(f"## {title}\n\n{body}")
    return "\n\n".join(parts) + "\n"
