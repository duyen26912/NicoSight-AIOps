"""Cấu hình lúc chạy (G4-23): URL công cụ giám sát cho deeplink của dashboard và URL shop demo (Online Boutique),
Team Lead sửa trên trang Cài đặt.

`null` = dashboard dùng mặc định `http://<hostname đang mở dashboard>:<NodePort>` (đúng khi mở qua Tailscale). Mở
dashboard qua domain public (nginx) thì Team Lead nhập URL của chính cụm đó.

Chỉ nhận URL `http(s)://host[:port][/path]`: không `javascript:` / `data:` / scheme khác, không `user:pass@`, không
query / fragment (dashboard tự nối đường dẫn và tham số). URL sai → 422 VALIDATION_ERROR.
"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_URL_CHARS = 500
# NodePort của stack giám sát (infra/Makefile, infra/README.md). Dashboard dựng mặc định từ đây.
# `shop` = trang chủ Online Boutique (Service frontend-external, infra/manifests/boutique/kustomization.yaml): nút mở
# shop demo trên top bar và drawer chaos, để giám khảo thấy ảnh hưởng của sự cố. Production mở qua nginx
# (https://c5-ob-t060.hieukd.dev), nên Team Lead nhập URL đó trên trang Cài đặt.
DEFAULT_NODEPORTS: dict[str, int] = {"prometheus": 30090, "grafana": 30300, "jaeger": 30686, "alertmanager": 30093,
                                     "shop": 30080}
URL_FIELDS: tuple[str, ...] = tuple(f"{tool}_url" for tool in DEFAULT_NODEPORTS)


def clean_monitoring_url(value: str | None) -> str | None:
    """Chuẩn hoá một URL công cụ giám sát; rỗng → None (mặc định). Sai → ValueError (pydantic đổi thành 422)."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > MAX_URL_CHARS:
        raise ValueError(f"URL dài quá {MAX_URL_CHARS} ký tự")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("URL không được chứa khoảng trắng hay ký tự điều khiển")
    parts = urlsplit(value)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("chỉ nhận URL http:// hoặc https://")
    if "@" in parts.netloc:
        raise ValueError("URL không được chứa tên đăng nhập / mật khẩu (user:pass@)")
    if not parts.hostname:
        raise ValueError("URL thiếu tên máy chủ")
    try:
        parts.port  # noqa: B018  cổng sai (chữ, > 65535) → ValueError
    except ValueError:
        raise ValueError("cổng trong URL không hợp lệ") from None
    if parts.query or parts.fragment or value.endswith(("?", "#")):
        raise ValueError("URL không được có query (?…) hay fragment (#…)")
    return value.rstrip("/")


class MonitoringUrls(BaseModel):
    """Body của `PUT /settings/monitoring`: thay cả bộ; trường bỏ trống / null = dùng mặc định."""

    model_config = ConfigDict(extra="forbid")

    prometheus_url: str | None = Field(None, description="vd. http://100.64.0.10:30090; null = mặc định")
    grafana_url: str | None = Field(None, description="null = http://<hostname>:30300")
    jaeger_url: str | None = Field(None, description="null = http://<hostname>:30686")
    alertmanager_url: str | None = Field(None, description="null = http://<hostname>:30093")
    shop_url: str | None = Field(None, description="Trang chủ shop demo (Online Boutique); null = http://<hostname>:30080")

    @field_validator(*URL_FIELDS)
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        return clean_monitoring_url(v)


class MonitoringSettings(MonitoringUrls):
    """URL đang lưu + NodePort mặc định để dashboard dựng link khi URL là null."""

    model_config = ConfigDict(extra="ignore")

    default_ports: dict[str, int] = Field(default_factory=lambda: dict(DEFAULT_NODEPORTS))
    app_namespace: str | None = Field(None, description="Namespace của app (app profile), để dựng lệnh kubectl logs")
    updated_by: str | None = None
    updated_at: datetime | None = None
