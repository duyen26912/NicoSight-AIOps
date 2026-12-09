"""Thông báo incident ra kênh chat (G5-01, PRD E.7): chỉ thông báo, không có nút duyệt.

Duyệt / thực thi vẫn chỉ qua dashboard + HITL; kênh chat chỉ nhận tin đi (Slack Incoming Webhook), không nhận lệnh.

    IncidentService (đổi trạng thái) ─▶ IncidentNotice ─(sau commit)─▶ NotificationService.submit
      ─▶ lọc severity ─▶ thread nền ─▶ mỗi kênh (Notifier) gửi ─▶ audit `notification.send`

- Sự kiện: incident mới / nâng mức qua ngưỡng (`opened`, `escalated`), chẩn đoán xong (`diagnosed`: có đề xuất nháp),
  Uncertain (`uncertain`) hoặc đã rõ nguyên nhân nhưng không có thao tác an toàn (`no_action`, G5-19 / G5-20: cùng
  status `uncertain`, dashboard ghi "Cần người xử lý"), chờ Team Lead duyệt (`approval_requested`), kết thúc
  (`resolved`, `failed`).
- Severity: chỉ incident có severity ≥ `NOTIFY_MIN_SEVERITY` (mặc định `warning`). Incident mở ở mức thấp rồi nâng
  qua ngưỡng thì gửi `escalated` một lần.
- Channel riêng cho testing / production: Incoming Webhook gắn với đúng một channel, mỗi môi trường đặt
  `SLACK_WEBHOOK_URL` của channel mình (k3s: Secret aiops-notify, `make -C infra aiops-notify-secret`). Tin có nhãn
  `APP_ENV` để không nhầm môi trường.
- Nội dung: chỉ tóm tắt + link dashboard. Chuỗi đến từ alert / agent được escape (`& < >`, bỏ ký tự điều khiển,
  cắt ngắn) để không chèn mention `<!channel>`, link hay định dạng lạ; không gửi labels, log hay bằng chứng.
- Cắm kênh: mỗi kênh là một `Notifier` (tên + `send`), đăng ký trong `CHANNEL_FACTORIES`; `NOTIFY_CHANNELS` chọn kênh
  bật. Thêm Telegram = viết `TelegramNotifier` + factory, không đụng IncidentService.
- Gửi lỗi (mạng, 4xx / 5xx) chỉ ghi log + audit `error`, không bao giờ làm hỏng ingest / chẩn đoán / duyệt.
  URL webhook là bí mật: không ghi vào log hay audit.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from typing import Literal, Protocol
from urllib.parse import quote

import httpx

from src.config import Settings, get_settings

logger = logging.getLogger("itops.notify")

NoticeKind = Literal[
    "opened", "escalated", "diagnosed", "uncertain", "no_action", "approval_requested", "resolved", "failed"
]
SEVERITY_RANK = {"info": 0, "warning": 1, "error": 2, "critical": 3}
AUDIT_ACTION = "notification.send"
AUDIT_ACTOR = "system"
MAX_FIELD_CHARS = 200

TITLES: dict[str, str] = {
    "opened": "Incident mới",
    "escalated": "Incident nâng mức",
    "diagnosed": "Chẩn đoán xong: có đề xuất khắc phục",
    "uncertain": "Chẩn đoán Uncertain: giao SRE",
    "no_action": "Cần người xử lý: không có thao tác an toàn",
    "approval_requested": "Đề xuất chờ Team Lead duyệt",
    "resolved": "Incident kết thúc",
    "failed": "Khắc phục thất bại",
}
EMOJI: dict[str, str] = {
    "opened": ":rotating_light:",
    "escalated": ":arrow_double_up:",
    "diagnosed": ":mag:",
    "uncertain": ":grey_question:",
    "no_action": ":raising_hand:",
    "approval_requested": ":hourglass_flowing_sand:",
    "resolved": ":white_check_mark:",
    "failed": ":x:",
}
# Câu hướng dẫn ngắn ở chân card (context): ai làm gì, ở đâu.
HINTS: dict[str, str] = {
    "diagnosed": "SRE xem đề xuất rồi gửi duyệt trên dashboard",
    "uncertain": "SRE xử lý tiếp trên dashboard",
    "no_action": "SRE xử lý trên dashboard",
    "approval_requested": "Team Lead duyệt trên dashboard, hết hạn sau 15 phút",
    "failed": "SRE kiểm tra kết quả trên dashboard",
}
# Màu dải bên trái card (attachment `color`): đỏ = cần chú ý ngay, vàng = cần người, xanh dương = đã có đề xuất.
RED, AMBER, BLUE, PURPLE, GREEN = "#E01E5A", "#ECB22E", "#1D9BD1", "#8B5CF6", "#2EB67D"
COLORS: dict[str, str] = {
    "diagnosed": BLUE,
    "uncertain": AMBER,
    "no_action": AMBER,
    "approval_requested": PURPLE,
    "resolved": GREEN,
    "failed": RED,
}
CARD_SERVICES = 3  # số service hiện trên card, còn lại ghi "+N"
CARD_DETAIL_CHARS = 160


@dataclass(frozen=True)
class IncidentNotice:
    """Ảnh chụp incident lúc đổi trạng thái. IncidentService dựng dưới lock, gửi sau khi ghi thành công."""

    kind: NoticeKind
    incident_id: str
    severity: str
    status: str
    services: tuple[str, ...] = ()
    root_cause: str | None = None
    confidence: str | None = None
    alert_count: int = 0
    first_alert: str | None = None  # tên alert đầu tiên (từ nguồn alert: phải escape)
    message: str | None = None  # lý do / mô tả (có thể chứa nội dung từ alert hoặc agent: phải escape)
    previous_severity: str | None = None  # chỉ `escalated`
    at: datetime = field(default_factory=lambda: datetime.now(UTC))


# ---------------- an toàn nội dung ----------------
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def clean_text(value: object, limit: int = MAX_FIELD_CHARS) -> str:
    """Chuỗi một dòng, bỏ ký tự điều khiển, cắt ngắn. Chưa escape (mỗi kênh escape theo cú pháp của mình)."""
    text = _CONTROL.sub(" ", str(value)).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r" {2,}", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def slack_escape(value: object, limit: int = MAX_FIELD_CHARS) -> str:
    """Escape theo mrkdwn của Slack: `&`, `<`, `>` (chặn `<!channel>`, `<@U…>`, `<url|text>` từ dữ liệu alert)."""
    return clean_text(value, limit).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def incident_link(dashboard_url: str, incident_id: str) -> str | None:
    if not dashboard_url:
        return None
    return f"{dashboard_url.rstrip('/')}/incidents/{quote(incident_id, safe='')}"


# ---------------- kênh ----------------
class Notifier(Protocol):
    """Một kênh thông báo. `send` ném lỗi khi gửi không được (NotificationService bắt, ghi log + audit)."""

    name: str

    def send(self, notice: IncidentNotice) -> None: ...


class NotifyError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class SlackWebhookNotifier:
    """Slack Incoming Webhook: POST JSON (text + blocks). Không dùng block `actions` / nút: chỉ thông báo."""

    name = "slack"
    RETRY_STATUS = frozenset({429, 500, 502, 503, 504})

    def __init__(
        self,
        webhook_url: str,
        *,
        env: str,
        dashboard_url: str = "",
        timeout_s: float = 5.0,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        attempts: int = 2,
    ):
        if not webhook_url:
            raise ValueError("thiếu SLACK_WEBHOOK_URL")
        self._url = webhook_url
        self._env = env
        self._dashboard_url = dashboard_url
        self._client = client or httpx.Client(timeout=timeout_s, follow_redirects=False)
        self._sleep = sleep
        self._attempts = max(1, attempts)

    def payload(self, notice: IncidentNotice) -> dict:
        return format_slack(notice, env=self._env, dashboard_url=self._dashboard_url)

    def send(self, notice: IncidentNotice) -> None:
        body = self.payload(notice)
        last: NotifyError | None = None
        for attempt in range(self._attempts):
            try:
                response = self._client.post(self._url, json=body)
            except httpx.HTTPError as exc:  # không đưa exc vào message: có thể chứa URL webhook
                last = NotifyError(f"lỗi mạng ({type(exc).__name__})")
            else:
                if response.status_code < 300:
                    return
                last = NotifyError(f"HTTP {response.status_code}", response.status_code)
                if response.status_code not in self.RETRY_STATUS:
                    break
                if attempt + 1 < self._attempts:
                    self._sleep(_retry_after(response))
                continue
            if attempt + 1 < self._attempts:
                self._sleep(1.0)
        raise last or NotifyError("không gửi được")


def _retry_after(response: httpx.Response) -> float:
    try:
        return min(5.0, max(0.5, float(response.headers.get("retry-after", "1"))))
    except ValueError:
        return 1.0


def _card_color(notice: IncidentNotice) -> str:
    if notice.kind in COLORS:
        return COLORS[notice.kind]
    return RED if SEVERITY_RANK.get(notice.severity, 0) >= SEVERITY_RANK["error"] else AMBER  # opened / escalated


def _card_detail(notice: IncidentNotice) -> str | None:
    """Một dòng chi tiết: alert đầu tiên khi mở / nâng mức (message lúc đó chỉ lặp lại tiêu đề), còn lại là message."""
    if notice.kind in ("opened", "escalated"):
        return notice.first_alert
    return notice.message


def format_slack(notice: IncidentNotice, *, env: str, dashboard_url: str = "") -> dict:
    """Payload Slack dạng card: dòng tiêu đề (blocks) + attachment có dải màu theo sự kiện. Không có nút.

    ```
    :rotating_light: Incident mới · inc-1            ← link sang dashboard khi có DASHBOARD_URL
    ┃ cartservice · critical · 3 alert
    ┃ Nguyên nhân: cartservice (high)               ← khi đã chẩn đoán
    ┃ HighErrorRate                                   ← alert đầu tiên / lý do, một dòng
    ┃ testing · 2 Dec 03:04 · SRE xử lý trên dashboard
    ```
    """
    title = TITLES[notice.kind]
    env_label = slack_escape(env, 20)
    incident_id = slack_escape(notice.incident_id, 64)
    link = incident_link(dashboard_url, notice.incident_id)
    ref = f"<{link}|{incident_id}>" if link else f"`{incident_id}`"

    severity = slack_escape(notice.severity, 16)
    if notice.kind == "escalated" and notice.previous_severity:
        severity = f"{slack_escape(notice.previous_severity, 16)} → *{severity}*"
    services = ", ".join(f"*{slack_escape(s, 60)}*" for s in notice.services[:CARD_SERVICES])
    if len(notice.services) > CARD_SERVICES:
        services += f" +{len(notice.services) - CARD_SERVICES}"
    facts = [services or "—", severity]
    if notice.alert_count:
        facts.append(f"{notice.alert_count} alert")

    lines = [" · ".join(facts)]
    if notice.root_cause:
        verdict = f"Nguyên nhân: *{slack_escape(notice.root_cause, 60)}*"
        if notice.confidence:
            verdict += f" ({slack_escape(notice.confidence, 16)})"
        lines.append(verdict)
    if detail := _card_detail(notice):
        lines.append(f"_{slack_escape(detail, CARD_DETAIL_CHARS)}_")

    ts = int(notice.at.timestamp())
    utc = notice.at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    footer = [env_label, f"<!date^{ts}^{{date_short}} {{time}}|{utc}>"]  # Slack hiện theo giờ người xem
    if notice.kind in HINTS:
        footer.append(HINTS[notice.kind])

    text = f"[{env_label}] {title}: {incident_id} ({slack_escape(notice.severity, 16)})"
    return {
        "text": text,  # dòng xem trước trên thông báo đẩy
        "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": f"{EMOJI[notice.kind]} *{title}* · {ref}"}}],
        "attachments": [
            {
                "color": _card_color(notice),
                "fallback": text,
                "blocks": [
                    {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)}},
                    {"type": "context", "elements": [{"type": "mrkdwn", "text": " · ".join(footer)}]},
                ],
            }
        ],
        "unfurl_links": False,
        "unfurl_media": False,
    }


def _slack_from_settings(settings: Settings) -> Notifier | None:
    if not settings.slack_webhook_url:
        return None
    return SlackWebhookNotifier(
        settings.slack_webhook_url,
        env=settings.app_env,
        dashboard_url=settings.dashboard_url,
        timeout_s=settings.notify_timeout_seconds,
    )


# Tên kênh (NOTIFY_CHANNELS) → factory; factory trả None khi kênh chưa cấu hình. Telegram: thêm "telegram" ở đây.
CHANNEL_FACTORIES: dict[str, Callable[[Settings], Notifier | None]] = {
    "slack": _slack_from_settings,
}


def build_notifiers(settings: Settings) -> list[Notifier]:
    notifiers: list[Notifier] = []
    for name in (n.strip().lower() for n in settings.notify_channels.split(",")):
        if not name:
            continue
        factory = CHANNEL_FACTORIES.get(name)
        if factory is None:
            logger.warning("NOTIFY_CHANNELS: kênh '%s' chưa hỗ trợ, bỏ qua", name)
            continue
        notifier = factory(settings)
        if notifier is not None:
            notifiers.append(notifier)
    return notifiers


# ---------------- dịch vụ ----------------
AuditFn = Callable[[str, str, str | None, str, dict], None]
Runner = Callable[[Callable[[], None]], None]


def _audit(actor: str, action: str, target: str | None, outcome: str, detail: dict) -> None:
    from src.hitl.audit import get_audit_log  # import muộn: hitl → services, tránh vòng import

    get_audit_log().append(actor, action, target, outcome, detail)


class NotificationService:
    """Lọc severity rồi gửi nền qua từng kênh. `submit` không chặn, không ném lỗi."""

    def __init__(
        self,
        notifiers: list[Notifier],
        *,
        min_severity: str = "warning",
        audit: AuditFn | None = _audit,
        runner: Runner | None = None,
    ):
        self.notifiers = list(notifiers)
        self._min_rank = SEVERITY_RANK[min_severity]
        self._audit = audit
        self._executor: ThreadPoolExecutor | None = None
        self._lock = threading.Lock()
        self._runner = runner or self._background

    @property
    def enabled(self) -> bool:
        return bool(self.notifiers)

    def describe(self) -> str:
        """Dòng trạng thái lúc khởi động: tên kênh bật hoặc 'off'. Không lộ URL."""
        if not self.notifiers:
            return "off"
        min_sev = next(k for k, v in SEVERITY_RANK.items() if v == self._min_rank)
        return f"{', '.join(n.name for n in self.notifiers)} (severity ≥ {min_sev})"

    def should_send(self, notice: IncidentNotice) -> bool:
        rank = SEVERITY_RANK.get(notice.severity, 0)
        if notice.kind == "escalated":  # chỉ khi vừa vượt ngưỡng; đã ≥ ngưỡng lúc mở thì `opened` đã gửi
            previous = SEVERITY_RANK.get(notice.previous_severity or "info", 0)
            return previous < self._min_rank <= rank
        return rank >= self._min_rank

    def submit(self, notice: IncidentNotice) -> None:
        if not self.notifiers or not self.should_send(notice):
            return
        try:
            self._runner(lambda: self.deliver(notice))
        except Exception:
            logger.exception("Không xếp được thông báo %s cho %s", notice.kind, notice.incident_id)

    def submit_all(self, notices: list[IncidentNotice]) -> None:
        for notice in notices:
            self.submit(notice)

    def deliver(self, notice: IncidentNotice) -> None:
        """Gửi đồng bộ qua mọi kênh (chạy trong thread nền). Mỗi kênh một bản ghi audit."""
        for notifier in self.notifiers:
            detail: dict = {"incident_id": notice.incident_id, "event": notice.kind, "severity": notice.severity}
            outcome = "ok"
            try:
                notifier.send(notice)
            except Exception as exc:
                outcome = "error"
                detail["error"] = str(exc)[:200] if isinstance(exc, NotifyError) else type(exc).__name__
                if isinstance(exc, NotifyError) and exc.status_code is not None:
                    detail["status_code"] = exc.status_code
                logger.warning(
                    "Gửi thông báo %s của %s qua %s lỗi: %s",
                    notice.kind,
                    notice.incident_id,
                    notifier.name,
                    detail["error"],
                )
            if self._audit is not None:
                try:
                    self._audit(AUDIT_ACTOR, AUDIT_ACTION, notifier.name, outcome, detail)
                except Exception:
                    logger.exception("Không ghi được audit thông báo %s", notice.incident_id)

    def _background(self, fn: Callable[[], None]) -> None:
        with self._lock:
            if self._executor is None:  # 1 worker: giữ thứ tự tin của cùng incident
                self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="notify")
            executor = self._executor
        executor.submit(fn)

    def close(self, wait: bool = True) -> None:
        with self._lock:
            executor, self._executor = self._executor, None
        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=not wait)


@lru_cache
def get_notification_service() -> NotificationService:
    settings = get_settings()
    return NotificationService(build_notifiers(settings), min_severity=settings.notify_min_severity)
