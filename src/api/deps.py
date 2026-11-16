"""Dependency FastAPI: current_user, require_role (MVP-05).

- `current_user`: đọc cookie session (`services/auth.py`). Thiếu / sai / hết hạn → 401 UNAUTHENTICATED.
  Không có đường tắt kiểu header debug.
- `require_role("lead")`: chặn ở backend (không chỉ ẩn nút trên UI). Sai vai trò → 403 ROLE_FORBIDDEN.

Dùng: `user: User = Depends(require_role("lead"))` trong route, hoặc
`dependencies=[Depends(current_user)]` ở router. Test thay bằng `app.dependency_overrides[current_user]`.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Cookie, Depends

from src.api.errors import ApiError
from src.models.auth import Role, User
from src.services import auth


def current_user(session: str | None = Cookie(default=None, alias=auth.SESSION_COOKIE)) -> User:
    """User đang đăng nhập từ cookie session."""
    user = auth.verify_session(session)
    if user is None:
        raise ApiError(401, "UNAUTHENTICATED", "Chưa đăng nhập hoặc phiên đã hết hạn")
    return user


def require_role(*roles: Role) -> Callable[..., User]:
    """Dependency chặn ở backend (không chỉ UI): sai vai trò → 403 ROLE_FORBIDDEN."""
    if not roles:
        raise ValueError("require_role cần ít nhất một vai trò")

    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise ApiError(403, "ROLE_FORBIDDEN", f"Cần vai trò {' / '.join(roles)}")
        return user

    return dep
