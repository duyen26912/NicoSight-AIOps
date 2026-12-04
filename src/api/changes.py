"""Sổ thay đổi (G5-26.1, PRD E.3, §8.3).

- `POST /changes`: webhook cho nguồn ngoài K8s (CD, hệ khác). `Authorization: Bearer <CHANGES_WEBHOOK_TOKEN>`
  (token riêng). Thiếu / sai token → 401 + audit `change.webhook` blocked; body sai → 422 + audit blocked; ghi được
  → 201 + audit ok; trùng `ref` đã gửi → 200 `created: false` (không ghi lại, vẫn audit). `source` chỉ nhận `cicd` /
  `manual` (`k8s`, `hitl` do backend tự ghi). `summary` là dữ liệu không tin cậy: bỏ ký tự điều khiển, cắt 500 ký tự.
- `GET /changes?service=&from=&to=&limit=`: SRE / Team Lead đọc sổ, mới nhất trước (mặc định 24 giờ gần nhất).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.api.audited import audited_route
from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.api.webhook_auth import check_bearer
from src.config import get_settings
from src.hitl.audit import get_audit_log
from src.models.changes import ChangeEvent, ChangeEventIn, ChangeIngestResult
from src.services.change_log import MAX_LIST, from_external, get_change_store

DEFAULT_LOOKBACK = timedelta(hours=24)
MAX_RANGE = timedelta(days=31)


def require_changes_token(request: Request) -> None:
    check_bearer(request, get_settings().changes_webhook_token, action="change.webhook", target="changes",
                 setting="CHANGES_WEBHOOK_TOKEN")


# 422 (body sai schema) bị chặn trước khi tới hàm route: `audited_route` ghi 1 bản ghi blocked. 401 do `check_bearer`
# tự ghi và đánh dấu `audited`, route class không ghi lần nữa: mỗi request đúng 1 bản ghi (INV-3).
router = APIRouter(prefix="/changes", tags=["changes"],
                   route_class=audited_route({"receive_change": "change.webhook"}, target=lambda _r: "changes"))


@router.post("", status_code=201, response_model=ChangeIngestResult, responses=error_responses(401, 422),
             dependencies=[Depends(require_changes_token)])
async def receive_change(body: ChangeEventIn) -> JSONResponse:
    event = from_external(body, datetime.now(UTC))
    stored = await run_in_threadpool(get_change_store().add, event)
    created = stored is not None
    get_audit_log().append(
        body.actor or body.source, "change.webhook", f"service/{event.service}", "ok",
        {"source": event.source, "kind": event.kind, "ref": event.ref, "created": created,
         "id": stored.id if stored else None},
    )
    result = ChangeIngestResult(created=created, event=stored)
    return JSONResponse(status_code=201 if created else 200, content=result.model_dump(mode="json"))


@router.get("", response_model=list[ChangeEvent], responses=error_responses(401, 422),
            dependencies=[Depends(current_user)])
def list_changes(
    service: str | None = Query(default=None, max_length=63),
    start: datetime | None = Query(default=None, alias="from", description="ISO 8601; mặc định to − 24 giờ"),
    end: datetime | None = Query(default=None, alias="to", description="ISO 8601; mặc định bây giờ"),
    limit: int = Query(default=200, ge=1, le=MAX_LIST),
) -> list[ChangeEvent]:
    end = _aware(end) or datetime.now(UTC)
    start = _aware(start) or end - DEFAULT_LOOKBACK
    if start > end or end - start > MAX_RANGE:
        raise ApiError(422, "VALIDATION_ERROR", "Khoảng from–to phải hợp lệ và không quá 31 ngày")
    return get_change_store().list(start, end, [service] if service else None, limit)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
