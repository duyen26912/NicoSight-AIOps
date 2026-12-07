"""Bối cảnh tức thời của incident (G5-22): `GET /api/v1/incidents/{id}/context`. Code thuần, chỉ đọc, không LLM.

- **Cửa sổ:** `alert_time` = alert sớm nhất của incident (giống `alert_time` agent thấy). Cửa sổ từ `alert_time − 30'`
  (nền) tới hiện tại, tối đa `alert_time + 90'`; incident đã xong thì dừng 5' sau `resolved_at`.
- **Ảnh hưởng (`impact`):** golden signals (`aiops:service_*` của Prometheus) của service đầu vào — service mà
  `user` gọi trực tiếp theo `known_edges` của app profile (Online Boutique: frontend); profile không khai thì lấy
  service có alert. Nền = median các điểm trước `alert_time`; tỉ lệ và mức lệch dùng đúng `src/evidence/deviation.py`.
- **Thay đổi (`changes`):** container kết thúc (OOMKilled / lý do khác) và pod mới trong cửa sổ, CrashLoopBackOff
  đang diễn ra, K8s event Warning (gộp theo object + reason; **bỏ event Chaos Mesh**), ReplicaSet mới (rollout restart,
  đổi image so với revision trước), đề xuất HITL của incident đã chạy. Đọc qua SA `rca-reader`.
  (G5-26.1) Thêm sổ `change_events` (watcher Deployment + webhook `/changes`): đổi image / env (tên) / resources, scale,
  thay đổi từ CD / hệ ngoài, gắn `source`. Đọc ReplicaSet trực tiếp vẫn chạy làm dự phòng (sổ rỗng / lỗi / revision
  trước khi có watcher); cùng một revision (cùng Deployment, cùng thời điểm tạo) chỉ hiện bản của sổ.
- **Độ phủ (`coverage`):** mỗi nguồn đọc được hay lỗi / quá giờ; service liên quan không có trace.
- Mỗi nguồn chạy song song, có hạn `SOURCE_TIMEOUT_S`; nguồn hỏng → `partial` + ghi trong `coverage`, phần còn lại
  vẫn trả. Kết quả cache `CACHE_TTL_S` giây theo incident (trang mở bởi nhiều người, tự làm mới).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from statistics import median
from typing import Any

from src.app_profile import get_profile
from src.config import Settings, get_settings
from src.datasources.base import MetricSeries, TimeWindow
from src.datasources.k8s_filters import is_chaos_event
from src.datasources.live import service_of_pod
from src.evidence.baro import MIN_NORMAL
from src.evidence.deviation import deviations, level
from src.evidence.topology import ROOT_CLIENT
from src.models.changes import ChangeEvent
from src.models.context import Change, ContextSource, ImpactSeries, IncidentContext, SourceCoverage
from src.models.incident import IncidentDetail
from src.services.change_log import get_change_store

logger = logging.getLogger("itops.services.incident_context")

BEFORE_ALERT = timedelta(minutes=30)
MAX_AFTER_ALERT = timedelta(minutes=90)
AFTER_RESOLVED = timedelta(minutes=5)
SOURCE_TIMEOUT_S = 5.0
CACHE_TTL_S = 20.0
MAX_POINTS = 120
MAX_CHANGES = 30
IMPACT_SIGNALS = ("error_ratio", "latency_p99_seconds", "request_rate")
EXECUTED = {"executed", "rolled_back", "escalated"}
REVISION = "deployment.kubernetes.io/revision"
RESTARTED_AT = "kubectl.kubernetes.io/restartedAt"

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="incident-context")


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _clip(text: str, limit: int = 300) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def entry_services(incident: IncidentDetail, settings: Settings | None = None) -> list[str]:
    """Service người dùng gọi trực tiếp (cạnh `user → X` của profile); không có thì service có alert."""
    entries = sorted({s for c, s in get_profile(settings).known_edges if c == ROOT_CLIENT})
    if entries:
        return entries
    return incident.services[:2] or ([incident.root_cause] if incident.root_cause else [])


def window_of(incident: IncidentDetail, now: datetime) -> tuple[datetime, TimeWindow]:
    starts = [_aware(a.starts_at) for a in incident.alerts if a.starts_at]
    alert_time = min(starts) if starts else _aware(incident.opened_at)
    end = min(now, alert_time + MAX_AFTER_ALERT)
    if incident.resolved_at:
        end = min(end, _aware(incident.resolved_at) + AFTER_RESOLVED)
    start = alert_time - BEFORE_ALERT
    return alert_time, TimeWindow(start, max(end, start + timedelta(minutes=1)))


# ---------------- ảnh hưởng ----------------
def _downsample(points: list, limit: int = MAX_POINTS) -> list:
    if len(points) <= limit:
        return points
    stride = -(-len(points) // limit)
    picked = points[::stride]
    return picked if picked[-1] is points[-1] else [*picked, points[-1]]


def impact_series(series: list[MetricSeries], alert_time: datetime) -> list[ImpactSeries]:
    devs = {(d.service, d.signal): d for d in deviations(series, alert_time)}
    out = []
    for ms in series:
        if ms.signal not in IMPACT_SIGNALS or not ms.samples:
            continue
        samples = sorted(ms.samples, key=lambda s: s.ts)
        normal = [s.value for s in samples if s.ts < alert_time]
        d = devs.get((ms.service, ms.signal))
        out.append(ImpactSeries(
            service=ms.service, signal=ms.signal,
            points=_downsample([(s.ts, round(s.value, 6)) for s in samples]),
            baseline=round(median(normal), 6) if len(normal) >= MIN_NORMAL else None,
            current=round(samples[-1].value, 6),
            ratio=d.ratio if d else None,
            level=level(d) if d else 0,
            query=ms.query,
        ))
    order = {s: i for i, s in enumerate(IMPACT_SIGNALS)}
    return sorted(out, key=lambda x: (x.service, order[x.signal]))


# ---------------- thay đổi ----------------
def pod_changes(pods: list, w: TimeWindow) -> list[Change]:
    out: list[Change] = []
    inside = lambda t: t is not None and w.start <= t <= w.end  # noqa: E731
    for pod in pods:
        name = pod.metadata.name or ""
        svc = service_of_pod(name)
        obj = f"Pod/{name}"
        created = _aware(pod.metadata.creation_timestamp)
        if inside(created):
            out.append(Change(at=created, kind="pod_created", service=svc, object=obj, message="Pod mới được tạo"))
        for cs in (pod.status.container_statuses or []) if pod.status else []:
            term = cs.last_state.terminated if cs.last_state else None
            finished = _aware(term.finished_at) if term else None
            if term and inside(finished):
                oom = term.reason == "OOMKilled"
                out.append(Change(
                    at=finished, kind="oom_killed" if oom else "container_restart", service=svc, object=obj,
                    # `restart_count` là tích luỹ cả đời pod: chỉ ghi trong chữ, không làm `count` (≠ số lần trong cửa sổ)
                    message=_clip(f"Container {cs.name} kết thúc ({term.reason or 'không rõ lý do'}, exit "
                                  f"{term.exit_code}); tổng {cs.restart_count or 0} lần restart từ khi pod chạy")))
            waiting = cs.state.waiting if cs.state else None
            if waiting and waiting.reason == "CrashLoopBackOff":
                out.append(Change(at=w.end, kind="crash_loop", service=svc, object=obj,
                                  message=_clip(f"Container {cs.name} đang CrashLoopBackOff: {waiting.message or ''}")))
    return out


def _parse_iso(v) -> datetime | None:
    if not isinstance(v, str) or not v:
        return None
    try:
        return _aware(datetime.fromisoformat(v))
    except ValueError:
        return None


def snapshot_changes(incident: IncidentDetail, w: TimeWindow) -> list[Change]:
    """G6-17 (F): container kết thúc trong cửa sổ theo ảnh chụp pod lưu lúc chẩn đoán (`ref.snapshot` của bằng chứng
    `k8s.pods`). Pod thường đã bị xoá / thay (rollout restart) khi mở trang → đọc K8s live mất chính thay đổi gây sự cố."""
    out: list[Change] = []
    for ev in (incident.rca.evidence if incident.rca else []):
        ref = ev.ref or {}
        snap = ref.get("snapshot")
        if ref.get("tool") != "k8s.pods" or not isinstance(snap, dict) or not ref.get("pod"):
            continue
        finished = _parse_iso(snap.get("last_terminated_at"))
        if finished is None or not (w.start <= finished <= w.end):
            continue
        reason = snap.get("last_terminated_reason") or "không rõ lý do"
        out.append(Change(
            at=finished, kind="oom_killed" if reason == "OOMKilled" else "container_restart", service=ev.service,
            object=f"Pod/{ref['pod']}",
            message=_clip(f"Container kết thúc ({reason}); ảnh chụp lúc chẩn đoán [{ev.id}], tổng "
                          f"{snap.get('restarts') or 0} lần restart từ khi pod chạy"),
            source="snapshot"))
    return out


def _event_time(e) -> datetime | None:
    for attr in ("last_timestamp", "event_time", "first_timestamp"):
        t = getattr(e, attr, None)
        if t is not None:
            return _aware(t)
    return _aware(getattr(getattr(e, "metadata", None), "creation_timestamp", None))


def event_changes(events: list, w: TimeWindow) -> list[Change]:
    """K8s Warning trong cửa sổ, gộp theo (object, reason); bỏ event Chaos Mesh."""
    grouped: dict[tuple[str, str], Change] = {}
    for e in events:
        t = _event_time(e)
        if e.type != "Warning" or t is None or not (w.start <= t <= w.end) or is_chaos_event(e):
            continue
        obj = e.involved_object
        key = (f"{obj.kind}/{obj.name}", e.reason or "")
        n = max(1, e.count or 1)
        prev = grouped.get(key)
        if prev is None or t > prev.at:
            grouped[key] = Change(at=t, kind="k8s_warning", service=service_of_pod(obj.name or "") or None,
                                  object=key[0], message=_clip(f"{e.reason}: {e.message or ''}"),
                                  count=n + (prev.count if prev else 0))
        else:
            prev.count += n
    return list(grouped.values())


def _revision(rs) -> int:
    try:
        return int((rs.metadata.annotations or {}).get(REVISION, "0"))
    except ValueError:
        return 0


def _images(rs) -> list[str]:
    spec = rs.spec.template.spec if rs.spec and rs.spec.template else None
    return [c.image for c in (spec.containers if spec else [])]


def replicaset_changes(replicasets: list, w: TimeWindow) -> list[Change]:
    """ReplicaSet mới trong cửa sổ = rollout của Deployment; so image với revision liền trước."""
    by_deploy: dict[str, list] = {}
    for rs in replicasets:
        owner = next((o.name for o in (rs.metadata.owner_references or []) if o.kind == "Deployment"), None)
        if owner:
            by_deploy.setdefault(owner, []).append(rs)
    out: list[Change] = []
    for deploy, items in by_deploy.items():
        items.sort(key=_revision)
        for i, rs in enumerate(items):
            created = _aware(rs.metadata.creation_timestamp)
            if i == 0 or created is None or not (w.start <= created <= w.end):
                continue  # revision đầu tiên = lúc cài app, không phải thay đổi
            before, after = _images(items[i - 1]), _images(rs)
            obj = f"Deployment/{deploy}"
            if before != after:
                out.append(Change(at=created, kind="image_change", service=deploy, object=obj,
                                  message=_clip(f"Revision {_revision(rs)}: image {', '.join(before)} → {', '.join(after)}")))
                continue
            tmpl = rs.spec.template.metadata if rs.spec and rs.spec.template else None
            restarted = (tmpl.annotations or {}).get(RESTARTED_AT) if tmpl else None
            out.append(Change(at=created, kind="rollout", service=deploy, object=obj,
                              message=f"Revision {_revision(rs)}" + (" (rollout restart)" if restarted else
                                                                      " (đổi cấu hình pod)")))
    return out


def proposal_changes(proposals: list) -> list[Change]:
    """Đề xuất của chính incident đã chạy (kể cả rollback / escalate): luôn liên quan, không lọc theo cửa sổ."""
    out = []
    for p in proposals:
        at = _aware(p.finished_at or p.decided_at)
        if p.status not in EXECUTED or at is None:
            continue
        what = f"{p.action} {p.target}" + (f" → {p.replicas} replica" if p.replicas else "")
        out.append(Change(at=at, kind="proposal_executed", service=p.target, object=f"Proposal/{p.id}",
                          message=_clip(f"{what}: {p.status}" + (f" (duyệt bởi {p.approver})" if p.approver else ""))))
    return out


_LOG_KIND = {"image": "image_change", "env": "config_change", "resources": "config_change", "replicas": "scale",
             "rollout": "rollout"}


def _log_object(e: ChangeEvent) -> str:
    return f"Deployment/{e.service}" if e.source in ("k8s", "hitl") else f"{e.source}/{e.service}"


def log_changes(events: list[ChangeEvent]) -> list[Change]:
    """Dòng của sổ thay đổi → `Change`. Nguồn ngoài (cicd / manual) không rõ loại → `external_change`."""
    out = []
    for e in events:
        kind = _LOG_KIND.get(e.kind) or ("external_change" if e.source in ("cicd", "manual") else "rollout")
        msg = e.summary + (f" · bởi {e.actor}" if e.actor else "") + (f" · {e.ref}" if e.ref else "")
        out.append(Change(at=_aware(e.at), kind=kind, service=e.service, object=_log_object(e),
                          message=_clip(msg), source=e.source))
    return out


def _second(dt: datetime) -> int:
    return int(_aware(dt).timestamp())


def merge_changes(results: dict[str, Any], proposal_ids: set[str]) -> list[Change]:
    """Gộp các nguồn thay đổi. Revision có cả trong sổ lẫn đọc trực tiếp (cùng object, cùng giây) → giữ bản sổ.
    Dòng `hitl` của sổ trỏ tới đề xuất của chính incident này đã có ở `proposals` → bỏ (không hiện hai lần)."""
    raw: list[ChangeEvent] = results.get("change_log") or []
    logged = {(_log_object(e), _second(e.at)) for e in raw}
    log = log_changes([e for e in raw if not (e.source == "hitl" and e.ref in {f"Proposal/{p}" for p in proposal_ids})])
    direct = [c for c in results.get("k8s_replicasets") or [] if (c.object, _second(c.at)) not in logged]
    return [c for name in ("k8s_pods", "k8s_events") for c in results.get(name) or []] + direct + log + \
        list(results.get("proposals") or [])


# ---------------- service ----------------
class IncidentContextService:
    """`build(incident_id)` → `IncidentContext` (None khi không có incident). Nguồn tiêm được để test."""

    def __init__(
        self,
        incidents,
        proposals,
        *,
        settings: Settings | None = None,
        datasource_factory: Callable[[], Any] | None = None,
        k8s_factory: Callable[[], tuple[Any, Any]] | None = None,
        change_store_factory: Callable[[], Any] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        timeout_s: float = SOURCE_TIMEOUT_S,
        ttl_s: float = CACHE_TTL_S,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self.incidents = incidents
        self.proposals = proposals
        self.settings = settings or get_settings()
        self._ds_factory = datasource_factory
        self._k8s_factory = k8s_factory
        self._change_store_factory = change_store_factory or get_change_store
        self.clock = clock
        self.timeout_s = timeout_s
        self.ttl_s = ttl_s
        self.monotonic = monotonic
        self._cache: dict[str, tuple[float, IncidentContext]] = {}
        self._lock = threading.Lock()

    # ---- nguồn ----
    def _ds(self):
        if self._ds_factory:
            return self._ds_factory()
        from src.datasources.live import LiveDataSource

        return LiveDataSource(self.settings)

    def _k8s(self):
        if self._k8s_factory:
            return self._k8s_factory()
        from kubernetes import client

        from src.services.k8s import reader_client

        api = reader_client()
        return client.CoreV1Api(api), client.AppsV1Api(api)

    # ---- dựng ----
    def build(self, incident_id: str) -> IncidentContext | None:
        now_m = self.monotonic()
        with self._lock:
            hit = self._cache.get(incident_id)
            if hit and hit[0] > now_m:
                return hit[1]
        incident = self.incidents.get_incident(incident_id)
        if incident is None:
            return None
        ctx = self._build(incident)
        with self._lock:
            self._cache[incident_id] = (now_m + self.ttl_s, ctx)
            for key in [k for k, (exp, _) in self._cache.items() if exp <= now_m]:
                del self._cache[key]
        return ctx

    def _build(self, incident: IncidentDetail) -> IncidentContext:
        now = self.clock()
        alert_time, w = window_of(incident, now)
        services = entry_services(incident, self.settings)
        ns = get_profile(self.settings).namespace
        k8s: dict[str, Any] = {}
        k8s_lock = threading.Lock()
        proposals: list = []

        def own_proposals():
            proposals.extend(self.proposals.list_for_incident(incident.id))
            return proposals

        def clients():
            with k8s_lock:
                if "c" not in k8s:
                    k8s["c"] = self._k8s()
                return k8s["c"]

        jobs: dict[ContextSource, Callable[[], Any]] = {
            "prometheus": lambda: impact_series(self._ds().metrics(w, services), alert_time),
            "k8s_pods": lambda: pod_changes(clients()[0].list_namespaced_pod(ns).items, w),
            "k8s_events": lambda: event_changes(clients()[0].list_namespaced_event(ns).items, w),
            "k8s_replicasets": lambda: replicaset_changes(clients()[1].list_namespaced_replica_set(ns).items, w),
            "proposals": lambda: proposal_changes(own_proposals()),
            "change_log": lambda: self._change_store_factory().list(w.start, w.end),
        }
        futures = {name: _pool.submit(fn) for name, fn in jobs.items()}
        deadline = time.monotonic() + self.timeout_s
        results: dict[str, Any] = {}
        coverage: list[SourceCoverage] = []
        for name, fut in futures.items():
            try:
                results[name] = fut.result(timeout=max(0.0, deadline - time.monotonic()))
                coverage.append(SourceCoverage(source=name, ok=True))
            except FutureTimeout:
                fut.cancel()
                coverage.append(SourceCoverage(source=name, ok=False, detail=f"quá {self.timeout_s:g} giây"))
            except Exception as e:  # nguồn hỏng: phần còn lại vẫn trả
                logger.warning("context %s: nguồn %s lỗi: %s", incident.id, name, e)
                coverage.append(SourceCoverage(source=name, ok=False, detail=_clip(f"{type(e).__name__}: {e}", 200)))

        impact = results.get("prometheus") or []
        if "prometheus" in results and not impact:
            prom = next(c for c in coverage if c.source == "prometheus")
            prom.detail = "không có dữ liệu trong cửa sổ (Prometheus giữ 3 ngày)"
        changes = merge_changes(results, {p.id for p in proposals} if "proposals" in results else set())
        # Ảnh chụp lúc chẩn đoán bù pod đã bị xoá; pod còn sống thì bản đọc live (cùng object, cùng giây) đã có.
        live = {(c.object, _second(c.at)) for c in changes}
        changes += [c for c in snapshot_changes(incident, w) if (c.object, _second(c.at)) not in live]
        changes.sort(key=lambda c: c.at, reverse=True)
        return IncidentContext(
            incident_id=incident.id, generated_at=now, alert_time=alert_time, window_start=w.start,
            window_end=w.end, impact_services=services, impact=impact, changes=changes[:MAX_CHANGES],
            coverage=coverage, untraced=self._untraced(incident, services),
            partial=any(not c.ok for c in coverage),
        )

    def _untraced(self, incident: IncidentDetail, services: list[str]) -> list[str]:
        related = set(incident.services) | set(services)
        rca = incident.rca
        if rca is not None:
            related |= {s.service for s in rca.top5} | set(rca.propagation_path)
            if rca.root_cause:
                related.add(rca.root_cause)
        return sorted(related & get_profile(self.settings).uninstrumented)


@lru_cache
def get_incident_context_service() -> IncidentContextService:
    """Service của tiến trình (giữ cache). Test thay bằng `app.dependency_overrides[get_incident_context_service]`."""
    from src.hitl.proposals import get_proposal_service
    from src.services.incident_service import get_incident_service

    return IncidentContextService(get_incident_service(), get_proposal_service())
