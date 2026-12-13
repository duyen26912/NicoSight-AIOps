"""Cấu hình lúc chạy do Team Lead sửa (G4-23). API ở `src/api/settings.py`.

- Hiện có một khoá `monitoring`: URL Prometheus / Grafana / Jaeger / Alertmanager cho deeplink của dashboard (và
  `shop_url`, trang chủ shop demo Online Boutique cho nút mở shop trên top bar / drawer chaos). Trước
  G4-23 các URL này là `NEXT_PUBLIC_*` nướng vào image web lúc build, mặc định IP Tailscale của cụm testing, nên mọi
  môi trường (kể cả production) mở công cụ của cụm testing. Nay lưu ở bảng `app_settings` (migration 005) của DB
  từng cụm.
- Đọc: mọi người đã đăng nhập (SRE cần URL để mở link). Sửa: chỉ Team Lead; audit `settings.monitoring.update` cho
  mọi kết quả, kể cả bị chặn (INV-3, tests/safety/SCENARIOS.md). Lần thành công ghi setting và audit trong CÙNG
  transaction; lỗi bị chặn mang `audited = True` để `Database.transaction` commit bản ghi `blocked` rồi mới raise.
- Không cấu hình DB (chạy in-memory, dev / test): giữ trong bộ nhớ tiến trình, mất khi restart.
"""

from __future__ import annotations

import threading
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from psycopg.types.json import Jsonb

from src.models.settings import URL_FIELDS, MonitoringSettings, MonitoringUrls

ACTION_UPDATE_MONITORING = "settings.monitoring.update"
KEY_MONITORING = "monitoring"


class SettingsError(Exception):
    """Lỗi nghiệp vụ, route đổi thành `ApiError`. `audited`: đã ghi audit (route không ghi lần nữa)."""

    def __init__(self, status: int, code: str, message: str, *, audited: bool = False):
        super().__init__(message)
        self.status, self.code, self.message, self.audited = status, code, message, audited


@dataclass
class _Row:
    value: dict[str, Any] = field(default_factory=dict)
    updated_by: str | None = None
    updated_at: datetime | None = None


class MemorySettings:
    """Kho trong bộ nhớ khi không có DB (một bản cho cả tiến trình, xem `get_app_settings`)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.rows: dict[str, _Row] = {}


_PROCESS_MEMORY = MemorySettings()


class AppSettings:
    """`database`: `src.services.db.Database` (None = in-memory). `audit`: `src.hitl.audit.AuditLog`."""

    def __init__(self, database, audit, *, memory: MemorySettings | None = None, app_namespace: str | None = None,
                 clock=lambda: datetime.now(UTC)):
        self.database = database
        self.app_namespace = app_namespace
        self.audit = audit
        self.memory = memory or MemorySettings()
        self._clock = clock

    # ---- đọc ----
    def monitoring(self) -> MonitoringSettings:
        if self.database is None:
            with self.memory.lock:
                row = self.memory.rows.get(KEY_MONITORING) or _Row()
        else:
            try:
                with self.database.transaction() as conn:
                    row = self._read(conn)
            except Exception as exc:  # noqa: BLE001  DB không với tới: dashboard tự dùng mặc định
                raise SettingsError(503, "SETTINGS_UNAVAILABLE",
                                    f"Không đọc được cấu hình ({type(exc).__name__})") from exc
        return _build(row, self.app_namespace)

    # ---- sửa ----
    def update_monitoring(self, urls: MonitoringUrls, actor: str, role: str | None) -> MonitoringSettings:
        """Team Lead thay cả bộ URL (null = mặc định). Lỗi: 403 ROLE_FORBIDDEN. Mọi kết quả đều có audit."""
        after = {k: getattr(urls, k) for k in URL_FIELDS}
        tx = self.database.transaction() if self.database is not None else nullcontext()
        with tx as conn:
            try:
                if role != "lead":
                    raise SettingsError(403, "ROLE_FORBIDDEN", "Chỉ Team Lead được sửa URL công cụ giám sát")
                now = self._clock()
                if conn is None:
                    with self.memory.lock:
                        before = (self.memory.rows.get(KEY_MONITORING) or _Row()).value
                        self.memory.rows[KEY_MONITORING] = _Row(dict(after), actor, now)
                else:
                    before = self._read(conn).value
                    conn.execute(
                        "INSERT INTO app_settings (key, value, updated_by, updated_at) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, "
                        "updated_at = excluded.updated_at",
                        (KEY_MONITORING, Jsonb(after), actor, now),
                    )
            except SettingsError as e:
                self.audit.append(actor, ACTION_UPDATE_MONITORING, KEY_MONITORING, "blocked",
                                  {"code": e.code, "message": e.message}, role=role)
                e.audited = True
                raise
            self.audit.append(actor, ACTION_UPDATE_MONITORING, KEY_MONITORING, "ok", {
                "before": {k: before.get(k) for k in URL_FIELDS},
                "after": after,
            }, role=role)
        return self.monitoring()

    @staticmethod
    def _read(conn) -> _Row:
        r = conn.execute("SELECT value, updated_by, updated_at FROM app_settings WHERE key = %s",
                         (KEY_MONITORING,)).fetchone()
        return _Row(r[0] or {}, r[1], r[2]) if r else _Row()


def _build(row: _Row, app_namespace: str | None) -> MonitoringSettings:
    # Giá trị đã chuẩn hoá khi ghi; đọc lại vẫn qua validator, giá trị hỏng (sửa tay DB) thì coi như mặc định.
    values = {}
    for k in URL_FIELDS:
        try:
            values[k] = MonitoringUrls.model_validate({k: row.value.get(k)}).model_dump()[k]
        except ValueError:
            values[k] = None
    return MonitoringSettings(**values, app_namespace=app_namespace, updated_by=row.updated_by,
                              updated_at=row.updated_at)


def get_app_settings() -> AppSettings:
    """Kho của tiến trình (DATABASE_URL, role aiops_runtime; không có thì bộ nhớ). Test thay bằng dependency_overrides."""
    from src.app_profile import get_profile
    from src.config import get_settings
    from src.hitl.audit import get_audit_log
    from src.services.db import get_database, is_configured

    s = get_settings()
    ns = get_profile(s).namespace or None
    if is_configured(s):
        return AppSettings(get_database(s.database_url), get_audit_log(), app_namespace=ns)
    return AppSettings(None, get_audit_log(), memory=_PROCESS_MEMORY, app_namespace=ns)
