"""PostgreSQL 16 + pgvector (G3-09).

Hiện có: kiểm kết nối cho log khởi động và GET /health (trường "db").
TODO (G3-13): pool + repository incident / proposal / audit.

DATABASE_URL trỏ role aiops_runtime: SELECT/INSERT/UPDATE/DELETE trên bảng do aiops_app tạo, không tạo /
sửa bảng, không sửa / xoá audit_log (infra/db/bootstrap.sql). Migration chạy bằng aiops_app.
"""

from __future__ import annotations

import logging

import psycopg

from src.config import Settings

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 3


def is_configured(settings: Settings) -> bool:
    return settings.database_url.startswith(("postgresql://", "postgres://"))


async def check(settings: Settings) -> dict:
    """Thử kết nối DB, trả trạng thái cho /health.

    Không ném lỗi và không trả chuỗi lỗi chi tiết (/health không cần đăng nhập): chỉ tên lớp lỗi; chi tiết
    ghi vào log.
    """
    if not is_configured(settings):
        return {"configured": False}
    try:
        async with await psycopg.AsyncConnection.connect(
            settings.database_url, connect_timeout=CONNECT_TIMEOUT_SECONDS, application_name="aiops-backend-health"
        ) as conn:
            cur = await conn.execute(
                "select current_user, current_setting('server_version'),"
                " (select extversion from pg_extension where extname = 'vector')"
            )
            user, server_version, vector = await cur.fetchone()
    except Exception as exc:  # noqa: BLE001 — /health phải luôn trả lời
        logger.warning("DB: không kết nối được: %s", exc)
        return {"configured": True, "ok": False, "error": type(exc).__name__}
    return {"configured": True, "ok": True, "user": user, "server_version": server_version, "vector": vector}
