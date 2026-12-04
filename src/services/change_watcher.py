"""Watcher thay đổi Deployment (G5-26.1, PRD E.3): ghi revision mới và lần scale vào sổ `change_events`.

Vòng nền mỗi `CHANGE_WATCH_INTERVAL_SECONDS` giây (mặc định 30) đọc Deployment + ReplicaSet của namespace app qua SA
`rca-reader` (chỉ đọc; quyền `list` deployments / replicasets đã có), rồi:
- mọi revision còn giữ (trừ revision cũ nhất) → `change_log.revision_events` → ghi; `dedup_key` theo
  (uid Deployment, revision) nên khởi động lại / chu kỳ sau không ghi trùng, và revision tạo lúc backend tắt vẫn được
  ghi lại khi lên (với thời điểm tạo thật của ReplicaSet);
- `spec.replicas` khác lần trước → `scale_event` (thời điểm = lúc thấy, sai lệch ≤ 1 chu kỳ). Chu kỳ đầu chỉ ghi nhớ
  số replica: scale xảy ra khi backend tắt không biết lúc nào nên không ghi (giới hạn đã ghi trong PRD).

Dùng `list` theo chu kỳ thay vì `watch` stream: đơn giản, tự hồi phục khi API server / mạng lỗi (bỏ chu kỳ, log
warning), độ trễ ≤ 30 giây là đủ cho thay đổi có trước alert vài phút. Giả định MỘT process (Deployment backend
`replicas: 1`); nhiều process cũng không ghi trùng nhờ `dedup_key` (trừ scale ở chu kỳ đầu, vốn không ghi).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from src.config import Settings
from src.services.change_log import ChangeStore, get_change_store, is_chaos_object, revision_events, scale_event

logger = logging.getLogger("itops.change_watcher")


class ChangeWatcher:
    def __init__(
        self,
        apps_api: Any,
        namespace: str,
        *,
        store: ChangeStore | None = None,
        proposals: Callable[[], list] = list,
        interval_s: float = 30.0,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.apps = apps_api
        self.namespace = namespace
        self._store = store
        self.proposals = proposals
        self.interval_s = interval_s
        self.clock = clock
        self.replicas: dict[str, int] = {}  # uid Deployment → spec.replicas lần trước
        self.seen: set[str] = set()  # dedup_key đã có trong sổ: chu kỳ sau không chạm DB lại
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def store(self) -> ChangeStore:
        return self._store or get_change_store()

    def poll(self) -> int:
        """Một chu kỳ; trả số dòng mới ghi. Lỗi API ném ra (vòng nền bắt)."""
        deployments = self.apps.list_namespaced_deployment(self.namespace).items
        replicasets = self.apps.list_namespaced_replica_set(self.namespace).items
        try:
            proposals = list(self.proposals())
        except Exception as e:  # không đọc được đề xuất: vẫn ghi, chỉ không gắn hitl
            logger.warning("change watcher: không đọc được đề xuất HITL: %s", e)
            proposals = []
        now = self.clock()
        store = self.store
        written = 0
        for dep in deployments:
            if is_chaos_object(dep):
                continue
            events = revision_events(dep, replicasets, proposals, now=now)
            uid = getattr(dep.metadata, "uid", None) or dep.metadata.name
            current = dep.spec.replicas if dep.spec and dep.spec.replicas is not None else 1
            previous = self.replicas.get(uid)
            if previous is not None and previous != current:
                events.append(scale_event(dep, previous, current, proposals, now=now,
                                          interval=timedelta(seconds=self.interval_s)))
            self.replicas[uid] = current
            for event in events:
                if event.dedup_key in self.seen:
                    continue
                if store.add(event) is not None:  # trùng dedup_key trong sổ → None (ON CONFLICT DO NOTHING)
                    written += 1
                    logger.info("change %s %s %s: %s", event.source, event.service, event.kind, event.summary)
                if event.dedup_key:
                    self.seen.add(event.dedup_key)
        return written

    # ---- vòng nền ----
    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.poll()
            except Exception as e:  # API server / DB lỗi: bỏ chu kỳ, thread không chết
                logger.warning("change watcher: chu kỳ lỗi: %s: %s", type(e).__name__, e)
            self._stop.wait(self.interval_s)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="change-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)


def maybe_start_watcher(settings: Settings) -> ChangeWatcher | None:
    """Mở watcher khi `CHANGE_WATCH_ENABLED=true` và `DATASOURCE_MODE=live`; không thì None (in lý do)."""
    if not settings.change_watch_enabled:
        print("Change watcher: off (CHANGE_WATCH_ENABLED=false)")
        return None
    if settings.datasource_mode != "live":
        print(f"Change watcher: off (cần DATASOURCE_MODE=live, đang là {settings.datasource_mode})")
        return None
    from kubernetes import client

    from src.app_profile import get_profile
    from src.hitl.proposals import get_proposal_service
    from src.services.k8s import reader_client

    namespace = get_profile(settings).namespace
    watcher = ChangeWatcher(
        client.AppsV1Api(reader_client()), namespace,
        proposals=lambda: get_proposal_service().store.all(),
        interval_s=settings.change_watch_interval_seconds,
    )
    watcher.start()
    print(f"Change watcher: on (namespace {namespace}, mỗi {settings.change_watch_interval_seconds}s)")
    return watcher
