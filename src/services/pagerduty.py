"""Mock PagerDuty Events API v2: routing_key, event_action, dedup_key, payload.severity/source/summary (#10).

Phần NHẬN (US01-S5): kiểm tra đúng schema Events API v2 rồi chuẩn hóa về `Alert`,
đi qua cùng `IncidentService` với Alertmanager. Phần GỬI thông báo ra PagerDuty
thuộc US03.

Schema theo https://developer.pagerduty.com/docs/events-api-v2/trigger-events/ :
- `routing_key` (32 ký tự), `event_action` ∈ trigger | acknowledge | resolve
- `dedup_key` (≤255): tùy chọn khi trigger (thiếu thì sinh mới), bắt buộc khi
  acknowledge / resolve
- `payload` bắt buộc khi trigger: `summary` (≤1024), `source`, `severity`
  ∈ critical | error | warning | info; tùy chọn `timestamp`, `component`, `group`,
  `class`, `custom_details`
Phản hồi giống PagerDuty: 202 `{status: "success", message, dedup_key}`,
400 `{status: "invalid event", message, errors: [...]}`.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.models.incident import Alert, utcnow


class PagerDutyPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    summary: str = Field(..., min_length=1, max_length=1024)
    source: str = Field(..., min_length=1, max_length=255)
    severity: Literal["critical", "error", "warning", "info"]
    timestamp: datetime | None = None
    component: str | None = None
    group: str | None = None
    class_: str | None = Field(default=None, alias="class")
    custom_details: dict[str, Any] | None = None


class PagerDutyEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    routing_key: str = Field(..., min_length=32, max_length=32)
    event_action: Literal["trigger", "acknowledge", "resolve"]
    dedup_key: str | None = Field(default=None, min_length=1, max_length=255)
    payload: PagerDutyPayload | None = None
    client: str | None = None
    client_url: str | None = None

    @model_validator(mode="after")
    def _check_action_fields(self) -> PagerDutyEvent:
        if self.event_action == "trigger" and self.payload is None:
            raise ValueError("payload là bắt buộc khi event_action=trigger")
        if self.event_action in ("acknowledge", "resolve") and not self.dedup_key:
            raise ValueError(f"dedup_key là bắt buộc khi event_action={self.event_action}")
        return self


class InvalidPagerDutyEventError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def parse_event(body: Any, allowed_routing_keys: set[str] | None = None) -> PagerDutyEvent:
    """Validate payload thô; lỗi → InvalidPagerDutyEventError với danh sách lỗi kiểu PagerDuty."""
    if not isinstance(body, dict):
        raise InvalidPagerDutyEventError(["Event object phải là JSON object"])
    try:
        event = PagerDutyEvent.model_validate(body)
    except ValidationError as e:
        raise InvalidPagerDutyEventError(
            [f"{'.'.join(str(p) for p in err['loc']) or 'event'}: {err['msg']}" for err in e.errors()]
        ) from e
    if allowed_routing_keys and event.routing_key not in allowed_routing_keys:
        raise InvalidPagerDutyEventError(["routing_key: không khớp integration nào"])
    return event


_POD_SUFFIX = re.compile(r"-[a-z0-9]{8,10}-[a-z0-9]{5}$")


def normalize_service(value: str | None) -> str | None:
    """'boutique/checkoutservice', 'checkoutservice.boutique.svc', tên pod → 'checkoutservice'."""
    if not value:
        return None
    v = value.strip().lower().rsplit("/", 1)[-1].split(".", 1)[0].split(":", 1)[0]
    v = _POD_SUFFIX.sub("", v)
    return v or None


def _service_of(p: PagerDutyPayload) -> str | None:
    details = p.custom_details or {}
    for candidate in (details.get("service"), p.component, p.source):
        if isinstance(candidate, str) and (svc := normalize_service(candidate)):
            return svc
    return None


def _aware(ts: datetime | None) -> datetime | None:
    if ts is None:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def to_alert(event: PagerDutyEvent) -> Alert:
    """Chuẩn hóa về Alert. Với acknowledge / resolve chỉ dedup_key là quan trọng."""
    dedup_key = event.dedup_key or uuid4().hex
    p = event.payload
    if p is None:
        return Alert(source="pagerduty", dedup_key=dedup_key, name="pagerduty event", received_at=utcnow())
    labels = {k: v for k, v in {"component": p.component, "group": p.group, "class": p.class_, "pd_source": p.source}.items() if v}
    signal = (p.custom_details or {}).get("signal")
    return Alert(
        source="pagerduty",
        dedup_key=dedup_key,
        service=_service_of(p),
        name=p.class_ or p.summary[:80],
        severity=p.severity,
        signal=signal if isinstance(signal, str) else None,
        summary=p.summary,
        starts_at=_aware(p.timestamp) or utcnow(),
        labels=labels,
    )
