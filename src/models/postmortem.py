"""Post-mortem của incident (G5-03, PRD F8, §8.3 `GET` · `PUT /incidents/{id}/postmortem`).

- Chỉ có cho incident đã kết thúc (`ENDED_STATUSES`); còn lại 409 `INCIDENT_NOT_ENDED`.
- Chưa ai lưu: `GET` trả bản nháp sinh bằng code (`services/postmortem.py`) từ timeline, RCA, đề xuất và audit của
  incident, `status="draft"`, `revision=0`. Đã lưu: trả revision mới nhất, `status="saved"`.
- 4 phần là Markdown. Dashboard render KHÔNG cho HTML thô: nội dung có thể chứa chữ lấy từ alert bên ngoài.
- `PUT` (chỉ SRE): gửi cả 4 phần + `base_revision` = `revision` đang xem. Có người lưu trước đó (lệch) → 409
  `POSTMORTEM_CONFLICT`, không ghi đè. Mỗi lần lưu là một revision mới (chỉ thêm) + audit `postmortem.save`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class PostMortemUpdate(BaseModel):
    """Body của `PUT /incidents/{id}/postmortem`."""

    model_config = ConfigDict(extra="forbid")

    sections: PostMortemSections
    base_revision: int = Field(..., ge=0, description="`revision` của bản đang sửa (0 = bản nháp chưa lưu)")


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


def render_markdown(incident_id: str, sections: PostMortemSections) -> str:
    parts = [f"# Post-mortem {incident_id}"]
    for key, title in SECTION_TITLES.items():
        body = getattr(sections, key).strip() or "_(trống)_"
        parts.append(f"## {title}\n\n{body}")
    return "\n\n".join(parts) + "\n"
