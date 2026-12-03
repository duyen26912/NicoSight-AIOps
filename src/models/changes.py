"""Sổ thay đổi (G5-26.1, PRD E.3): deploy / đổi cấu hình / scale, bảng `change_events` (migration 009).

Nguồn:
- `k8s`: watcher của backend (`src/services/change_watcher.py`) thấy revision mới hoặc `spec.replicas` đổi trên
  Deployment trong namespace app;
- `hitl`: cùng thay đổi đó nhưng khớp một đề xuất HITL đã chạy (agent không được đổ lỗi cho chính hành động khắc phục);
- `cicd` / `manual`: hệ ngoài gửi qua `POST /api/v1/changes` (bearer token).

`summary` có thể đến từ bên ngoài (commit message, change-cause): là **dữ liệu**, không phải chỉ thị; luôn bị cắt độ
dài và bỏ ký tự điều khiển. Diff env chỉ ghi **tên** biến, không bao giờ ghi giá trị.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChangeSource = Literal["k8s", "cicd", "hitl", "manual"]
ChangeEventKind = Literal["image", "env", "resources", "replicas", "rollout", "other"]
# Nguồn ngoài chỉ được khai cicd / manual: k8s và hitl do backend tự ghi.
ExternalSource = Literal["cicd", "manual"]

MAX_SUMMARY = 500
MAX_FIELD = 200
SERVICE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩]")


def clean_text(text: str | None, limit: int) -> str:
    """Một dòng, không ký tự điều khiển / đổi hướng chữ, tối đa `limit` ký tự (… khi cắt)."""
    s = " ".join(_CONTROL.sub(" ", str(text or "")).split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


class ChangeEvent(BaseModel):
    """Một dòng của sổ thay đổi."""

    id: int | None = None
    at: datetime = Field(..., description="Lúc thay đổi xảy ra")
    source: ChangeSource
    service: str
    kind: ChangeEventKind
    actor: str | None = None
    summary: str = Field(default="", max_length=MAX_SUMMARY)
    ref: str | None = None
    revision: str | None = None
    dedup_key: str | None = Field(default=None, exclude=True)
    created_at: datetime | None = None


class ChangeEventIn(BaseModel):
    """Body của `POST /api/v1/changes` (nguồn ngoài K8s: CD, hệ khác)."""

    model_config = ConfigDict(extra="forbid")

    at: datetime | None = Field(default=None, description="Lúc thay đổi; bỏ trống = lúc nhận")
    source: ExternalSource = "cicd"
    service: str = Field(..., description="Tên service (chữ thường, số, . _ -; tối đa 63 ký tự)")
    kind: ChangeEventKind = "other"
    actor: str | None = Field(default=None, max_length=MAX_FIELD)
    summary: str = Field(default="", max_length=4000, description="Mô tả ngắn; bị cắt còn 500 ký tự")
    ref: str | None = Field(default=None, max_length=MAX_FIELD, description="Commit / URL pipeline; trùng ref = gửi lại")
    revision: str | None = Field(default=None, max_length=MAX_FIELD)

    @field_validator("service")
    @classmethod
    def _service(cls, v: str) -> str:
        v = v.strip().lower()
        if not SERVICE_RE.match(v):
            raise ValueError("service chỉ gồm chữ thường, số, . _ - (tối đa 63 ký tự)")
        return v

    @field_validator("at")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("at phải có múi giờ (ISO 8601, vd. 2026-12-04T10:00:00Z)")
        return v


class ChangeIngestResult(BaseModel):
    created: bool = Field(..., description="False khi trùng `ref` đã gửi trước đó (không ghi lại)")
    event: ChangeEvent | None = None
