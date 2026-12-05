"""Đánh giá: số benchmark / live / safety cho trang "Đánh giá" (G5-45, PRD §9). Chỉ đọc, SRE và Team Lead.

`GET /eval/summary`: trả `eval/results/dashboard.json` (sinh bằng `eval/bench/export_dashboard.py`, được commit và
đóng vào image qua ngoại lệ trong `.dockerignore`). Định nghĩa trường: `src/models/evaluation.py`.

Lỗi: 401 UNAUTHENTICATED · 503 SERVICE_UNAVAILABLE (thiếu file hoặc file lệch schema).
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import ValidationError

from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.models.evaluation import EvalSummary

router = APIRouter(prefix="/eval", tags=["eval"], dependencies=[Depends(current_user)])

DASHBOARD_JSON = Path(__file__).resolve().parents[2] / "eval" / "results" / "dashboard.json"


def load_summary(path: Path | None = None) -> EvalSummary:
    path = path or DASHBOARD_JSON
    try:
        return EvalSummary.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as e:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Chưa có số đánh giá (thiếu eval/results/dashboard.json)") from e
    except (OSError, ValueError, ValidationError) as e:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "File số đánh giá hỏng hoặc lệch schema") from e


@router.get("/summary", response_model=EvalSummary, responses=error_responses(401, 503))
def eval_summary():
    """AC@1 / AC@3 mức service và service + fault type kèm CI 95% của agent và baseline trên từng split, p McNemar,
    chất lượng output của agent, cùng số Track C (live) và Track B (safety)."""
    return load_summary()
