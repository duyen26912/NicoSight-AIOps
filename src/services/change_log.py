"""Sổ thay đổi (G5-26.1, PRD E.3): lưu + đọc `change_events`, và diff Deployment → `ChangeEvent`. Code thuần, không LLM.

- **Lưu:** Postgres (bảng `change_events`, migration 009, `aiops_runtime` chỉ INSERT / SELECT) khi có `DATABASE_URL`,
  không thì sổ bộ nhớ của process (máy dev, CI). Ghi trùng `dedup_key` → bỏ qua (`ON CONFLICT DO NOTHING`), nên watcher
  khởi động lại hay webhook gửi lại không tạo dòng mới.
- **Diff revision:** so pod template của ReplicaSet với revision liền trước của cùng Deployment: image, **tên** biến
  env (thêm / bỏ / đổi giá trị — không bao giờ ghi giá trị), resources (requests / limits), rollout restart
  (`kubectl.kubernetes.io/restartedAt`). Kind theo thứ tự ưu tiên image > env > resources > rollout > other.
- **HITL:** thay đổi khớp một đề xuất đang / đã chạy (cùng Deployment, cùng loại thao tác, trong khoảng duyệt → xong)
  thì ghi `source=hitl`, `actor` = người duyệt, `ref=Proposal/<id>`: agent không đổ lỗi cho chính hành động khắc phục.
- **Không chaos:** chỉ đọc Deployment / ReplicaSet (Chaos Mesh không sửa hai loại này); object có annotation / owner
  thuộc `chaos-mesh.org` bị bỏ qua (G5-22).
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Protocol

from src.config import Settings, get_settings
from src.datasources.k8s_filters import CHAOS_API_GROUP
from src.models.changes import MAX_FIELD, MAX_SUMMARY, ChangeEvent, ChangeEventIn, clean_text

if TYPE_CHECKING:
    from src.services.db import Database

logger = logging.getLogger("itops.change_log")

REVISION = "deployment.kubernetes.io/revision"
REVISION_HISTORY = "deployment.kubernetes.io/revision-history"
RESTARTED_AT = "kubectl.kubernetes.io/restartedAt"
MEMORY_MAX_EVENTS = 5_000
MAX_LIST = 500
# Khoảng chấp nhận quanh [decided_at, finished_at] khi khớp đề xuất HITL. Restart: `restartedAt` do chính executor của
# backend đặt lúc chạy (cùng đồng hồ) nên chỉ cần vài giây; 60 giây (bản đầu) gán nhầm một restart tay 10 giây sau khi
# đề xuất xong trên testing. Scale: thời điểm là lúc watcher thấy, nên cộng thêm một chu kỳ watcher (`scale_event`).
HITL_SLACK = timedelta(seconds=5)
UNDO_SLACK = timedelta(seconds=90)  # watcher 30 s + rollout xong trước khi watcher kịp thấy
# Người thay đổi / ghi chú do công cụ của dự án đặt trên Deployment, controller chép xuống ReplicaSet mới (G5-26.3:
# kịch bản deploy lỗi của nút F10 ghi người tiêm; lần hoàn tác ghi rõ không phải nguyên nhân). Dữ liệu, bị cắt độ dài.
ANN_CHANGE_ACTOR = "aiops.itops03/change-actor"
ANN_CHANGE_NOTE = "aiops.itops03/change-note"
HITL_STATUSES = {"executing", "executed", "rolled_back", "escalated"}
KIND_ORDER = ("image", "env", "resources", "rollout")


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ---------------- lưu ----------------
class ChangeStore(Protocol):
    storage: str

    def add(self, event: ChangeEvent) -> ChangeEvent | None:
        """Ghi; trùng `dedup_key` → None (không ghi)."""
        ...

    def list(self, start: datetime, end: datetime, services: Iterable[str] | None = None,
             limit: int = MAX_LIST) -> list[ChangeEvent]:
        """Thay đổi có `at` trong [start, end], mới nhất trước."""
        ...


class MemoryChangeStore:
    storage = "memory"

    def __init__(self, max_events: int = MEMORY_MAX_EVENTS):
        self._items: deque[ChangeEvent] = deque(maxlen=max_events)
        self._keys: set[str] = set()
        self._next = 1
        self._lock = threading.Lock()

    def add(self, event: ChangeEvent) -> ChangeEvent | None:
        with self._lock:
            if event.dedup_key and event.dedup_key in self._keys:
                return None
            stored = event.model_copy(update={"id": self._next, "created_at": datetime.now(UTC)})
            self._next += 1
            if len(self._items) == self._items.maxlen and self._items[0].dedup_key:
                self._keys.discard(self._items[0].dedup_key)
            self._items.append(stored)
            if event.dedup_key:
                self._keys.add(event.dedup_key)
            return stored

    def list(self, start, end, services=None, limit=MAX_LIST):
        wanted = set(services) if services is not None else None
        with self._lock:
            items = [e for e in self._items
                     if start <= e.at <= end and (wanted is None or e.service in wanted)]
        items.sort(key=lambda e: (e.at, e.id or 0), reverse=True)
        return items[:limit]


_COLUMNS = ("at", "source", "service", "kind", "actor", "summary", "ref", "revision", "dedup_key")


class PostgresChangeStore:
    """Bảng `change_events` (migration 009)."""

    storage = "postgres"

    def __init__(self, database: Database):
        self.database = database

    def add(self, event: ChangeEvent) -> ChangeEvent | None:
        values = tuple(getattr(event, c) for c in _COLUMNS)
        with self.database.transaction() as conn:
            row = conn.execute(
                f"INSERT INTO change_events ({', '.join(_COLUMNS)}) VALUES ({', '.join(['%s'] * len(_COLUMNS))}) "
                "ON CONFLICT (dedup_key) WHERE dedup_key IS NOT NULL DO NOTHING RETURNING id, created_at", values,
            ).fetchone()
        if row is None:
            return None
        return event.model_copy(update={"id": row[0], "created_at": row[1]})

    def list(self, start, end, services=None, limit=MAX_LIST):
        sql = f"SELECT id, created_at, {', '.join(_COLUMNS)} FROM change_events WHERE at >= %s AND at <= %s"
        params: list[Any] = [start, end]
        if services is not None:
            sql += " AND service = ANY(%s)"
            params.append(list(services))
        sql += " ORDER BY at DESC, id DESC LIMIT %s"
        params.append(limit)
        with self.database.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [ChangeEvent(**dict(zip(("id", "created_at", *_COLUMNS), r, strict=True))) for r in rows]


_memory = MemoryChangeStore()
_override: ChangeStore | None = None


def get_change_store(settings: Settings | None = None) -> ChangeStore:
    """Postgres nếu có `DATABASE_URL`, không thì sổ bộ nhớ của process. Test thay bằng `use_store(...)`."""
    if _override is not None:
        return _override
    s = settings or get_settings()
    if s.database_url:
        from src.services.db import get_database

        return PostgresChangeStore(get_database(s.database_url))
    return _memory


class use_store:  # noqa: N801 — dùng như context manager
    """Test: thay sổ của process trong khối `with use_store(MemoryChangeStore()):`."""

    def __init__(self, store: ChangeStore):
        self.store = store

    def __enter__(self) -> ChangeStore:
        global _override
        self._previous, _override = _override, self.store
        return self.store

    def __exit__(self, *exc) -> None:
        global _override
        _override = self._previous


def from_external(body: ChangeEventIn, now: datetime) -> ChangeEvent:
    """Body webhook → dòng sổ: cắt độ dài, bỏ ký tự điều khiển; `ref` trùng = gửi lại (dedup)."""
    ref = clean_text(body.ref, MAX_FIELD) or None
    return ChangeEvent(
        at=body.at or now, source=body.source, service=body.service, kind=body.kind,
        actor=clean_text(body.actor, MAX_FIELD) or None, summary=clean_text(body.summary, MAX_SUMMARY),
        ref=ref, revision=clean_text(body.revision, MAX_FIELD) or None,
        dedup_key=f"{body.source}:{body.service}:{ref}" if ref else None,
    )


# ---------------- diff Deployment ----------------
def _meta(obj) -> Any:
    return getattr(obj, "metadata", None)


def revision_of(rs) -> int:
    try:
        return int((_meta(rs).annotations or {}).get(REVISION, "0"))
    except (ValueError, AttributeError):
        return 0


def is_chaos_object(obj) -> bool:
    """Object do Chaos Mesh tạo / sở hữu: không ghi vào sổ (G5-22)."""
    meta = _meta(obj)
    if meta is None:
        return False
    owners = meta.owner_references or []
    if any(str(getattr(o, "api_version", "") or "").split("/", 1)[0] == CHAOS_API_GROUP for o in owners):
        return True
    keys = list((meta.annotations or {}).keys()) + list((meta.labels or {}).keys())
    return any(CHAOS_API_GROUP in k for k in keys)


def _pod_spec(rs):
    spec = getattr(rs, "spec", None)
    tmpl = getattr(spec, "template", None) if spec else None
    return getattr(tmpl, "spec", None) if tmpl else None


def _template_annotations(rs) -> dict:
    spec = getattr(rs, "spec", None)
    tmpl = getattr(spec, "template", None) if spec else None
    meta = getattr(tmpl, "metadata", None) if tmpl else None
    return dict(getattr(meta, "annotations", None) or {})


def _containers(rs) -> dict[str, Any]:
    spec = _pod_spec(rs)
    return {c.name: c for c in (getattr(spec, "containers", None) or [])}


def _env_fingerprint(container) -> dict[str, str]:
    """Tên biến → dấu vân tay để so (giá trị / nguồn). Chỉ dùng để so, KHÔNG BAO GIỜ đưa ra ngoài."""
    out = {}
    for e in getattr(container, "env", None) or []:
        vf = getattr(e, "value_from", None)
        out[e.name] = repr(vf) if vf is not None else f"v:{getattr(e, 'value', None)}"
    return out


def _resources(container) -> dict[str, str]:
    res = getattr(container, "resources", None)
    out = {}
    for part in ("requests", "limits"):
        for k, v in (getattr(res, part, None) or {}).items():
            out[f"{part}.{k}"] = str(v)
    return out


def template_diff(prev, cur) -> tuple[str, str]:
    """(kind, summary) giữa pod template của 2 ReplicaSet. Env chỉ ghi TÊN biến."""
    parts: dict[str, list[str]] = {k: [] for k in KIND_ORDER}
    before, after = _containers(prev), _containers(cur)
    for name in sorted(set(before) | set(after)):
        b, a = before.get(name), after.get(name)
        if b is None or a is None:
            parts["image"].append(f"container {name} {'thêm' if b is None else 'bỏ'}")
            continue
        if b.image != a.image:
            parts["image"].append(f"{name}: {b.image} → {a.image}")
        eb, ea = _env_fingerprint(b), _env_fingerprint(a)
        added = sorted(set(ea) - set(eb))
        removed = sorted(set(eb) - set(ea))
        changed = sorted(k for k in set(ea) & set(eb) if ea[k] != eb[k])
        env = [f"+{k}" for k in added] + [f"-{k}" for k in removed] + [f"~{k}" for k in changed]
        if env:
            parts["env"].append(f"{name}: env {' '.join(env)}")
        rb, ra = _resources(b), _resources(a)
        res = [f"{k} {rb.get(k, '∅')} → {ra.get(k, '∅')}" for k in sorted(set(rb) | set(ra)) if rb.get(k) != ra.get(k)]
        if res:
            parts["resources"].append(f"{name}: {', '.join(res)}")
    if _template_annotations(prev).get(RESTARTED_AT) != _template_annotations(cur).get(RESTARTED_AT):
        parts["rollout"].append("rollout restart")
    kind = next((k for k in KIND_ORDER if parts[k]), "other")
    text = "; ".join(p for k in KIND_ORDER for p in parts[k]) or "đổi pod template (ngoài image / env / resources)"
    return kind, text


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return _aware(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def match_proposal(proposals: Iterable, deploy: str, action: str, at: datetime | None, now: datetime, *,
                   slack: timedelta = HITL_SLACK, exclude: set[str] | frozenset[str] = frozenset()):
    """Đề xuất HITL đang / đã chạy trên `deploy` với `action`, mà `at` rơi vào [decided_at, finished_at] ± slack.
    Nhiều đề xuất khớp → đề xuất có `decided_at` gần `at` nhất. `exclude`: ID đã gán cho revision khác."""
    if at is None:
        return None
    best, best_gap = None, None
    for p in proposals:
        if p.status not in HITL_STATUSES or p.action != action or p.target != deploy or p.id in exclude:
            continue
        start = _aware(p.decided_at or p.submitted_at or p.created_at)
        end = _aware(p.finished_at) or now
        if start is not None and start - slack <= at <= end + slack:
            gap = abs((at - start).total_seconds())
            if best_gap is None or gap < best_gap:
                best, best_gap = p, gap
    return best


def _hitl(event: ChangeEvent, proposal) -> ChangeEvent:
    who = proposal.approver or proposal.requester
    return event.model_copy(update={
        "source": "hitl", "actor": who, "ref": f"Proposal/{proposal.id}",
        "summary": clean_text(f"{event.summary} (đề xuất HITL {proposal.id}, incident {proposal.incident_id})",
                              MAX_SUMMARY)})


def revision_events(deployment, replicasets: list, proposals: Iterable = (), *,
                    now: datetime | None = None) -> list[ChangeEvent]:
    """Mọi revision (trừ revision cũ nhất còn giữ: không có gì để so) của một Deployment → `ChangeEvent`.

    Template trùng một revision cũ (`rollout undo` hoặc áp lại cấu hình cũ) thì Kubernetes dùng lại ReplicaSet đó
    (annotation `revision-history`): thời điểm tạo RS là cũ, nên lấy `now`.
    """
    now = now or datetime.now(UTC)
    meta = _meta(deployment)
    name, uid = meta.name, getattr(meta, "uid", None) or meta.name
    if is_chaos_object(deployment):
        return []
    owned = [rs for rs in replicasets
             if any(o.kind == "Deployment" and o.name == name for o in (_meta(rs).owner_references or []))
             and not is_chaos_object(rs)]
    owned.sort(key=revision_of)
    proposals = list(proposals)
    used: set[str] = set()  # một đề xuất rollout_restart tạo đúng một revision
    out = []
    for prev, rs in zip(owned, owned[1:], strict=False):
        rev = revision_of(rs)
        if rev <= 0:
            continue
        reused = REVISION_HISTORY in (_meta(rs).annotations or {})
        at = now if reused else (_aware(_meta(rs).creation_timestamp) or now)
        kind, text = template_diff(prev, rs)
        ann = _meta(rs).annotations or {}
        if reused:
            # Từ ReplicaSet không phân biệt được `rollout undo` với áp lại một cấu hình đã có: ghi đúng điều quan sát
            # được, giữ loại thay đổi theo diff (một bản deploy lỗi áp lại vẫn là `env`, không thành `rollout`).
            old = clean_text(ann.get(REVISION_HISTORY), MAX_FIELD)
            text = f"dùng lại template của revision {old} (rollout undo hoặc áp lại cấu hình cũ): {text}"
            kind = "rollout" if kind == "other" else kind
        note = clean_text(ann.get(ANN_CHANGE_NOTE), MAX_FIELD)
        event = ChangeEvent(
            at=at, source="k8s", service=name, kind=kind, revision=str(rev),
            actor=clean_text(ann.get(ANN_CHANGE_ACTOR), MAX_FIELD) or None,
            summary=clean_text(f"Revision {rev}: {text}" + (f" ({note})" if note else ""), MAX_SUMMARY),
            dedup_key=f"k8s:{uid}:rev:{rev}")
        restarted = _parse_time(_template_annotations(rs).get(RESTARTED_AT))
        if reused and (p := match_proposal(proposals, name, "rollout_undo", at, now, slack=UNDO_SLACK)):
            # G5-27: rollout undo HITL dùng lại ReplicaSet của revision đích (lần áp lại template cũ khi undo lỗi cũng
            # vậy, cùng đề xuất). Thời điểm = lúc watcher thấy (trễ ≤ 1 chu kỳ) nên slack rộng hơn restart.
            event = _hitl(event, p)
        elif kind == "rollout" and not reused and (
                p := match_proposal(proposals, name, "rollout_restart", restarted, now, exclude=used)):
            used.add(p.id)
            event = _hitl(event, p)
        out.append(event)
    return out


def scale_event(deployment, previous: int, current: int, proposals: Iterable = (), *,
                now: datetime | None = None, interval: timedelta = timedelta(seconds=30)) -> ChangeEvent:
    """`spec.replicas` đổi (không tạo revision): thời điểm = lúc watcher thấy (trễ tối đa một chu kỳ `interval`)."""
    now = now or datetime.now(UTC)
    meta = _meta(deployment)
    uid = getattr(meta, "uid", None) or meta.name
    gen = getattr(meta, "generation", None)
    event = ChangeEvent(
        at=now, source="k8s", service=meta.name, kind="replicas", revision=str(gen) if gen is not None else None,
        summary=f"Scale {previous} → {current} replica",
        dedup_key=f"k8s:{uid}:gen:{gen}:replicas:{current}" if gen is not None else None)
    if p := match_proposal(proposals, meta.name, "scale", now, now, slack=interval + HITL_SLACK):
        event = _hitl(event, p)
    return event
