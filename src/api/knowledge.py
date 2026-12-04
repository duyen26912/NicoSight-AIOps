"""Trang Memory (G4-14, F9 / PRD v2.5 §8.3): xem kho tri thức RAG, Team Lead thu hồi lý do reject; post-mortem
dùng làm memory live (G5-29.1, PRD v2.27).

Logic ở `services/knowledge_catalog.py`. Mọi endpoint cần đăng nhập (SRE và Team Lead đều đọc được).
Thu hồi: chỉ Team Lead, lý do bắt buộc; `KnowledgeCatalog.retract` ghi audit `knowledge.retract` cho mọi kết quả
của nó, còn request bị chặn trước service (401 chưa đăng nhập, 422 body sai) do `audited_route` ghi (INV-3).

Lỗi: 401 UNAUTHENTICATED · 403 ROLE_FORBIDDEN (SRE thu hồi) · 404 NOT_FOUND · 409 ALREADY_RETRACTED ·
422 VALIDATION_ERROR / KNOWLEDGE_LEAK · 503 KNOWLEDGE_UNAVAILABLE (chạy không có DB).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from starlette.concurrency import run_in_threadpool

from src.api.audited import audited_route
from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.models.auth import User
from src.models.knowledge import (
    KnowledgeSummary,
    PostMortemMemoryPage,
    RejectionMemoryItem,
    RejectionPage,
    RetractRequest,
    RunbookDetail,
    RunbookSummary,
)
from src.services.knowledge_catalog import KnowledgeCatalog, KnowledgeError, get_knowledge_catalog

router = APIRouter(
    prefix="/knowledge",
    tags=["knowledge"],
    route_class=audited_route({"retract_rejection": "knowledge.retract"},
                              target=lambda r: r.path_params.get("rejection_id")),
)


def _api_error(e: KnowledgeError) -> ApiError:
    err = ApiError(e.status, e.code, e.message)
    err.audited = e.audited
    return err


async def _call(fn, *args, **kwargs):
    try:
        return await run_in_threadpool(fn, *args, **kwargs)
    except KnowledgeError as e:
        raise _api_error(e) from e


@router.get("/summary", response_model=KnowledgeSummary, responses=error_responses(401, 503))
async def knowledge_summary(
    user: User = Depends(current_user), svc: KnowledgeCatalog = Depends(get_knowledge_catalog)
) -> KnowledgeSummary:
    """Số bản ghi theo nguồn, số có vector, lần ingest gần nhất, số lý do reject còn hiệu lực / đã thu hồi."""
    return await _call(svc.summary)


@router.get("/rejections", response_model=RejectionPage, responses=error_responses(401, 422, 503))
async def list_rejections(
    service: str | None = Query(None, max_length=128, description="Khớp service đã kết luận hoặc target"),
    action: str | None = Query(None, max_length=64),
    rejected_by: str | None = Query(None, max_length=64),
    status: Literal["active", "retracted"] | None = Query(None, description="Bỏ trống = cả hai"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    svc: KnowledgeCatalog = Depends(get_knowledge_catalog),
) -> RejectionPage:
    """Lý do reject trong memory, mới nhất trước; kèm proposal / incident gốc và số incident đã trích."""
    return await _call(svc.rejections, service=service, action=action, rejected_by=rejected_by, status=status,
                       limit=limit, offset=offset)


@router.get("/postmortems", response_model=PostMortemMemoryPage, responses=error_responses(401, 422, 503))
async def list_postmortems(
    service: str | None = Query(None, max_length=128, description="Service gốc SRE đã xác nhận"),
    fault_type: str | None = Query(None, max_length=32),
    in_memory: bool | None = Query(None, description="true = agent đang dùng; false = không dùng; bỏ trống = cả hai"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    svc: KnowledgeCatalog = Depends(get_knowledge_catalog),
) -> PostMortemMemoryPage:
    """Post-mortem đã lưu (revision mới nhất mỗi incident), mới lưu trước; kèm số incident đã trích (G5-29.1)."""
    return await _call(svc.postmortems, service=service, fault_type=fault_type, in_memory=in_memory,
                       limit=limit, offset=offset)


@router.get("/runbooks", response_model=list[RunbookSummary], responses=error_responses(401, 503))
async def list_runbooks(
    user: User = Depends(current_user), svc: KnowledgeCatalog = Depends(get_knowledge_catalog)
) -> list[RunbookSummary]:
    return await _call(svc.runbooks)


@router.get("/runbooks/{runbook_id}", response_model=RunbookDetail, responses=error_responses(401, 404, 503))
async def get_runbook(
    runbook_id: str, user: User = Depends(current_user), svc: KnowledgeCatalog = Depends(get_knowledge_catalog)
) -> RunbookDetail:
    """Nội dung runbook theo id (vd. rb-02-memory-oom). Từ citation `rb-02-memory-oom#phan-biet`: bỏ phần sau `#`,
    rồi cuộn tới mục `sections[].section`."""
    rb = await _call(svc.runbook, runbook_id)
    if rb is None:
        raise ApiError(404, "NOT_FOUND", "Runbook không tồn tại")
    return rb


@router.post(
    "/rejections/{rejection_id}/retract",
    response_model=RejectionMemoryItem,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
async def retract_rejection(
    rejection_id: str,
    body: RetractRequest,
    user: User = Depends(current_user),
    svc: KnowledgeCatalog = Depends(get_knowledge_catalog),
) -> RejectionMemoryItem:
    """Chỉ Team Lead: thu hồi lý do reject (chỉ thêm, không xoá bản gốc); agent không dùng lý do này nữa."""
    return await _call(svc.retract, rejection_id, user.username, user.role, body.reason)
