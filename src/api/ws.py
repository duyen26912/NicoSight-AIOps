"""WebSocket đẩy sự kiện incident realtime cho dashboard (G3-20, PRD F3).

`WS /api/v1/ws`, cùng origin với dashboard, xác thực bằng cookie session hiện có (`itops_session`). Chỉ một chiều
server → client: frame là gợi ý "tải lại REST" (`incident.created`, `incident.updated`, `proposal.updated`,
`sync.required`), không mang log / bằng chứng / model, và socket không nhận lệnh nào (approve / execute vẫn chỉ qua
REST có audit). Client gửi bất kỳ frame nào → đóng 1008.

- Trước accept: cookie thiếu / sai / hết hạn / tài khoản bị khoá, hoặc Origin lạ → đóng 1008 (HTTP 403).
- Sau accept: `ready` (client tải lại REST để bù khoảng mất kết nối), rồi sự kiện từ `services/events.py`.
  Cookie được kiểm lại trước MỖI frame gửi, kể cả `heartbeat` (15 giây không có sự kiện).
- Gửi quá `SEND_TIMEOUT_SECONDS` (client treo) → đóng; ngắt kết nối thì huỷ task chờ và bỏ subscription.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from src.config import get_settings
from src.services import auth
from src.services.events import get_event_hub

logger = logging.getLogger("itops.api.ws")
router = APIRouter(tags=["realtime"])

HEARTBEAT_SECONDS = 15.0
SEND_TIMEOUT_SECONDS = 2.0
POLICY_VIOLATION = status.WS_1008_POLICY_VIOLATION


def _host_of(origin: str) -> str | None:
    """`netloc` của Origin (vd. `dashboard.example:8443`); None khi Origin hỏng / `null`."""
    try:
        parts = urlsplit(origin)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        return parts.netloc.lower()
    except ValueError:
        return None


def origin_allowed(websocket: WebSocket) -> bool:
    """Chặn Cross-Site WebSocket Hijacking: Origin của trình duyệt phải là chính dashboard (Host / X-Forwarded-Host
    do proxy chuyển tiếp) hoặc nằm trong CORS_ORIGINS. Client không phải trình duyệt (không gửi Origin) vẫn cần cookie."""
    origin = websocket.headers.get("origin")
    if origin is None:
        return True
    host = _host_of(origin)
    if host is None:
        return False
    hosts = {h.strip().lower() for h in (websocket.headers.get("x-forwarded-host") or "").split(",") if h.strip()}
    if websocket.headers.get("host"):
        hosts.add(websocket.headers["host"].lower())
    allowed = {o.strip().rstrip("/").lower() for o in get_settings().cors_origins.split(",") if o.strip()}
    return host in hosts or origin.rstrip("/").lower() in allowed


def _session_user(websocket: WebSocket):
    return auth.verify_session(websocket.cookies.get(auth.SESSION_COOKIE))


@router.websocket("/ws")
async def incident_events(websocket: WebSocket) -> None:
    if not origin_allowed(websocket) or _session_user(websocket) is None:
        await websocket.close(code=POLICY_VIOLATION)
        return
    await websocket.accept()
    with get_event_hub().subscribe() as queue:  # subscribe trước `ready`: không lỡ sự kiện ngay sau khi nối
        receiver = asyncio.create_task(websocket.receive())
        try:
            await _pump(websocket, queue, receiver)
        except (WebSocketDisconnect, RuntimeError):
            pass  # client đóng giữa chừng
        finally:
            receiver.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await receiver


async def _pump(websocket: WebSocket, queue: asyncio.Queue, receiver: asyncio.Task) -> None:
    if not await _send(websocket, {"type": "ready"}):
        return
    while True:
        getter = asyncio.create_task(queue.get())
        try:
            done, _ = await asyncio.wait({getter, receiver}, timeout=HEARTBEAT_SECONDS,
                                         return_when=asyncio.FIRST_COMPLETED)
        finally:
            if not getter.done():
                getter.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await getter
        if receiver in done:
            message = receiver.result()
            if message.get("type") != "websocket.disconnect":  # socket chỉ một chiều: không nhận lệnh
                await websocket.close(code=POLICY_VIOLATION)
            return
        frame = getter.result() if getter in done and not getter.cancelled() else {"type": "heartbeat"}
        if not await _send(websocket, frame):
            return


async def _send(websocket: WebSocket, frame: dict) -> bool:
    """Kiểm lại phiên rồi gửi. False = đã đóng (phiên hết hạn / bị khoá, hoặc client không nhận kịp)."""
    if _session_user(websocket) is None:
        await websocket.close(code=POLICY_VIOLATION)
        return False
    try:
        await asyncio.wait_for(websocket.send_json(frame), timeout=SEND_TIMEOUT_SECONDS)
    except TimeoutError:
        logger.info("WebSocket client chậm quá %ss, đóng kết nối", SEND_TIMEOUT_SECONDS)
        with contextlib.suppress(Exception):
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return False
    return True
