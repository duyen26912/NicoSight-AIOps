"""FinOps: chi phí LLM (G5-02, PRD E.9, §8.3). Chỉ đọc, SRE và Team Lead.

`GET /finops/summary?days=7`: tổng hợp sổ `llm_usage` trong `days` ngày gần nhất (tính cả hôm nay, theo giờ địa
phương `FINOPS_UTC_OFFSET_HOURS`). Định nghĩa từng trường: `src/models/finops.py`. Logic: `services/llm_usage.py`.

Lỗi: 401 UNAUTHENTICATED · 422 VALIDATION_ERROR (`days` ngoài 1–31).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from src.api.deps import current_user
from src.api.errors import error_responses
from src.models.finops import MAX_DAYS, FinOpsSummary
from src.services import llm_usage

router = APIRouter(prefix="/finops", tags=["finops"], dependencies=[Depends(current_user)])


@router.get("/summary", response_model=FinOpsSummary, responses=error_responses(401, 422))
def finops_summary(days: int = Query(default=7, ge=1, le=MAX_DAYS, description="Số ngày gần nhất, gồm hôm nay")):
    """Chi tiêu theo ngày so với ngân sách, theo thành phần / loại / model, top incident, chat theo người hỏi,
    p50 / p90 chi phí mỗi incident và mỗi câu chat, p50 / p90 thời gian gọi LLM."""
    return llm_usage.summary(days)
