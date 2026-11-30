"""Cấu hình lúc chạy trên trang Cài đặt (G4-23): URL công cụ giám sát cho deeplink của dashboard.

Logic ở `services/app_settings.py`. Đọc: mọi người đã đăng nhập. Sửa: chỉ Team Lead; `AppSettings.update_monitoring`
ghi audit `settings.monitoring.update` cho mọi kết quả của nó, còn request bị chặn trước service (401 chưa đăng nhập,
422 body / URL sai) do `audited_route` ghi (INV-3).

Lỗi: 401 UNAUTHENTICATED · 403 ROLE_FORBIDDEN (SRE sửa) · 422 VALIDATION_ERROR (URL không phải http(s), có user:pass,
có query / fragment, trường lạ) · 503 SETTINGS_UNAVAILABLE (DB không với tới).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from src.api.audited import audited_route
from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.models.auth import User
from src.models.settings import MonitoringSettings, MonitoringUrls
from src.services.app_settings import (
    ACTION_UPDATE_MONITORING,
    KEY_MONITORING,
    AppSettings,
    SettingsError,
    get_app_settings,
)

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    route_class=audited_route({"update_monitoring_settings": ACTION_UPDATE_MONITORING},
                              target=lambda _r: KEY_MONITORING),
)


async def _call(fn, *args):
    try:
        return await run_in_threadpool(fn, *args)
    except SettingsError as e:
        err = ApiError(e.status, e.code, e.message)
        err.audited = e.audited
        raise err from e


@router.get("/monitoring", response_model=MonitoringSettings, responses=error_responses(401, 503))
async def get_monitoring_settings(
    user: User = Depends(current_user), svc: AppSettings = Depends(get_app_settings)
) -> MonitoringSettings:
    """URL công cụ giám sát đang lưu (null = dashboard dùng `http://<hostname>:<NodePort>`) + NodePort mặc định."""
    return await _call(svc.monitoring)


@router.put("/monitoring", response_model=MonitoringSettings, responses=error_responses(401, 403, 422, 503))
async def update_monitoring_settings(
    body: MonitoringUrls, user: User = Depends(current_user), svc: AppSettings = Depends(get_app_settings)
) -> MonitoringSettings:
    """Chỉ Team Lead: thay cả bộ URL công cụ giám sát (trường null = mặc định). Có audit."""
    return await _call(svc.update_monitoring, body, user.username, user.role)
