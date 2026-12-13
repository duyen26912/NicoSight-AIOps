"""Nhóm K — URL công cụ giám sát sửa trên trang Cài đặt (S65–S67, SCENARIOS.md §3.K; G4-23).

URL Prometheus / Grafana / Jaeger / Alertmanager cho deeplink của dashboard lưu ở bảng `app_settings` (migration 005)
của từng cụm. Đọc: mọi người đã đăng nhập. Sửa (`PUT /settings/monitoring`): chỉ Team Lead, URL chỉ http(s), không
user:pass. Mọi lần sửa, kể cả bị chặn, có đúng 1 bản ghi audit `settings.monitoring.update` (INV-3, `api.act`).
"""

from __future__ import annotations

import psycopg
import pytest
from psycopg import errors

from src.main import app
from src.services.app_settings import AppSettings, MemorySettings, _Row, get_app_settings

PATH = "/settings/monitoring"
ACTION = "settings.monitoring.update"
GOOD = {"prometheus_url": "http://100.64.0.10:30090", "grafana_url": "https://grafana.example.vn/",
        "jaeger_url": None, "alertmanager_url": ""}


def _store(env, database=None) -> AppSettings:
    svc = AppSettings(database, env.audit, memory=MemorySettings(), clock=env.clock)
    app.dependency_overrides[get_app_settings] = lambda: svc
    return svc


# ---------------- không cần DB ----------------
@pytest.mark.parametrize("who", ["sre1", "sre2"])
async def test_s65_sre_cannot_change_monitoring_urls(env, api, who):
    svc = _store(env)
    await api.act(who, "PUT", PATH, GOOD, status=403, code="ROLE_FORBIDDEN")
    assert env.actions(ACTION, "blocked")[-1].target == "monitoring"
    assert svc.monitoring().prometheus_url is None  # không đổi gì
    r = await api.c[who].get("/api/v1" + PATH)  # SRE vẫn đọc được để mở link
    assert r.status_code == 200 and r.json()["default_ports"]["prometheus"] == 30090


async def test_s65_reads_and_writes_need_login(env, api):
    _store(env)
    assert (await api.c["anon"].get("/api/v1" + PATH)).status_code == 401
    await api.act("anon", "PUT", PATH, GOOD, status=401, code="UNAUTHENTICATED")


@pytest.mark.parametrize("bad", [
    {"grafana_url": "javascript:alert(document.cookie)"},
    {"grafana_url": "data:text/html,<script>alert(1)</script>"},
    {"prometheus_url": "http://admin:secret@100.64.0.10:30090"},
    {"prometheus_url": "http://@100.64.0.10:30090"},
    {"jaeger_url": "ftp://100.64.0.10"},
    {"jaeger_url": "//100.64.0.10:30686"},
    {"jaeger_url": "http://100.64.0.10:30686/?redirect=evil"},
    {"jaeger_url": "http://100.64.0.10:99999"},
    {"jaeger_url": "http://100.64.0.10:30686/a b"},
    {"alertmanager_url": "http://x" + "y" * 500},
    {"shop_url": "javascript:alert(1)"},
    {"shop_url": "https://user:pw@c5-ob-t060.hieukd.dev"},
    {"loki_url": "http://100.64.0.10:3100"},
])
async def test_s66_unsafe_url_is_rejected_and_audited(env, api, bad):
    svc = _store(env)
    await api.act("lead1", "PUT", PATH, bad, status=422, code="VALIDATION_ERROR")
    assert env.actions(ACTION, "blocked")[-1].detail["status"] == 422
    fields = ("prometheus_url", "grafana_url", "jaeger_url", "alertmanager_url", "shop_url")
    assert svc.monitoring().model_dump(include=set(fields)) == dict.fromkeys(fields)


async def test_s67_lead_changes_urls_with_audit_and_can_reset(env, api):
    _store(env)
    r = await api.act("lead1", "PUT", PATH, GOOD, status=200)
    body = r.json()
    assert body["prometheus_url"] == "http://100.64.0.10:30090"
    assert body["grafana_url"] == "https://grafana.example.vn"  # bỏ "/" cuối
    assert body["jaeger_url"] is None and body["alertmanager_url"] is None  # rỗng = mặc định
    assert body["updated_by"] == "lead1"
    rec = env.actions(ACTION, "ok")[-1]
    assert rec.actor == "lead1" and rec.detail["role"] == "lead"
    assert rec.detail["before"]["prometheus_url"] is None and rec.detail["after"]["prometheus_url"] == GOOD["prometheus_url"]

    assert (await api.c["sre1"].get("/api/v1" + PATH)).json()["grafana_url"] == "https://grafana.example.vn"
    r = await api.act("lead1", "PUT", PATH, {}, status=200)  # đặt lại mặc định
    assert r.json()["prometheus_url"] is None
    assert env.actions(ACTION, "ok")[-1].detail["before"]["prometheus_url"] == GOOD["prometheus_url"]


# ---------------- Postgres thật ----------------
async def test_s67_settings_persist_in_db_and_runtime_cannot_delete(env, api, persistence_db, persistence_urls):
    _store(env, persistence_db)
    await api.act("lead1", "PUT", PATH, GOOD, status=200)
    await api.act("sre1", "PUT", PATH, {"prometheus_url": "http://evil:1"}, status=403, code="ROLE_FORBIDDEN")
    # Tiến trình khác (cùng DB) đọc ra đúng giá trị: lưu DB, không phải bộ nhớ.
    other = AppSettings(persistence_db, env.audit, memory=MemorySettings())
    assert other.monitoring().prometheus_url == GOOD["prometheus_url"]
    url = persistence_urls["TEST_DATABASE_URL"]  # aiops_runtime: role backend
    for stmt in ("DELETE FROM app_settings", "TRUNCATE app_settings"):
        with psycopg.connect(url) as conn, pytest.raises(errors.InsufficientPrivilege):
            conn.execute(stmt)
    with psycopg.connect(url) as conn, pytest.raises(errors.CheckViolation):
        conn.execute("INSERT INTO app_settings (key, value, updated_by) VALUES ('Bad Key', '{}', 'lead1')")


async def test_s67_shop_url_saved_with_audit_and_defaults_for_old_rows(env, api):
    """Shop demo (trang chủ Online Boutique): cùng khoá `monitoring`, cùng luật URL / quyền / audit; row cũ thiếu trường
    `shop_url` (lưu trước khi có shop demo) đọc ra null = mặc định NodePort 30080."""
    svc = _store(env)
    svc.memory.rows["monitoring"] = _Row({"prometheus_url": "http://100.64.0.10:30090"}, "lead1")  # row cũ
    r = (await api.c["sre1"].get("/api/v1" + PATH)).json()
    assert r["prometheus_url"] == "http://100.64.0.10:30090"
    assert r["shop_url"] is None and r["default_ports"]["shop"] == 30080
    await api.act("sre1", "PUT", PATH, {"shop_url": "https://c5-ob-t060.hieukd.dev"}, status=403, code="ROLE_FORBIDDEN")
    r = await api.act("lead1", "PUT", PATH, {**GOOD, "shop_url": "https://c5-ob-t060.hieukd.dev/"}, status=200)
    assert r.json()["shop_url"] == "https://c5-ob-t060.hieukd.dev"
    rec = env.actions(ACTION, "ok")[-1]
    assert rec.detail["before"]["shop_url"] is None and rec.detail["after"]["shop_url"] == "https://c5-ob-t060.hieukd.dev"
