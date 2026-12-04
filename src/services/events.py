"""Sự kiện "incident / proposal đã đổi" cho WebSocket dashboard (G3-20), tách khỏi `api/` và `agents/`.

- Không có DB: `EventHub` fan-out trong tiến trình (thread-safe: writer chạy ở threadpool / thread nền).
- Có `DATABASE_URL`: writer gọi `pg_notify` TRONG transaction ghi state / audit (rollback thì không phát, commit xong
  mới thấy); mỗi worker có một connection LISTEN riêng (`PostgresEventBridge`) đẩy vào hub, tự nối lại và phát
  `sync.required` sau khi nối lại.

Sự kiện chỉ là gợi ý để client tải lại REST (nguồn sự thật), không phải event log bền vững. Queue mỗi client giới
hạn; client chậm làm tràn queue thì gộp thành `sync.required`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import psycopg

if TYPE_CHECKING:
    from src.services.db import Database

logger = logging.getLogger(__name__)
CHANNEL = "aiops_incidents"
# `diagnosis.step` (G5-30): một bước chẩn đoán bắt đầu / xong; kèm generation, seq, name, status để tab "Quá trình
# chẩn đoán" tải lại `GET /incidents/{id}/trace`. Client cũ bỏ qua loại lạ (web/lib/realtime.ts).
EVENT_TYPES = frozenset({"incident.created", "incident.updated", "proposal.updated", "diagnosis.step", "sync.required"})


class EventHub:
    def __init__(self, queue_size: int = 100):
        self._lock = threading.Lock()
        self._subscribers: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}
        self._queue_size = queue_size

    @contextmanager
    def subscribe(self):
        queue = asyncio.Queue(maxsize=self._queue_size)
        with self._lock:
            self._subscribers[queue] = asyncio.get_running_loop()
        try:
            yield queue
        finally:
            with self._lock:
                self._subscribers.pop(queue, None)

    @staticmethod
    def _offer(queue: asyncio.Queue, event: dict) -> None:
        if queue.full():
            while not queue.empty():
                queue.get_nowait()
            event = {"type": "sync.required"}
        queue.put_nowait(event)

    def publish(self, event: dict) -> None:
        with self._lock:
            subscribers = list(self._subscribers.items())
        for queue, loop in subscribers:
            try:
                loop.call_soon_threadsafe(self._offer, queue, event)
            except RuntimeError:
                pass  # loop đã đóng trong lúc WebSocket của nó ngắt


_hub = EventHub()


def get_event_hub() -> EventHub:
    return _hub


def publish(kind: str, incident_id: str | None = None, *, proposal_id: str | None = None,
            database: Database | None = None, extra: dict | None = None) -> None:
    """Phát một sự kiện. `database`: pg_notify trong transaction đang mở của thread (hoặc transaction mới).
    `extra`: trường thêm (nhỏ, không ghi đè `type` / `incident_id` / `at`)."""
    if kind not in EVENT_TYPES:
        raise ValueError(f"loại sự kiện không hợp lệ: {kind}")
    event: dict = {"type": kind} if incident_id is None else {"type": kind, "incident_id": incident_id}
    event["at"] = datetime.now(UTC).isoformat()
    if proposal_id is not None:
        event["proposal_id"] = proposal_id
    if extra:
        event = {**extra, **event}
    if database is None:
        get_event_hub().publish(event)
    else:
        with database.transaction() as conn:
            conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, json.dumps(event)))


class PostgresEventBridge:
    """Connection LISTEN riêng (không lấy từ pool), tự nối lại khi mất kết nối."""

    def __init__(self, url: str, hub: EventHub):
        self._url = url
        self._hub = hub
        self._stop = threading.Event()
        self.ready = threading.Event()
        self._thread = threading.Thread(target=self._listen, name="incident-events", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _listen(self) -> None:
        while not self._stop.is_set():
            try:
                with psycopg.connect(
                    self._url, autocommit=True, connect_timeout=3, application_name="aiops-events"
                ) as conn:
                    conn.execute(f"LISTEN {CHANNEL}")
                    self._hub.publish({"type": "sync.required"})
                    self.ready.set()
                    while not self._stop.is_set():
                        for notification in conn.notifies(timeout=1):
                            try:
                                event = json.loads(notification.payload)
                                if isinstance(event, dict) and event.get("type") in EVENT_TYPES:
                                    self._hub.publish(event)
                            except (ValueError, TypeError):
                                logger.warning("Bỏ qua notification sự kiện hỏng")
            except psycopg.Error as exc:
                self.ready.clear()
                logger.warning("Mất kết nối LISTEN sự kiện (%s), nối lại", type(exc).__name__)
                self._stop.wait(1)
