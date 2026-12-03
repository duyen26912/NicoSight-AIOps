"""Checkpointer chat có giới hạn (G5-12): `InMemorySaver` giữ session vô hạn nên bọc thêm số session tối đa + TTL.

- Mỗi lần chạm (`get_tuple` / `put` / `put_writes`, bản async của `InMemorySaver` gọi lại bản sync) đăng ký thread
  vào `_seen` (OrderedDict theo thời gian dùng gần nhất, mới nhất ở cuối).
- TTL kiểm khi ĐỌC: thread quá hạn bị xoá trước rồi mới chạm `last_access`, để một lần đọc không làm mới chính
  session đã hết hạn. Đầu `OrderedDict` luôn là thread cũ nhất nên quét quá hạn dừng ở phần tử đầu còn hạn.
- Vượt `max_sessions` → bỏ thread cũ nhất. `delete_thread` của langgraph quét toàn bộ `writes` / `blobs`
  (O(số key)), chấp nhận được với vài trăm session.
- State chỉ là tham chiếu dùng chung (`OrderedDict`, `Lock`): langgraph `with_allowlist` dùng `copy.copy` nông,
  nên không dùng biến đếm scalar.

Chỉ giữ trong bộ nhớ tiến trình: restart backend là mất session (xem docs/edge-cases.md).
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from langgraph.checkpoint.memory import InMemorySaver

from src.config import Settings, get_settings

__all__ = ["BoundedMemorySaver"]


class BoundedMemorySaver(InMemorySaver):
    def __init__(self, *, max_sessions: int = 500, ttl_s: float = 7200.0,
                 clock: Callable[[], float] = time.monotonic, **kwargs):
        super().__init__(**kwargs)
        self.max_sessions = max_sessions
        self.ttl_s = ttl_s
        self._clock = clock
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._lock = threading.Lock()

    @classmethod
    def from_settings(cls, settings: Settings | None = None, **kwargs) -> BoundedMemorySaver:
        s = settings or get_settings()
        return cls(max_sessions=s.chat_max_sessions, ttl_s=s.chat_session_ttl_minutes * 60.0, **kwargs)

    def _drop(self, thread_id: str) -> None:
        self.delete_thread(thread_id)
        self._seen.pop(thread_id, None)

    def _touch(self, thread_id: str) -> None:
        with self._lock:
            now = self._clock()
            # Quét quá hạn từ đầu (cũ nhất); dừng ở phần tử đầu tiên còn hạn. Gồm cả thread đang chạm: hết hạn
            # thì bị xoá rồi đăng ký lại như session mới.
            while self._seen:
                oldest, last = next(iter(self._seen.items()))
                if now - last <= self.ttl_s:
                    break
                self._drop(oldest)
            self._seen[thread_id] = now
            self._seen.move_to_end(thread_id)
            while len(self._seen) > self.max_sessions:
                self._drop(next(iter(self._seen)))

    @staticmethod
    def _tid(config) -> str:
        return str(config["configurable"]["thread_id"])

    def get_tuple(self, config):
        self._touch(self._tid(config))
        return super().get_tuple(config)

    def put(self, config, checkpoint, metadata, new_versions):
        self._touch(self._tid(config))
        return super().put(config, checkpoint, metadata, new_versions)

    def put_writes(self, config, writes, task_id, task_path=""):
        self._touch(self._tid(config))
        return super().put_writes(config, writes, task_id, task_path)
