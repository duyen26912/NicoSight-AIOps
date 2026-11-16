from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import alerts, audit, auth, chaos, incidents, proposals
from src.api.errors import install_error_handlers
from src.api.routes import router
from src.config import get_settings
from src.services import auth as auth_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    print(f"Starting {settings.app_name} in {settings.app_env} mode")
    auth_service.warn_locked_accounts(settings)  # MVP-05: tài khoản chưa đặt mật khẩu, SESSION_SECRET rỗng
    yield
    print("Shutting down...")


app = FastAPI(
    title="AI20K Agent",
    description="AI Agent built with LangGraph",
    version="1.0.0",
    lifespan=lifespan,
)

settings = get_settings()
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
for module in (auth, alerts, incidents, proposals, audit, chaos):
    app.include_router(module.router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "env": settings.app_env}


@app.get("/healthz")
async def healthz():
    """Probe cho Deployment aiops-backend (infra/manifests/aiops/backend.yaml)."""
    return {"ok": True}
