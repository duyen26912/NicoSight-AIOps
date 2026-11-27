"""Nút tạo sự cố, reset môi trường (MVP-09). Logic ở `services/chaos.py` (SA chaos-injector).

Mọi endpoint cần đăng nhập. App profile không bật chaos (G4-20, vd. `generic`): danh mục rỗng, tiêm trả
403 ACTION_NOT_ALLOWED. Lỗi: 409 CHAOS_ALREADY_RUNNING (đang có sự cố khác), 429 CHAOS_COOLDOWN
(< 5 phút từ lần trước của tài khoản này), 403 ROLE_FORBIDDEN (reset không phải Team Lead),
502 CHAOS_INJECT_FAILED (API server từ chối / lỗi mạng).

Audit: `ChaosService` ghi mọi kết quả của nó; request bị chặn trước service (401 chưa đăng nhập, 422 kịch bản
ngoài danh mục) do `audited_route` ghi (G3-22, INV-3 của tests/safety/SCENARIOS.md).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from src.api.audited import audited_route
from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.app_profile import get_profile
from src.models.auth import User
from src.models.chaos import CHAOS_SCENARIOS, ChaosRequest, ChaosRun, ChaosScenario, ChaosStatus
from src.services.chaos import ChaosError, ChaosService, get_chaos_service

router = APIRouter(
    prefix="/chaos",
    tags=["chaos"],
    route_class=audited_route({"inject": "chaos.inject", "reset": "chaos.reset"}, target=lambda _: None),
)


def _api_error(e: ChaosError) -> ApiError:
    err = ApiError(e.status, e.code, e.message)
    err.audited = True  # ChaosService đã ghi audit cho mọi ChaosError
    return err


@router.get("/scenarios", response_model=list[ChaosScenario], responses=error_responses(401))
def list_scenarios() -> list[ChaosScenario]:
    return list(CHAOS_SCENARIOS) if get_profile().chaos else []


@router.get("", response_model=ChaosStatus, responses=error_responses(401))
async def chaos_status(
    user: User = Depends(current_user), svc: ChaosService = Depends(get_chaos_service)
) -> ChaosStatus:
    """Sự cố đang chạy (nếu có) và `cooldown_until` của tài khoản đang đăng nhập."""
    return await run_in_threadpool(svc.status, user)


@router.post("", status_code=202, response_model=ChaosRun, responses=error_responses(401, 403, 409, 429, 502))
async def inject(
    body: ChaosRequest, user: User = Depends(current_user), svc: ChaosService = Depends(get_chaos_service)
) -> ChaosRun:
    """Tiêm 1 trong 7 kịch bản vào namespace boutique (chỉ app profile có chaos); tự xoá sau 10 phút."""
    try:
        return await run_in_threadpool(svc.inject, user, body.scenario)
    except ChaosError as e:
        raise _api_error(e) from e


@router.post("/reset", response_model=ChaosStatus, responses=error_responses(401, 403))
async def reset(user: User = Depends(current_user), svc: ChaosService = Depends(get_chaos_service)) -> ChaosStatus:
    """Chỉ Team Lead: xoá mọi sự cố Chaos Mesh trong boutique (kể cả sự cố tạo ngoài dashboard)."""
    try:
        return await run_in_threadpool(svc.reset, user)
    except ChaosError as e:
        raise _api_error(e) from e
