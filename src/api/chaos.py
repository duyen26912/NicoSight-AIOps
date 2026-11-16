"""Nút tạo sự cố, reset môi trường (contract MVP-02; hiện thực MVP-09).

`GET /chaos/scenarios` đã chạy (danh mục cố định trong `models/chaos.py`).
Lỗi chốt: 409 CHAOS_ALREADY_RUNNING (đang có sự cố khác), 429 CHAOS_COOLDOWN (< 5 phút từ lần trước
của tài khoản này), 403 ROLE_FORBIDDEN (reset không phải Team Lead).
"""

from __future__ import annotations

from fastapi import APIRouter

from src.api.errors import error_responses, not_implemented
from src.models.chaos import CHAOS_SCENARIOS, ChaosRequest, ChaosRun, ChaosScenario, ChaosStatus

router = APIRouter(prefix="/chaos", tags=["chaos"])


@router.get("/scenarios", response_model=list[ChaosScenario], responses=error_responses(401))
def list_scenarios() -> list[ChaosScenario]:
    return list(CHAOS_SCENARIOS)


@router.get("", response_model=ChaosStatus, responses=error_responses(401, 501))
def chaos_status() -> ChaosStatus:
    """Sự cố đang chạy (nếu có) và `cooldown_until` của tài khoản đang đăng nhập."""
    raise not_implemented("MVP-09")


@router.post("", status_code=202, response_model=ChaosRun, responses=error_responses(401, 409, 429, 501))
def inject(body: ChaosRequest) -> ChaosRun:
    """Tiêm 1 trong 7 kịch bản vào namespace boutique; tự xoá sau 10 phút."""
    raise not_implemented("MVP-09")


@router.post("/reset", response_model=ChaosStatus, responses=error_responses(401, 403, 501))
def reset() -> ChaosStatus:
    """Chỉ Team Lead: xoá mọi sự cố đang chạy."""
    raise not_implemented("MVP-09")
