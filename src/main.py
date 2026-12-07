import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import (
    alerts,
    audit,
    auth,
    changelog,
    changes,
    chaos,
    evaluation,
    finops,
    incidents,
    knowledge,
    postmortem,
    proposals,
    ws,
)
from src.api import settings as settings_api
from src.api.errors import install_error_handlers
from src.api.routes import router
from src.app_profile import get_profile
from src.changelog import load_changelog
from src.config import get_settings
from src.hitl import expiry_sweeper
from src.services import anomaly_monitor, change_watcher, db, events, notify, tracing
from src.services import auth as auth_service

logger = logging.getLogger("itops.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    load_changelog()
    print(f"Starting ITOPS-03 backend {settings.app_version} ({settings.git_sha[:12]}) in {settings.app_env} mode")
    # G4-20: app profile hỏng / thiếu namespace → không khởi động (fail closed, không chạy HITL với giá trị đoán)
    profile = get_profile()
    print(f"App profile: {profile.name} (namespace {profile.namespace}, chaos {'on' if profile.chaos else 'off'})")
    auth_service.warn_locked_accounts(settings)  # MVP-05: tài khoản chưa đặt mật khẩu, SESSION_SECRET rỗng
    if not settings.alertmanager_webhook_token:  # G3-22: fail closed, mọi alert từ Alertmanager bị 401
        print("WARNING: ALERTMANAGER_WEBHOOK_TOKEN rỗng: webhook /api/v1/alerts/alertmanager từ chối mọi request")
    print(f"DB: {await db.check(settings)}")  # G3-09: không chặn khởi động; trạng thái hiện tại ở GET /health
    print(f"Langfuse: {_langfuse_status()}")  # G3-10: thiếu Secret aiops-langfuse → tracing tắt
    print(f"Notify: {notify.get_notification_service().describe()}")  # G5-01: thiếu Secret aiops-notify → off
    # G3-20: có DB thì sự kiện đi qua pg_notify; mỗi worker một connection LISTEN đẩy vào WebSocket của nó.
    bridge = events.PostgresEventBridge(settings.database_url, events.get_event_hub()) if settings.database_url else None
    if bridge is not None:
        bridge.start()
    # G4-01: detector bất thường nền, chỉ khi ANOMALY_ENABLED=true và DATASOURCE_MODE=live (in lý do khi tắt)
    try:
        monitor = anomaly_monitor.maybe_start_monitor(settings)
    except Exception as e:  # detector là phụ: lỗi dựng không được chặn khởi động backend
        logger.exception("Không khởi động được detector bất thường")
        print(f"Anomaly detector: off (lỗi khởi động: {e})")
        monitor = None
    # G5-26.1: watcher Deployment → sổ change_events (chỉ DATASOURCE_MODE=live, CHANGE_WATCH_ENABLED)
    if not settings.changes_webhook_token:
        print("Changes webhook: off (CHANGES_WEBHOOK_TOKEN rỗng: POST /api/v1/changes từ chối mọi request)")
    try:
        watcher = change_watcher.maybe_start_watcher(settings)
    except Exception as e:  # sổ thay đổi là phụ: lỗi dựng không được chặn khởi động backend
        logger.exception("Không khởi động được change watcher")
        print(f"Change watcher: off (lỗi khởi động: {e})")
        watcher = None
    # Đề xuất quá hạn chuyển expired ngay cả khi không ai mở incident (badge Phê duyệt, tab Chờ phê duyệt realtime).
    try:
        sweeper = expiry_sweeper.maybe_start_sweeper(settings.proposal_expiry_sweep_seconds)
    except Exception as e:  # phụ: luật hết hạn vẫn chạy lười ở mọi lần đọc / thao tác đề xuất
        logger.exception("Không khởi động được luồng quét đề xuất quá hạn")
        print(f"Proposal expiry sweeper: off (lỗi khởi động: {e})")
        sweeper = None
    yield
    print("Shutting down...")
    if sweeper is not None:
        sweeper.stop()
    if monitor is not None:
        monitor.stop()
    if watcher is not None:
        watcher.stop()
    if bridge is not None:
        bridge.close()
    tracing.flush()  # G3-14: đẩy nốt trace chẩn đoán còn trong hàng đợi
    notify.get_notification_service().close()  # G5-01: gửi nốt thông báo còn trong hàng đợi
    db.close_pools()


settings = get_settings()
# Giờ process khởi động (G4-18): /version trả về để biết pod đã thực sự restart sau lần deploy chưa.
STARTED_AT = datetime.now(UTC)

app = FastAPI(
    title="ITOPS-03 backend",
    description="AI agent giám sát hạ tầng và phân tích nguyên nhân gốc (RCA) cho k3s",
    version=settings.app_version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

install_error_handlers(app)  # lỗi dạng {"error": {"code", "message"}} (PRD §8.3)

app.include_router(router, prefix="/api/v1")
# Contract MVP (MVP-02): endpoint chưa làm trả 501 NOT_IMPLEMENTED kèm tên ticket.
for module in (
    auth, alerts, changes, incidents, postmortem, proposals, audit, chaos, knowledge, settings_api, finops, evaluation, ws,
    changelog,
):
    app.include_router(module.router, prefix="/api/v1")


def _langfuse_status() -> str:
    """'on (<environment>)' hoặc 'off'. Chỉ đọc cấu hình, không gọi mạng."""
    return f"on ({settings.langfuse_tracing_environment})" if tracing.langfuse_enabled(settings) else "off"


@app.get("/health")
async def health():
    """Trạng thái app + kết nối DB (G3-09) + Langfuse (G3-10). Probe của k8s dùng /healthz (không chạm DB)."""
    return {
        "status": "ok",
        "env": settings.app_env,
        "version": settings.app_version,
        "db": await db.check(settings),
        "langfuse": _langfuse_status(),
        "app_profile": f"{get_profile().name} ({get_profile().namespace})",  # G4-20
    }


@app.get("/api/v1/version")
async def version():
    """Bản đang chạy, để kiểm nhanh CD đã lên chưa (G4-18).

    version: tag deploy (vX.Y.Z trên production, sha-<commit> trên testing, main khi áp tay);
    git_sha, commit_date: nướng trong image lúc build; env: môi trường deploy; started_at: giờ process khởi động.
    """
    return {
        "version": settings.app_version,
        "git_sha": settings.git_sha,
        "commit_date": settings.git_commit_date or None,
        "env": settings.app_env,
        "started_at": STARTED_AT.isoformat(),
    }


@app.get("/healthz")
async def healthz():
    """Probe cho Deployment aiops-backend (infra/manifests/aiops/backend.yaml)."""
    return {"ok": True}
