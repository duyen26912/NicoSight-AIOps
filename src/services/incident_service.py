"""Điểm vào chung của mọi nguồn alert: khử trùng → gom incident → timeline.

Alertmanager (`api/alerts.py`) và PagerDuty Events API v2 (`services/pagerduty.py`)
đều chuẩn hóa về `models.incident.Alert` rồi gọi `IncidentService.ingest`, nên alert
của cùng một lỗi từ hai nguồn rơi vào cùng một incident.

Bản tối thiểu cho US01: lưu trong bộ nhớ (mất khi restart pod). S2/S3 thay bằng
repository Postgres (`services/db.py`) và đẩy sự kiện qua WebSocket.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from typing import Literal

from src.config import get_settings
from src.evidence.grouping import find_incident
from src.evidence.topology import ServiceGraph
from src.models.incident import Alert, Incident, IncidentDetail, TimelineEvent, utcnow

logger = logging.getLogger("itops.incidents")

Action = Literal["trigger", "acknowledge", "resolve"]
_SEVERITY_RANK = {"info": 0, "warning": 1, "error": 2, "critical": 3}


@dataclass
class IngestResult:
    outcome: Literal["created", "grouped", "updated", "acknowledged", "resolved", "ignored"]
    alert: Alert | None = None
    incident: Incident | None = None


class IncidentService:
    def __init__(
        self,
        topology_provider: Callable[[], ServiceGraph | None] | None = None,
        window: timedelta | None = None,
        topology_cache_seconds: float | None = None,
    ):
        s = get_settings()
        self._topology_provider = topology_provider
        self._window = window or timedelta(minutes=s.incident_window_minutes)
        self._cache_ttl = s.topology_cache_seconds if topology_cache_seconds is None else topology_cache_seconds
        self._cached: tuple[float, ServiceGraph | None] | None = None
        self._lock = threading.RLock()
        self._alerts: dict[str, Alert] = {}
        self._by_key: dict[tuple[str, str], str] = {}  # (source, dedup_key) → alert id đang theo dõi
        self._incidents: dict[str, Incident] = {}

    # ---------------- topology ----------------
    def _topology(self) -> ServiceGraph | None:
        if self._topology_provider is None:
            return None
        now = time.monotonic()
        if self._cached and now - self._cached[0] < self._cache_ttl:
            return self._cached[1]
        try:
            graph = self._topology_provider()
        except Exception as e:  # mất topology không được làm rơi alert
            logger.warning("Không lấy được topology, gom theo thời gian: %s", e)
            graph = self._cached[1] if self._cached else None
        self._cached = (now, graph)
        return graph

    # ---------------- ingest ----------------
    def ingest(self, alert: Alert, action: Action = "trigger") -> IngestResult:
        with self._lock:
            existing_id = self._by_key.get(alert.key)
            existing = self._alerts.get(existing_id) if existing_id else None

            if action == "resolve":
                if existing is None or existing.status == "resolved":
                    return IngestResult("ignored", existing)
                return self._resolve(existing, alert)

            if action == "acknowledge":
                if existing is None or existing.status == "resolved":
                    return IngestResult("ignored", existing)
                existing.acknowledged = True
                inc = self._incidents[existing.incident_id]
                inc.timeline.append(TimelineEvent(kind="alert_acknowledged", message=existing.name, alert_id=existing.id))
                return IngestResult("acknowledged", existing, inc)

            # trigger
            if existing is not None and existing.status == "firing":
                existing.summary = alert.summary or existing.summary
                existing.severity = alert.severity
                existing.received_at = alert.received_at
                existing.labels = alert.labels or existing.labels
                inc = self._incidents[existing.incident_id]
                self._bump_severity(inc, existing.severity)
                return IngestResult("updated", existing, inc)
            return self._open_or_group(alert)

    def _open_or_group(self, alert: Alert) -> IngestResult:
        open_incs = [i for i in self._incidents.values() if i.is_open]
        inc = find_incident(alert.service, alert.starts_at, open_incs, self._topology(), self._window)
        created = inc is None
        if created:
            inc = Incident(severity=alert.severity, opened_at=alert.starts_at, last_alert_at=alert.starts_at)
            self._incidents[inc.id] = inc
            inc.timeline.append(TimelineEvent(kind="incident_opened", message=f"Mở incident từ {alert.source}: {alert.name}"))
        alert.incident_id = inc.id
        alert.status = "firing"
        self._alerts[alert.id] = alert
        self._by_key[alert.key] = alert.id
        inc.alert_ids.append(alert.id)
        if alert.service and alert.service not in inc.services:
            inc.services.append(alert.service)
        inc.last_alert_at = max(inc.last_alert_at, alert.starts_at)
        self._bump_severity(inc, alert.severity)
        inc.timeline.append(
            TimelineEvent(kind="alert_firing", message=f"[{alert.source}] {alert.name} {alert.service or ''}".strip(), alert_id=alert.id)
        )
        return IngestResult("created" if created else "grouped", alert, inc)

    def _resolve(self, existing: Alert, incoming: Alert) -> IngestResult:
        existing.status = "resolved"
        existing.ends_at = incoming.ends_at or utcnow()
        inc = self._incidents[existing.incident_id]
        inc.timeline.append(TimelineEvent(kind="alert_resolved", message=existing.name, alert_id=existing.id))
        if all(self._alerts[a].status == "resolved" for a in inc.alert_ids):
            inc.status = "resolved"
            inc.resolved_at = existing.ends_at
            inc.timeline.append(TimelineEvent(kind="incident_resolved", message="Mọi alert đã resolved"))
        return IngestResult("resolved", existing, inc)

    @staticmethod
    def _bump_severity(inc: Incident, severity: str) -> None:
        if _SEVERITY_RANK[severity] > _SEVERITY_RANK[inc.severity]:
            inc.severity = severity

    # ---------------- đọc ----------------
    def list_incidents(
        self, status: str | None = None, service: str | None = None, severity: str | None = None
    ) -> list[Incident]:
        with self._lock:
            incs = [
                i.model_copy(deep=True)
                for i in self._incidents.values()
                if (status is None or i.status == status)
                and (service is None or service in i.services or i.root_cause == service)
                and (severity is None or i.severity == severity)
            ]
        return sorted(incs, key=lambda i: i.opened_at, reverse=True)

    def get_incident(self, incident_id: str) -> IncidentDetail | None:
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                return None
            alerts = [self._alerts[a].model_copy() for a in inc.alert_ids]
            return IncidentDetail(**inc.model_dump(), alerts=alerts)

    def apply_proposal_event(self, incident_id: str, status: str | None, kind: str, message: str) -> bool:
        """Hook của HITL (MVP-06, `hitl/proposals.py`): đổi trạng thái incident theo Hình 2 PRD + ghi timeline."""
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                return False
            if status:
                inc.status = status
                if status == "resolved":
                    inc.resolved_at = utcnow()
            inc.timeline.append(TimelineEvent(kind=kind, message=message))
            return True

    def list_alerts(self, limit: int = 500) -> list[Alert]:
        with self._lock:
            alerts = sorted(self._alerts.values(), key=lambda a: a.received_at, reverse=True)[:limit]
            return [a.model_copy() for a in alerts]

    def reset(self) -> None:
        with self._lock:
            self._alerts.clear()
            self._by_key.clear()
            self._incidents.clear()
            self._cached = None


def _live_topology() -> ServiceGraph | None:
    from src.datasources.live import LiveDataSource
    from src.evidence.topology import build_service_graph

    ds = LiveDataSource()
    return build_service_graph(ds.topology(ds.window()))


@lru_cache
def get_incident_service() -> IncidentService:
    provider = _live_topology if get_settings().datasource_mode == "live" else None
    return IncidentService(topology_provider=provider)
