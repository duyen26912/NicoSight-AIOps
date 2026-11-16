"""Dependency FastAPI: current_user, require_role.

Chữ ký chốt ở MVP-09 để route khai báo quyền ngay; phần thân (đọc cookie session, 401
UNAUTHENTICATED) làm ở MVP-05. Tới lúc đó mọi route cần đăng nhập trả 501 — không có
đường tắt kiểu header debug. Test thay bằng `app.dependency_overrides[current_user]`.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends

from src.api.errors import ApiError, not_implemented
from src.models.auth import Role, User


def current_user() -> User:
    """User đang đăng nhập từ cookie session. Chưa đăng nhập → 401 UNAUTHENTICATED (MVP-05)."""
    raise not_implemented("MVP-05")


def require_role(*roles: Role) -> Callable[..., User]:
    """Dependency chặn ở backend (không chỉ UI): sai vai trò → 403 ROLE_FORBIDDEN."""

    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise ApiError(403, "ROLE_FORBIDDEN", f"Cần vai trò {' / '.join(roles)}")
        return user

    return dep
