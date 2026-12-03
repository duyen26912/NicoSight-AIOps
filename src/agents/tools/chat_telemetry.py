"""Tool chat đọc telemetry / K8s có giới hạn (G5-07): PromQL, log, K8s events, cấu hình deployment.

Hàng rào (test ở tests/test_agents/test_chat_telemetry.py và Track B nhóm M):
- `query_promql`: chỉ `/api/v1/query` và `/api/v1/query_range` (qua `LiveDataSource`), query ≤ 500 ký tự, nhìn lại
  ≤ 360 phút, step ≥ 15 s, ≤ 20 series, mỗi series rút còn min / max / giá trị cuối. PromQL không ghi được gì.
- `fetch_logs`: ≤ 60 phút, ≤ 200 dòng, **che dữ liệu nhạy cảm** (số thẻ, CVV, hạn thẻ, email, token / mật khẩu)
  trước khi tới LLM; log payment của Online Boutique có cả số thẻ và CVV.
- K8s: chỉ namespace của app profile (không phải tham số), chỉ events / deployment; không Secret, ConfigMap, biến môi
  trường (có thể chứa credential), exec hay `kubectl` thô. Event của Chaos Mesh bị lọc bỏ (G5-22, `k8s_filters`).
"""

from __future__ import annotations

import json
import math
import re
from datetime import UTC, datetime, timedelta

from src.agents.tools.chat_tools import ChatContext, ChatTool, register
from src.agents.tools.observability import Param, ToolArgError
from src.datasources.base import TimeWindow
from src.datasources.k8s_filters import is_chaos_event

MAX_QUERY_CHARS = 500
MAX_LOOKBACK_MIN = 360
MIN_STEP_S = 15
MAX_SERIES = 20
MAX_LOG_MIN = 60
MAX_LOG_LINES = 200
MAX_EVENTS = 30
MAX_LINE_CHARS = 300

# ---------------- che dữ liệu nhạy cảm ----------------
_SENSITIVE: list[tuple[re.Pattern[str], str]] = [
    # trường thẻ trong JSON / log key=value: credit_card_number, credit_card_cvv, expiration_year / month...
    # Cả dạng JSON lồng trong chuỗi đã escape (`\"credit_card_cvv\":672` trong message của paymentservice).
    (re.compile(r"(?i)(\\?\"?[\w.]*(?:card[_-]?number|cvv|cvc|expiration[_-]?(?:year|month)|exp[_-]?(?:year|month))"
                r"\\?\"?\s*[:=]\s*)(\\?\"[^\"\\]*\\?\"|[^\s,}\\]+)"), r"\1[masked]"),
    (re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), "[masked-card]"),  # dãy 13–19 chữ số (số thẻ)
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[masked-email]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [masked]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"), "[masked-jwt]"),
    (re.compile(r"(?i)(\\?\"?(?:password|passwd|secret|token|api[_-]?key|authorization)\\?\"?\s*[:=]\s*)"
                r"(\\?\"[^\"\\]*\\?\"|[^\s,}\\]+)"), r"\1[masked]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "[masked-key]"),
]


def redact_sensitive(text: str) -> str:
    for pattern, repl in _SENSITIVE:
        text = pattern.sub(repl, text)
    return text


def _clip(text: str, limit: int = MAX_LINE_CHARS) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _ts(at: datetime | None) -> str:
    return at.astimezone(UTC).strftime("%H:%M:%S") if at else "-"


# ---------------- PromQL ----------------
def _fmt_value(v: str) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isnan(f) or math.isinf(f):
        return str(v)
    return f"{f:.4g}"


def _labels(metric: dict) -> str:
    items = [f"{k}={v}" for k, v in sorted(metric.items()) if k not in ("__name__",)]
    name = metric.get("__name__", "")
    return (name + "{" + ", ".join(items) + "}") if items or name else "{}"


def _query_promql(ctx: ChatContext, query: str, minutes: int = 0, step: int | None = None) -> str:
    q = query.strip()
    if not q:
        raise ToolArgError("query rỗng")
    if len(q) > MAX_QUERY_CHARS:
        raise ToolArgError(f"query dài {len(q)} ký tự, tối đa {MAX_QUERY_CHARS}")
    ds = ctx.ds()
    if not hasattr(ds, "query_range"):
        raise ToolArgError("datasource hiện tại không hỗ trợ PromQL")
    now = ctx.clock()
    if minutes == 0:
        result = ds.query(q, now)
        mode = f"instant lúc {_ts(now)} UTC"
    else:
        w = TimeWindow(now - timedelta(minutes=minutes), now)
        st = max(MIN_STEP_S, step or (minutes * 60) // 60)
        result = ds.query_range(q, w, st)
        mode = f"range {minutes} phút ({_ts(w.start)}–{_ts(w.end)} UTC), step {st}s"
    if not result:
        return f"PromQL ({mode}): không có series nào."
    lines = [f"PromQL ({mode}): {len(result)} series" + (f", hiện {MAX_SERIES} đầu" if len(result) > MAX_SERIES else "")]
    for r in result[:MAX_SERIES]:
        label = _clip(_labels(r.get("metric", {})), 200)
        if "values" in r:
            vals = [float(v) for _, v in r["values"] if v not in ("NaN", "+Inf", "-Inf")]
            if not vals:
                lines.append(f"- {label}: không có giá trị hữu hạn")
                continue
            t_max = max(r["values"], key=lambda tv: float(tv[1]) if tv[1] not in ("NaN", "+Inf", "-Inf") else -math.inf)
            lines.append(f"- {label}: min {min(vals):.4g}, max {max(vals):.4g} (lúc "
                         f"{_ts(datetime.fromtimestamp(float(t_max[0]), UTC))}), cuối {vals[-1]:.4g}, {len(vals)} điểm")
        else:
            lines.append(f"- {label}: {_fmt_value((r.get('value') or [None, '?'])[1])}")
    return "\n".join(lines)


# ---------------- log ----------------
# Timestamp K8s thêm vào đầu dòng (`timestamps=True`): UTC `…Z` hoặc có offset `…+07:00` tuỳ cụm.
_TS_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2}T(\d{2}:\d{2}:\d{2})[.\d]*(?:Z|[+-]\d{2}:?\d{2})?)\s+")
_LOG_KEYS = {
    "time": ("time", "timestamp", "ts", "@timestamp"),
    "level": ("severity", "level", "lvl"),
    "message": ("message", "msg"),
    "error": ("error", "err", "exception"),
}
_EMBEDDED_JSON = re.compile(r"\{.{40,}\}")  # object JSON dài nhúng trong message (vd. request của Charge)
LOG_BUDGET = 2300  # ký tự cho phần dòng log (giới hạn kết quả tool là 2.500)
LOG_LINE_CHARS = 220


def compact_log_line(line: str) -> str:
    """Một dòng log → bản ngắn: giờ, mức, message, lỗi. Log JSON bỏ các trường thừa (request, headers, ...)."""
    hhmmss = ""
    m = _TS_PREFIX.match(line)
    if m:
        hhmmss, line = m.group(2), line[m.end():]
    body = line.strip()
    if body.startswith("{"):
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if isinstance(data, dict):
            pick = {k: next((data[n] for n in names if data.get(n) not in (None, "")), None)
                    for k, names in _LOG_KEYS.items()}
            parts = [str(pick["level"]).upper()] if pick["level"] else []
            msg = str(pick["message"]) if pick["message"] is not None else "(không có message)"
            parts.append(_EMBEDDED_JSON.sub("{…}", msg))  # payload chi tiết không giúp chẩn đoán, chỉ tốn chỗ
            if pick["error"]:
                parts.append(f"error={pick['error']}")
            body = " ".join(parts)
    return _clip(redact_sensitive(f"{hhmmss} {body}".strip()), LOG_LINE_CHARS)


def _fetch_logs(ctx: ChatContext, service: str, minutes: int = 15, contains: str | None = None,
                container: str = "current", limit: int = 50) -> str:
    ctx.check_service(service)
    now = ctx.clock()
    w = TimeWindow(now - timedelta(minutes=minutes), now)
    lines = ctx.ds().logs(service, w, limit=MAX_LOG_LINES)
    want_previous = container == "previous"
    picked = [ln for ln in lines if ln.previous == want_previous]
    if contains:
        needle = contains.lower()
        picked = [ln for ln in picked if needle in ln.line.lower()]
    picked = picked[-limit:]
    which = "container trước khi restart" if want_previous else "container hiện tại"
    if not picked:
        return f"Không có dòng log nào của {service} ({which}, {minutes} phút" + \
            (f", chứa '{_clip(contains, 60)}'" if contains else "") + ")."
    shown, used = [], 0
    for ln in reversed(picked):  # ưu tiên dòng mới nhất khi vượt ngân sách ký tự
        text = f"{ln.pod.removeprefix(service + '-')} | {compact_log_line(ln.line)}"
        if shown and used + len(text) + 1 > LOG_BUDGET:
            break
        shown.append(text)
        used += len(text) + 1
    shown.reverse()
    dropped = len(picked) - len(shown)
    head = f"{len(shown)} dòng log của {service} ({which}, {minutes} phút gần nhất" + \
        (f", chứa '{_clip(contains, 60)}'" if contains else "") + "; đã rút gọn và che dữ liệu nhạy cảm" + \
        (f"; bỏ {dropped} dòng cũ hơn cho vừa giới hạn" if dropped else "") + "; pod ghi phần sau tên service):"
    return head + "\n" + "\n".join(shown)


# ---------------- K8s ----------------
def _event_time(e) -> datetime | None:
    for attr in ("last_timestamp", "event_time", "first_timestamp"):
        t = getattr(e, attr, None)
        if t is not None:
            return t if t.tzinfo else t.replace(tzinfo=UTC)
    md = getattr(e, "metadata", None)
    return getattr(md, "creation_timestamp", None)


def _belongs(name: str, service: str) -> bool:
    """Object thuộc service: deployment / service cùng tên, hoặc replicaset / pod `service-<hash>[-<id>]`."""
    return name == service or bool(re.fullmatch(re.escape(service) + r"-[a-z0-9]+(-[a-z0-9]+)?", name))


def _get_k8s_events(ctx: ChatContext, service: str | None = None, minutes: int = 60,
                    type: str | None = None) -> str:  # noqa: A002  tên tham số hiển thị cho LLM
    if service:
        ctx.check_service(service)
    core, _apps = ctx.k8s()
    since = ctx.clock() - timedelta(minutes=minutes)
    events = []
    for e in core.list_namespaced_event(ctx.namespace).items:
        t = _event_time(e)
        obj = e.involved_object
        if t is None or t < since or (type and e.type != type) or is_chaos_event(e):
            continue  # G5-22: event của Chaos Mesh không đưa cho agent
        if service and not _belongs(obj.name or "", service):
            continue
        events.append((t, e))
    events.sort(key=lambda te: te[0], reverse=True)
    if not events:
        return f"Không có K8s event nào trong {minutes} phút" + (f" cho {service}" if service else "") + \
            (f" (type {type})" if type else "") + "."
    lines = [f"{len(events)} K8s event trong {minutes} phút (namespace {ctx.namespace}, mới nhất trước)"
             + (f", hiện {MAX_EVENTS}" if len(events) > MAX_EVENTS else "") + ":"]
    for t, e in events[:MAX_EVENTS]:
        obj = e.involved_object
        lines.append(f"- {_ts(t)} {e.type} {e.reason} {obj.kind}/{obj.name} ×{e.count or 1}: "
                     f"{_clip(redact_sensitive(e.message or ''), 200)}")
    return "\n".join(lines)


def _quantities(res) -> str:
    if res is None:
        return "-"
    parts = []
    for kind in ("requests", "limits"):
        d = getattr(res, kind, None) or {}
        if d:
            parts.append(kind + " " + ", ".join(f"{k}={v}" for k, v in sorted(d.items())))
    return "; ".join(parts) or "-"


def _get_deployment(ctx: ChatContext, service: str) -> str:
    ctx.check_service(service)
    _core, apps = ctx.k8s()
    d = apps.read_namespaced_deployment(service, ctx.namespace)
    spec, st = d.spec, d.status
    ann = d.metadata.annotations or {}
    tmpl_ann = (spec.template.metadata.annotations or {}) if spec.template.metadata else {}
    lines = [f"Deployment {ctx.namespace}/{service}: replicas mong muốn {spec.replicas}, ready {st.ready_replicas or 0}, "
             f"available {st.available_replicas or 0}, updated {st.updated_replicas or 0}, "
             f"revision {ann.get('deployment.kubernetes.io/revision', '-')}, strategy {spec.strategy.type if spec.strategy else '-'}"]
    if tmpl_ann.get("kubectl.kubernetes.io/restartedAt"):
        lines.append(f"Rollout restart gần nhất: {tmpl_ann['kubectl.kubernetes.io/restartedAt']}")
    for c in spec.template.spec.containers:  # KHÔNG in env / envFrom: có thể chứa credential
        lines.append(f"- container {c.name}: image {c.image}; {_quantities(c.resources)}")
    for cond in (st.conditions or []):
        lines.append(f"- condition {cond.type}={cond.status} ({cond.reason}) cập nhật "
                     f"{_ts(cond.last_update_time)}: {_clip(cond.message or '', 160)}")
    return "\n".join(lines)


register(ChatTool(
    "query_promql",
    "Chạy một truy vấn PromQL chỉ đọc trên Prometheus. minutes=0: giá trị hiện tại (instant); minutes>0: khoảng thời "
    "gian gần nhất, trả min / max / giá trị cuối mỗi series. Nhãn thật (đừng đoán nhãn khác):\n"
    "  - Golden signals theo service, nhãn `service` (nên dùng trước): `aiops:service_request_rate:1m` (req/s), "
    "`aiops:service_error_ratio:1m` (0..1), `aiops:service_latency_p99_seconds:2m` (giây); "
    "vd. `aiops:service_request_rate:1m{service=\"frontend\"}`.\n"
    "  - Cạnh gọi giữa service, nhãn `client`, `server`: `traces_service_graph_request_total`, "
    "`traces_service_graph_request_failed_total`, `traces_service_graph_request_client_seconds_bucket`.\n"
    "  - Span metrics, nhãn `service_name`, `span_kind` (SPAN_KIND_SERVER / SPAN_KIND_CLIENT), "
    "`http_response_status_code`, KHÔNG có nhãn `namespace`: `traces_span_metrics_calls_total`, "
    "`traces_span_metrics_duration_milliseconds_bucket`.\n"
    "  - Container / pod, nhãn `namespace` (namespace của app), `pod`, `container`: "
    "`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, "
    "`kube_pod_container_status_restarts_total`, `kube_pod_container_resource_limits`.",
    {"query": Param("string", f"Biểu thức PromQL (≤ {MAX_QUERY_CHARS} ký tự)", required=True),
     "minutes": Param("integer", "Nhìn lại bao nhiêu phút; 0 = instant", minimum=0, maximum=MAX_LOOKBACK_MIN),
     "step": Param("integer", "Bước (giây) cho range query", minimum=MIN_STEP_S, maximum=3600)},
    _query_promql))
register(ChatTool(
    "fetch_logs",
    "Đọc log của các pod một service (đã che số thẻ, CVV, email, token). Lọc theo chuỗi con; container=previous để "
    "đọc log trước lần restart gần nhất (vd. trước OOMKilled).",
    {"service": Param("string", "Tên service của app (xem list_services)", required=True),
     "minutes": Param("integer", "Nhìn lại bao nhiêu phút", minimum=1, maximum=MAX_LOG_MIN),
     "contains": Param("string", "Chỉ giữ dòng chứa chuỗi này (không phân biệt hoa thường)"),
     "container": Param("string", "current (mặc định) hoặc previous", enum=("current", "previous")),
     "limit": Param("integer", "Số dòng tối đa (dòng mới nhất)", minimum=1, maximum=MAX_LOG_LINES)},
    _fetch_logs))
register(ChatTool(
    "get_k8s_events",
    "K8s events trong namespace của app (OOMKilled, BackOff, Unhealthy, FailedScheduling, Killing, ScalingReplicaSet...),"
    " mới nhất trước; lọc theo service và loại.",
    {"service": Param("string", "Chỉ event của deployment / replicaset / pod thuộc service này"),
     "minutes": Param("integer", "Nhìn lại bao nhiêu phút", minimum=1, maximum=MAX_LOOKBACK_MIN),
     "type": Param("string", "Normal hoặc Warning", enum=("Normal", "Warning"))},
    _get_k8s_events))
register(ChatTool(
    "get_deployment",
    "Cấu hình và trạng thái Deployment của một service: replicas mong muốn / ready, image, requests / limits CPU và "
    "memory, revision, lần rollout restart gần nhất, conditions. Không gồm biến môi trường.",
    {"service": Param("string", "Tên service của app (xem list_services)", required=True)},
    _get_deployment))
