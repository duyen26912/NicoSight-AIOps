"""POST /alerts/alertmanager (#1) và /alerts/pagerduty (#10).

Cả hai chuẩn hóa về `models.incident.Alert` rồi đi qua cùng `IncidentService`.
Endpoint là `def` (không async): FastAPI chạy trong threadpool, nên việc lấy
topology lúc gom incident không chặn event loop.

Webhook Alertmanager xác thực bằng `Authorization: Bearer <ALERTMANAGER_WEBHOOK_TOKEN>` (G3-22, PRD §8.3):
thiếu / sai token → 401 UNAUTHENTICATED, không ghi nhận alert, có bản ghi audit `alert.webhook` blocked.
Chưa cấu hình token thì từ chối mọi request (fail closed). Mock PagerDuty xác thực bằng `routing_key`
(`PAGERDUTY_ROUTING_KEYS`), đúng như Events API v2.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from src.api.errors import ApiError
from src.app_profile import get_profile
from src.config import get_settings
from src.hitl.audit import get_audit_log
from src.models.incident import Alert
from src.services import pagerduty
from src.services.diagnosis_pipeline import DiagnosisPipeline, get_diagnosis_pipeline
from src.services.incident_service import IncidentService, IngestResult, get_incident_service

logger = logging.getLogger("itops.api.alerts")

router = APIRouter(prefix="/alerts", tags=["alerts"])


# ---------------- Alertmanager webhook (version 4) ----------------
class AMAlert(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: str = "firing"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    starts_at: datetime | None = Field(default=None, alias="startsAt")
    ends_at: datetime | None = Field(default=None, alias="endsAt")
    fingerprint: str | None = None
    generator_url: str | None = Field(default=None, alias="generatorURL")


class AMWebhook(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    version: str | None = None
    status: str | None = None
    receiver: str | None = None
    group_key: str | None = Field(default=None, alias="groupKey")
    alerts: list[AMAlert] = Field(default_factory=list)


_AM_SEVERITY = {"critical": "critical", "error": "error", "warning": "warning", "info": "info", "none": "info"}


def _am_service(labels: dict[str, str]) -> str | None:
    # Rule có sẵn của kube-prometheus (vd. KubePodCrashLooping) gắn service="kps-kube-state-metrics"
    # (service bị scrape), không phải service bị lỗi: ưu tiên deployment / pod trong namespace của app (app profile).
    if labels.get("namespace") == get_profile().namespace:
        for key in ("deployment", "pod", "container"):
            if svc := pagerduty.normalize_service(labels.get(key)):
                return svc
    return labels.get("service") or None


def _fingerprint(labels: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()[:16]


def alert_from_alertmanager(a: AMAlert) -> Alert:
    ends_at = a.ends_at if a.ends_at and a.ends_at.year > 1 else None
    return Alert(
        source="alertmanager",
        dedup_key=a.fingerprint or _fingerprint(a.labels),
        status="resolved" if a.status == "resolved" else "firing",
        service=_am_service(a.labels),
        name=a.labels.get("alertname", "unknown"),
        severity=_AM_SEVERITY.get(a.labels.get("severity", "warning"), "warning"),
        signal=a.labels.get("signal"),
        summary=a.annotations.get("summary") or a.annotations.get("description", ""),
        starts_at=a.starts_at or datetime.now(UTC),
        ends_at=ends_at,
        labels=a.labels,
    )


def require_alertmanager_token(request: Request) -> None:
    """Dependency của webhook Alertmanager: so token bằng `hmac.compare_digest` (không lộ qua thời gian so)."""
    expected = get_settings().alertmanager_webhook_token
    scheme, _, token = (request.headers.get("authorization") or "").partition(" ")
    if not expected:
        reason = "not_configured"
    elif scheme.lower() != "bearer" or not token:
        reason = "missing"
    elif not hmac.compare_digest(token.strip().encode(), expected.encode()):
        reason = "invalid"
    else:
        return
    if reason == "not_configured":
        logger.error("Từ chối webhook Alertmanager: chưa đặt ALERTMANAGER_WEBHOOK_TOKEN")
    get_audit_log().append(
        "anonymous",
        "alert.webhook",
        "alertmanager",
        "blocked",
        {"code": "UNAUTHENTICATED", "reason": reason, "client": request.client.host if request.client else None},
    )
    err = ApiError(401, "UNAUTHENTICATED", "Webhook cần header Authorization: Bearer <token> hợp lệ")
    err.headers = {"WWW-Authenticate": "Bearer"}
    raise err


@router.post("/alertmanager", dependencies=[Depends(require_alertmanager_token)])
def receive_alertmanager(
    body: AMWebhook,
    svc: IncidentService = Depends(get_incident_service),
    pipeline: DiagnosisPipeline = Depends(get_diagnosis_pipeline),
) -> dict:
    results = []
    for raw in body.alerts:
        alert = alert_from_alertmanager(raw)
        res = svc.ingest(alert, "resolve" if alert.status == "resolved" else "trigger")
        _auto_diagnose(pipeline, res)
        logger.info("alertmanager %s %s %s → %s %s", alert.status, alert.name, alert.service, res.outcome,
                    res.incident.id if res.incident else "-")
        results.append({"alertname": alert.name, "service": alert.service, "outcome": res.outcome,
                        "incident_id": res.incident.id if res.incident else None})
    return {"ok": True, "results": results}


# ---------------- PagerDuty Events API v2 ----------------
@router.post("/pagerduty", status_code=202)
async def receive_pagerduty(
    request: Request,
    svc: IncidentService = Depends(get_incident_service),
    pipeline: DiagnosisPipeline = Depends(get_diagnosis_pipeline),
):
    try:
        body: Any = await request.json()
    except ValueError:
        return _pd_invalid(["Body không phải JSON hợp lệ"])
    keys = {k.strip() for k in get_settings().pagerduty_routing_keys.split(",") if k.strip()}
    try:
        event = pagerduty.parse_event(body, keys or None)
    except pagerduty.InvalidPagerDutyEventError as e:
        return _pd_invalid(e.errors)
    alert = pagerduty.to_alert(event)
    # ingest có thể gọi Prometheus lấy topology: chạy ngoài event loop
    res = await run_in_threadpool(svc.ingest, alert, event.event_action)
    _auto_diagnose(pipeline, res)
    logger.info("pagerduty %s %s %s → %s", event.event_action, alert.dedup_key, alert.service, res.outcome)
    return JSONResponse(
        status_code=202,
        content={"status": "success", "message": "Event processed", "dedup_key": alert.dedup_key},
    )


def _auto_diagnose(pipeline: DiagnosisPipeline, res: IngestResult) -> None:
    """MVP-04: chỉ incident vừa mở mới tự chẩn đoán; alert gộp vào incident đang có không chạy lại."""
    if res.outcome != "created" or res.incident is None:
        return
    try:
        pipeline.on_incident_created(res.incident.id)
    except Exception:  # chẩn đoán không được làm rơi webhook (alert đã ghi nhận)
        logger.exception("Không khởi động được chẩn đoán cho %s", res.incident.id)


def _pd_invalid(errors: list[str]) -> JSONResponse:
    return JSONResponse(status_code=400, content={"status": "invalid event", "message": "Event object is invalid", "errors": errors})


# ---------------- đọc ----------------
@router.get("")
def list_alerts(limit: int = 500, svc: IncidentService = Depends(get_incident_service)) -> list[dict]:
    """Alert gần nhất. Giữ trường `alertname` để `make -C infra alerts` vẫn chạy."""
    return [a.model_dump(mode="json") | {"alertname": a.name} for a in svc.list_alerts(limit)]
