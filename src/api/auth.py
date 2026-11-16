"""/auth/login, /auth/logout, /auth/me (contract MVP-02; hiện thực MVP-05).

Logic (argon2, ký cookie session) ở `services/auth.py`. Sai tài khoản / mật khẩu → 401
INVALID_CREDENTIALS (không nói rõ sai phần nào); chưa đăng nhập → 401 UNAUTHENTICATED.
`current_user` / `require_role(...)` ở `api/deps.py`.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Response

from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.models.auth import LoginRequest, User
from src.services import auth

logger = logging.getLogger("itops.api.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=User, responses=error_responses(401, 422))
def login(body: LoginRequest, response: Response) -> User:
    """Đặt cookie session httpOnly và trả user + role. `def` (không async): argon2 verify chạy trong threadpool."""
    user = auth.authenticate(body.username, body.password)
    if user is None:
        logger.info("login thất bại: %s", body.username)
        raise ApiError(401, "INVALID_CREDENTIALS", "Sai tên đăng nhập hoặc mật khẩu")
    auth.set_session_cookie(response, user)
    logger.info("login: %s (%s)", user.username, user.role)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    """Xoá cookie session. Không cần đăng nhập (gọi lại nhiều lần vẫn 204)."""
    auth.clear_session_cookie(response)


@router.get("/me", response_model=User, responses=error_responses(401))
def me(user: User = Depends(current_user)) -> User:
    """Dashboard gọi khi tải trang để biết đang đăng nhập với vai trò nào."""
    return user
