"""Điểm vào chung của mọi nguồn alert: khử trùng → gom incident → timeline.

Alertmanager (`api/alerts.py`) và PagerDuty Events API v2 (`services/pagerduty.py`)
đều chuẩn hóa về `models.incident.Alert` rồi gọi `IncidentService.ingest`, nên alert
của cùng một lỗi từ hai nguồn rơi vào cùng một incident.

DATABASE_URL có giá trị: repository Postgres (`services/db.py`), giữ dữ liệu qua restart.
Constructor không truyền repository vẫn dùng bộ nhớ cho unit test.

G3-20: mỗi thay đổi ghi được phát `incident.created` / `incident.updated` (`services/events.py`) cho WebSocket
dashboard. Sự kiện gom trong `_state()` và chỉ phát khi khối ghi thành công; có DB thì `pg_notify` nằm trong cùng
transaction ghi state (rollback → không phát). Hàm đọc không phát gì.

G5-01: các mốc incident mới / nâng mức, chẩn đoán xong / Uncertain, chờ duyệt, kết thúc được gom thành
`notify.IncidentNotice` cùng khối `_state()` và chỉ chuyển cho `notify` SAU khi ghi thành công (có DB: sau commit của
transaction ngoài cùng, `Database.after_commit`). Lọc severity + gửi nền nằm ở `services/notify.py`.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import timedelta
from functools import lru_cache
from typing import Literal

from src.config import get_settings
from src.evidence.grouping import find_incident, find_recently_resolved
from src.evidence.topology import ServiceGraph
from src.models.incident import Alert, Incident, IncidentDetail, TimelineEvent, utcnow
from src.models.rca import NoAction, RCAResult
from src.services import events
from src.services.db import STATE_LOCK, IncidentRepository, get_database
from src.services.notify import IncidentNotice, NoticeKind

logger = logging.getLogger("itops.incidents")

Action = Literal["trigger", "acknowledge", "resolve"]
_SEVERITY_RANK = {"info": 0, "warning": 1, "error": 2, "critical": 3}
# Không chạy (lại) chẩn đoán khi đang chẩn đoán hoặc đang thực thi khắc phục.
NO_DIAGNOSE_BUSY: frozenset[str] = frozenset({"diagnosing", "executing"})


@dataclass
class IngestResult:
    outcome: Literal["created", "grouped", "updated", "acknowledged", "resolved", "ignored"]
    alert: Alert | None = None
    incident: Incident | None = None


@dataclass
class DiagnosisStart:
    """Kết quả `start_diagnosis`. outcome: started | not_found | busy (diagnosing / executing) | closed (resolved)."""

    outcome: Literal["started", "not_found", "busy", "closed"]
    generation: int = 0
    alerts: list[Alert] = field(default_factory=list)
    incident: Incident | None = None


class IncidentService:
    def __init__(
        self,
        topology_provider: Callable[[], ServiceGraph | None] | None = None,
        window: timedelta | None = None,
        late_grace: timedelta | None = None,
        topology_cache_seconds: float | None = None,
        stale_diagnosis_s: float = 360.0,
        clock: Callable[[], float] = time.time,
        repository: IncidentRepository | None = None,
        notify: Callable[[list[IncidentNotice]], None] | None = None,
    ):
        s = get_settings()
        self._topology_provider = topology_provider
        self._window = window or timedelta(minutes=s.incident_window_minutes)
        self._late_grace = timedelta(minutes=s.incident_late_alert_minutes) if late_grace is None else late_grace
        self._cache_ttl = s.topology_cache_seconds if topology_cache_seconds is None else topology_cache_seconds
        self._cached: tuple[float, ServiceGraph | None] | None = None
        self._lock = threading.RLock()
        self._repository = repository
        self._alerts: dict[str, Alert] = {}
        self._by_key: dict[tuple[str, str], str] = {}  # (source, dedup_key) → alert id đang theo dõi
        self._incidents: dict[str, Incident] = {}
        self._rca: dict[str, RCAResult] = {}  # MVP-04: kết quả chẩn đoán mới nhất mỗi incident
        self._diag_gen: dict[str, int] = {}  # số lần chẩn đoán đã bắt đầu, để bỏ kết quả cũ
        self._diag_started: dict[str, float] = {}  # Unix timestamp, dùng được qua restart
        # Watchdog: diagnosing lâu hơn mức này (timeout 150s + ranking + dư) coi như treo, cho chạy lại.
        self._stale_diagnosis_s = stale_diagnosis_s
        self._clock = clock
        self._local = threading.local()  # G3-20: sự kiện chờ phát của khối `_state()` ngoài cùng, theo thread
        self._notify = notify  # G5-01: nhận các IncidentNotice sau khi ghi thành công; None = không thông báo

    @contextmanager
    def _state(self):
        if getattr(self._local, "pending", None) is not None:  # lồng nhau: khối ngoài cùng phát sự kiện
            with self._locked():
                yield
            return
        self._local.pending = []
        self._local.notices = []
        try:
            if self._repository is None:
                with self._locked():
                    yield
                for kind, incident_id in self._take_events():
                    events.publish(kind, incident_id)
                self._dispatch_notices(self._take_notices())
            else:
                database = self._repository.database
                with database.transaction(STATE_LOCK):
                    with self._lock, self._repository.state(self):
                        yield
                    for kind, incident_id in self._take_events():  # cùng transaction: rollback → không phát
                        events.publish(kind, incident_id, database=database)
                    notices = self._take_notices()
                    if notices:  # chỉ gửi khi transaction ngoài cùng (có thể là của ProposalService) commit
                        database.after_commit(lambda: self._dispatch_notices(notices))
        finally:
            self._local.pending = None
            self._local.notices = None

    @contextmanager
    def _locked(self):
        if self._repository is None:
            with self._lock:
                yield
        else:
            # Always take the database lock before the process lock: proposal
            # transactions can call back into this service while holding it.
            with self._repository.database.transaction(STATE_LOCK):
                with self._lock, self._repository.state(self):
                    yield

    def _emit(self, kind: str, incident_id: str | None = None) -> None:
        self._local.pending.append((kind, incident_id))

    def _notice(self, kind: NoticeKind, inc: Incident, message: str | None = None,
                previous_severity: str | None = None) -> None:
        """G5-01: ảnh chụp incident cho thông báo, gửi sau khi khối `_state()` ngoài cùng ghi thành công."""
        if self._notify is None:
            return
        first = self._alerts.get(inc.alert_ids[0]) if inc.alert_ids else None
        self._local.notices.append(IncidentNotice(
            kind=kind,
            incident_id=inc.id,
            severity=inc.severity,
            status=inc.status,
            services=tuple(inc.services),
            root_cause=inc.root_cause,
            confidence=inc.confidence,
            alert_count=len(inc.alert_ids),
            first_alert=first.name if first else None,
            message=message,
            previous_severity=previous_severity,
        ))

    def _take_notices(self) -> list[IncidentNotice]:
        notices, self._local.notices = self._local.notices, []
        return notices

    def _dispatch_notices(self, notices: list[IncidentNotice]) -> None:
        if not notices or self._notify is None:
            return
        try:
            self._notify(notices)
        except Exception:  # thông báo là phụ: không làm hỏng thao tác đã ghi
            logger.exception("Không chuyển được thông báo incident")

    def _take_events(self) -> list[tuple[str, str | None]]:
        """Bỏ trùng; incident vừa tạo thì không cần thêm `incident.updated`."""
        pending, self._local.pending = self._local.pending, []
        created = {i for k, i in pending if k == "incident.created"}
        out: list[tuple[str, str | None]] = []
        for item in pending:
            if item not in out and not (item[0] == "incident.updated" and item[1] in created):
                out.append(item)
        return out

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
        with self._state():
            existing_id = self._by_key.get(alert.key)
            existing = self._alerts.get(existing_id) if existing_id else None

            if action == "resolve":
                if existing is None or existing.status == "resolved":
                    return IngestResult("ignored", existing)
                return self._changed(self._resolve(existing, alert))

            if action == "acknowledge":
                if existing is None or existing.status == "resolved":
                    return IngestResult("ignored", existing)
                existing.acknowledged = True
                inc = self._incidents[existing.incident_id]
                inc.timeline.append(
                    TimelineEvent(kind="alert_acknowledged", message=existing.name, alert_id=existing.id)
                )
                return self._changed(IngestResult("acknowledged", existing, inc))

            # trigger
            if existing is not None and existing.status == "firing":
                existing.summary = alert.summary or existing.summary
                existing.severity = alert.severity
                existing.received_at = alert.received_at
                existing.labels = alert.labels or existing.labels
                inc = self._incidents[existing.incident_id]
                self._bump_severity(inc, existing.severity)
                return self._changed(IngestResult("updated", existing, inc))
            return self._changed(self._open_or_group(alert))

    def _changed(self, result: IngestResult) -> IngestResult:
        if result.incident is not None:
            self._emit("incident.created" if result.outcome == "created" else "incident.updated", result.incident.id)
            if result.outcome == "created":
                alert = result.alert
                self._notice("opened", result.incident, f"Mở từ {alert.source}" if alert else None)
        return result

    def _open_or_group(self, alert: Alert) -> IngestResult:
        open_incs = [i for i in self._incidents.values() if i.is_open]
        graph = self._topology()
        inc = find_incident(alert.service, alert.starts_at, open_incs, graph, self._window)
        late = False
        if inc is None:  # G6-21: alert đến trễ của incident vừa đóng → gắn vào đó, không mở incident mới
            closed = [i for i in self._incidents.values() if not i.is_open]
            inc = find_recently_resolved(alert.service, alert.starts_at, closed, graph, self._late_grace,
                                         self._window)
            late = inc is not None
        created = inc is None
        if created:
            inc = Incident(severity=alert.severity, opened_at=alert.starts_at, last_alert_at=alert.starts_at)
            self._incidents[inc.id] = inc
            inc.timeline.append(
                # G6-17 (G): mốc của alert là giờ alert bắt đầu (starts_at), không phải giờ backend nhận webhook (trễ
                # group_wait / scrape); giờ nhận vẫn xem ở chi tiết alert (received_at). Khớp opened_at và post-mortem.
                TimelineEvent(at=alert.starts_at, kind="incident_opened",
                              message=f"Mở incident từ {alert.source}: {alert.name}")
            )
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
            TimelineEvent(
                at=alert.starts_at,
                kind="alert_firing",
                message=f"[{alert.source}] {alert.name} {alert.service or ''}".strip()
                + (" (đến sau khi incident đã đóng, chỉ gắn vào, không mở lại)" if late else ""),
                alert_id=alert.id,
            )
        )
        if late:
            logger.info("Alert %s %s đến sau khi %s đã đóng: gắn vào, không mở incident mới", alert.name,
                        alert.service, inc.id)
        return IngestResult("created" if created else "grouped", alert, inc)

    def _resolve(self, existing: Alert, incoming: Alert) -> IngestResult:
        existing.status = "resolved"
        existing.ends_at = incoming.ends_at or utcnow()
        inc = self._incidents[existing.incident_id]
        inc.timeline.append(TimelineEvent(at=existing.ends_at, kind="alert_resolved", message=existing.name,
                                          alert_id=existing.id))
        if all(self._alerts[a].status == "resolved" for a in inc.alert_ids):
            already = inc.status == "resolved"  # đã đóng (thực thi xong / alert đến trễ gắn vào): không báo lại
            inc.status = "resolved"
            inc.resolved_at = existing.ends_at
            inc.timeline.append(TimelineEvent(at=inc.resolved_at, kind="incident_resolved",
                                              message="Mọi alert đã resolved"))
            if not already:
                self._notice("resolved", inc, "Mọi alert đã resolved")
        return IngestResult("resolved", existing, inc)

    def _bump_severity(self, inc: Incident, severity: str) -> None:
        if _SEVERITY_RANK[severity] > _SEVERITY_RANK[inc.severity]:
            previous, inc.severity = inc.severity, severity
            if inc.is_open:  # notify chỉ gửi khi vừa vượt ngưỡng NOTIFY_MIN_SEVERITY
                self._notice("escalated", inc, f"Severity nâng từ {previous} lên {severity}", previous)

    # ---------------- đọc ----------------
    def list_incidents(
        self,
        status: str | None = None,
        service: str | None = None,
        severity: str | None = None,
        commander: str | None = None,
        unassigned: bool = False,
    ) -> list[Incident]:
        """`commander`: chỉ incident có IC này; `unassigned`: chỉ incident còn mở mà chưa có IC (G5-21; v2.41: incident
        đã xử lý xong không cần IC nên không tính là "chưa có người nhận")."""
        with self._state():
            incs = [
                i.model_copy(deep=True)
                for i in self._incidents.values()
                if (status is None or i.status == status)
                and (service is None or service in i.services or i.root_cause == service)
                and (severity is None or i.severity == severity)
                and (commander is None or i.commander == commander)
                and (not unassigned or (i.commander is None and i.is_open))
            ]
        return sorted(incs, key=lambda i: i.opened_at, reverse=True)

    def get_incident(self, incident_id: str) -> IncidentDetail | None:
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None:
                return None
            alerts = [self._alerts[a].model_copy() for a in inc.alert_ids]
            rca = self._rca.get(incident_id)
            return IncidentDetail(**inc.model_dump(), alerts=alerts, rca=rca.model_copy(deep=True) if rca else None)

    def apply_proposal_event(self, incident_id: str, status: str | None, kind: str, message: str) -> bool:
        """Hook của HITL (MVP-06, `hitl/proposals.py`): đổi trạng thái incident theo Hình 2 PRD + ghi timeline."""
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None:
                return False
            previous = inc.status
            if status:
                inc.status = status
                if status == "resolved":
                    inc.resolved_at = utcnow()
            inc.timeline.append(TimelineEvent(kind=kind, message=message))
            self._emit("incident.updated", incident_id)
            if kind == "proposal_submitted":
                self._notice("approval_requested", inc, message)
            elif status in ("resolved", "failed") and previous != status:
                self._notice(status, inc, message)
            return True

    def add_timeline(self, incident_id: str, kind: str, message: str) -> bool:
        """Ghi một mốc timeline không đổi trạng thái + phát `incident.updated` (G6-9: post-mortem lưu / review).
        Gọi trong transaction của người gọi thì cùng commit / rollback với nó. False khi incident không tồn tại."""
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None:
                return False
            inc.timeline.append(TimelineEvent(kind=kind, message=message))
            self._emit("incident.updated", incident_id)
            return True

    # ---------------- Incident Commander (G5-21) ----------------
    def transaction(self):
        """Transaction (DB: advisory STATE_LOCK) để tầng HITL kiểm luật + đổi IC + ghi audit nguyên tử; không DB: no-op
        (`change_commander` đã kiểm và đổi dưới cùng lock)."""
        if self._repository is None:
            return nullcontext()
        return self._repository.database.transaction(STATE_LOCK)

    def change_commander(
        self,
        incident_id: str,
        check: Callable[[Incident], None],
        new_commander: str,
        kind: str,
        message: str,
    ) -> tuple[Incident, bool] | None:
        """Compare-and-set IC: dưới lock, `check(incident)` (raise để chặn) rồi đặt `new_commander`.

        Trả (bản sao incident, đã đổi?) hoặc None khi incident không tồn tại. Không đổi khi đã đúng người (không
        ghi timeline). Luật nằm ở `src/hitl/policy.py`; service này không biết vai trò.
        """
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None:
                return None
            check(inc.model_copy(deep=True))
            if inc.commander == new_commander:
                return inc.model_copy(deep=True), False
            inc.commander = new_commander
            inc.commander_since = utcnow()
            inc.timeline.append(TimelineEvent(kind=kind, message=message))
            self._emit("incident.updated", incident_id)
            return inc.model_copy(deep=True), True

    # ---------------- chẩn đoán (MVP-04) ----------------
    def start_diagnosis(self, incident_id: str, reason: str) -> DiagnosisStart:
        """Chuyển incident sang `diagnosing` — nguyên tử dưới lock nên hai lần gọi cùng lúc chỉ một lần chạy.

        `generation` tăng mỗi lần bắt đầu: `finish_diagnosis` / `set_diagnosis_status` bỏ kết quả của lần cũ.
        """
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None:
                return DiagnosisStart("not_found")
            started = self._diag_started.get(incident_id)
            stale = (
                inc.status == "diagnosing" and started is not None and self._clock() - started > self._stale_diagnosis_s
            )
            if inc.status in NO_DIAGNOSE_BUSY and not stale:
                return DiagnosisStart("busy", incident=inc.model_copy(deep=True))
            if stale:
                inc.timeline.append(
                    TimelineEvent(kind="diagnosis_finished", message="Lần chẩn đoán trước quá hạn, bỏ kết quả")
                )
                self._emit("incident.updated", incident_id)
            if not inc.is_open:
                return DiagnosisStart("closed", incident=inc.model_copy(deep=True))
            gen = self._diag_gen.get(incident_id, 0) + 1
            self._diag_gen[incident_id] = gen
            self._diag_started[incident_id] = self._clock()
            inc.status = "diagnosing"
            inc.timeline.append(TimelineEvent(kind="diagnosis_started", message=reason))
            self._emit("incident.updated", incident_id)
            alerts = [self._alerts[a].model_copy() for a in inc.alert_ids]
            return DiagnosisStart("started", gen, alerts, inc.model_copy(deep=True))

    def finish_diagnosis(self, incident_id: str, generation: int, rca: RCAResult) -> str | None:
        """Lưu RCA + sao root_cause/confidence lên incident, ghi timeline `rca_completed`.

        Trả trạng thái hiện tại của incident, hoặc None khi kết quả đã cũ (có lần chẩn đoán mới hơn / incident
        bị xóa). Không đổi trạng thái: pipeline gọi `set_diagnosis_status` sau khi tạo đề xuất.
        """
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None or self._diag_gen.get(incident_id) != generation:
                return None
            self._rca[incident_id] = rca.model_copy(deep=True)
            inc.root_cause = rca.root_cause
            inc.confidence = rca.confidence
            verdict = (
                f"root cause {rca.root_cause} ({rca.confidence})"
                if rca.root_cause
                else f"uncertain ({rca.uncertain_reason})"
            )
            inc.timeline.append(
                TimelineEvent(kind="rca_completed", message=f"Chẩn đoán xong sau {rca.elapsed_s:.0f}s: {verdict}")
            )
            self._emit("incident.updated", incident_id)
            return inc.status

    def attach_no_action(self, incident_id: str, generation: int, no_action: NoAction) -> bool:
        """Ghi `no_action` vào RCA đã lưu (G5-19): policy chặn đề xuất của agent SAU khi RCA đã lưu.
        Chỉ khi vẫn đúng lần chẩn đoán này, RCA kết luận chắc và chưa có `no_action`."""
        with self._state():
            inc = self._incidents.get(incident_id)
            rca = self._rca.get(incident_id)
            if inc is None or rca is None or self._diag_gen.get(incident_id) != generation:
                return False
            if rca.is_uncertain or rca.no_action is not None:
                return False
            self._rca[incident_id] = rca.model_copy(update={"recommendation": None, "no_action": no_action}, deep=True)
            self._emit("incident.updated", incident_id)
            return True

    def set_diagnosis_status(self, incident_id: str, generation: int, status: str, message: str | None = None) -> bool:
        """Kết thúc `diagnosing` → `status`. Chỉ đổi khi incident VẪN đang diagnosing của đúng lần chạy này:
        trong lúc chẩn đoán incident có thể đã resolved (mọi alert hết) hoặc SRE tự tạo + gửi duyệt đề xuất."""
        with self._state():
            inc = self._incidents.get(incident_id)
            if inc is None or self._diag_gen.get(incident_id) != generation or inc.status != "diagnosing":
                return False
            inc.status = status
            if message:
                inc.timeline.append(TimelineEvent(kind="diagnosis_finished", message=message))
            self._emit("incident.updated", incident_id)
            if status == "awaiting_approval":
                self._notice("diagnosed", inc, message)
            elif status == "uncertain":
                rca = self._rca.get(incident_id)
                # G5-19 / G5-20: kết luận chắc nhưng không có thao tác an toàn → "Cần người xử lý", không phải Uncertain
                kind: NoticeKind = "no_action" if rca is not None and rca.no_action is not None else "uncertain"
                self._notice(kind, inc, message or self._uncertain_message(incident_id))
            return True

    def _uncertain_message(self, incident_id: str) -> str | None:
        rca = self._rca.get(incident_id)
        if rca is None:
            return None
        return f"uncertain ({rca.uncertain_reason})" if rca.is_uncertain else rca.summary or None

    def list_alerts(self, limit: int = 500) -> list[Alert]:
        with self._state():
            alerts = sorted(self._alerts.values(), key=lambda a: a.received_at, reverse=True)[:limit]
            return [a.model_copy() for a in alerts]

    def reset(self) -> None:
        with self._state():
            self._alerts.clear()
            self._by_key.clear()
            self._incidents.clear()
            self._rca.clear()
            self._diag_gen.clear()
            self._diag_started.clear()
            self._cached = None
            self._emit("sync.required")


def live_topology() -> ServiceGraph | None:
    from src.datasources.live import LiveDataSource
    from src.evidence.known_topology import with_known_edges
    from src.evidence.topology import build_service_graph

    ds = LiveDataSource()
    # MVP-26: bù cạnh còn thiếu theo app profile (Online Boutique: payment/currency Node.js không nối trace,
    # cart/redis không có tracing) như phía chẩn đoán, không thì alert của service thiếu cạnh luôn bị tách thành incident riêng.
    return with_known_edges(build_service_graph(ds.topology(ds.window())))


@lru_cache
def get_incident_service() -> IncidentService:
    settings = get_settings()
    provider = live_topology if settings.datasource_mode == "live" else None
    repository = IncidentRepository(get_database(settings.database_url)) if settings.database_url else None
    from src.services.notify import get_notification_service

    notifier = get_notification_service()
    return IncidentService(
        topology_provider=provider, repository=repository, notify=notifier.submit_all if notifier.enabled else None
    )
