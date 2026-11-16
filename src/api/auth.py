"""/auth/login, /auth/logout, /auth/me (contract MVP-02; hiện thực MVP-05).

argon2, cookie session httpOnly + SameSite. Sai mật khẩu → 401 INVALID_CREDENTIALS;
chưa đăng nhập → 401 UNAUTHENTICATED. `require_role(...)` đặt ở `api/deps.py`.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.api.errors import error_responses, not_implemented
from src.models.auth import LoginRequest, User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=User, responses=error_responses(401, 501))
def login(body: LoginRequest) -> User:
    """Đặt cookie session và trả user + role."""
    raise not_implemented("MVP-05")


@router.post("/logout", status_code=204, responses=error_responses(501))
def logout() -> None:
    raise not_implemented("MVP-05")


@router.get("/me", response_model=User, responses=error_responses(401, 501))
def me() -> User:
    """Dashboard gọi khi tải trang để biết đang đăng nhập với vai trò nào."""
    raise not_implemented("MVP-05")
