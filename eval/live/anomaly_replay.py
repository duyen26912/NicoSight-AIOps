"""Chạy lại detector bất thường (G4-01) trên lịch sử Prometheus của cluster TESTING để chọn mặc định live.

Ticket G4-01 không có bước này: đây là CÁCH CHỌN mặc định live (z, k, rel_floor), bổ sung cho fit offline RCAEval
(`eval/bench/anomaly_fit.py`, dữ liệu latency p90 1 s khác live p99 `:2m`). Kết quả chỉ để tham khảo cho CP5b; mặc
định live (`src/config.py`) KHÔNG đổi ở đây.

Hai bước, đều CHỈ ĐỌC:

    # 1) trên node testing (k3s-docker), stdlib only: tải lịch sử về file cache
    python3 eval/live/anomaly_replay.py fetch --out /tmp/replay-cache.json.gz [--prom http://127.0.0.1:30090]
    # 2) ở máy có venv của repo: chạy lại vòng live trên cache, lưới z × k × rel_floor × sàn request lỗi (--grid-*)
    python eval/live/anomaly_replay.py replay --cache replay-cache.json.gz [--chaos events.jsonl ...] [--jobs 8]

`fetch` lấy, cho toàn bộ retention (mặc định 3 ngày), bước 15 s như live: 3 recording rule `aiops:*`
(`GOLDEN_SIGNAL_QUERIES` của `src/datasources/live.py`, mọi service), `ALERTS` đang firing (bước 30 s), thời điểm tạo
pod và restart container trong namespace app (kube-state-metrics). Từ chối chạy nếu tên node có "prod".

`replay` lái chính `AnomalyMonitor` (`src/services/anomaly_monitor.py`) bằng đồng hồ giả, mỗi 30 s một chu kỳ; datasource
giả trả mẫu 15 s trong cửa sổ monitor hỏi, nên resample 30 s, baseline 45 phút, đóng băng baseline khi firing, kẹp 3 h,
`resolve_cycles`, giới hạn alert mỗi chu kỳ đều là code live. Khác live: (1) `rel_floor` không có trong `Settings`, nên
script gán `AnomalyParams` trực tiếp (chọn rel_floor > 0 cho live sẽ cần thêm setting); (2) mẫu luôn bước 15 s, kể cả
khi live nới bước cho cửa sổ dài (thực tế `_MAX_POINTS` giữ 15 s tới cửa sổ 3 h); (3) không chẩn đoán, không DB;
(4) mô phỏng người trực resolve tay cặp kẹt firing (baseline bị kẹp 3 h cắt) và cặp bật trong khoảng loại trừ khi
khoảng đó hết, xem `replay`.

Giờ yên tĩnh = chu kỳ có dữ liệu, ngoài các khoảng loại: chaos (`--chaos`: events.jsonl của `run_bench.py`, file nhãn
`CHAOS_LABELS_PATH`, hoặc list JSON có `started_at`), tạo pod / restart (deploy, rollout, crash). Khoảng có alert
Alertmanager KHÔNG loại mà đếm riêng. Báo động anomaly không trùng alert rule nào (cùng service, ±5 phút) được liệt kê
để người xem tay.
"""

from __future__ import annotations

import argparse
import bisect
import contextlib
import gzip
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "eval/results"

# Bản sao của `src.datasources.live.GOLDEN_SIGNAL_QUERIES` để `fetch` chạy bằng stdlib trên node (live.py cần httpx);
# test giữ hai bản bằng nhau.
GOLDEN_SIGNAL_QUERIES: dict[str, str] = {
    "request_rate": "aiops:service_request_rate:1m",
    "error_ratio": "aiops:service_error_ratio:1m",
    "latency_p99_seconds": "aiops:service_latency_p99_seconds:2m",
}
PROM = "http://127.0.0.1:30090"  # NodePort Prometheus testing, hỏi từ chính node
NAMESPACE = "boutique"
STEP_S = 15
CHUNK = timedelta(hours=12)  # 2 880 điểm / truy vấn, dưới giới hạn 11 000 của Prometheus
ALERTS_QUERY = 'ALERTS{alertstate="firing",alertname!~"Watchdog|InfoInhibitor"}'
POD_CREATED_QUERY = f'kube_pod_created{{namespace="{NAMESPACE}"}}'
RESTART_QUERY = f'increase(kube_pod_container_status_restarts_total{{namespace="{NAMESPACE}"}}[2m]) > 0'

GRID_Z = (3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 15.0, 20.0)  # Settings.anomaly_z_threshold le=20
GRID_K = (2, 3)
GRID_R = (0.0, 0.5, 1.0, 2.0)
GRID_FLOOR = (0.0,)  # AnomalyParams.min_failed_per_min (request lỗi / phút cho error_ratio)
INTERVAL_S = 30
BASELINE_MIN = 45
RESOLVE_CYCLES = 4
MAX_ALERTS = 5
CHAOS_TTL = timedelta(minutes=10)
MATCH = timedelta(minutes=5)  # báo động anomaly "trùng rule" nếu rule cùng service firing trong ±5 phút

_POD_SUFFIX = re.compile(r"-[a-z0-9]{6,10}-[a-z0-9]{5}$")
_STS_SUFFIX = re.compile(r"-\d+$")


# ---------------------------------------------------------------- tiện ích thời gian / khoảng

def _ts(x: str | float | datetime) -> datetime:
    if isinstance(x, datetime):
        return x if x.tzinfo else x.replace(tzinfo=UTC)
    if isinstance(x, int | float):
        return datetime.fromtimestamp(float(x), UTC)
    return _ts(datetime.fromisoformat(x.replace("Z", "+00:00")))


def merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def inside(t: datetime, merged: list[tuple[datetime, datetime]]) -> bool:
    i = bisect.bisect_right(merged, (t, datetime.max.replace(tzinfo=UTC))) - 1
    return i >= 0 and merged[i][0] <= t < merged[i][1]


def poisson_ci95(k: int) -> tuple[float, float]:
    """Khoảng tin cậy 95 % chính xác (Garwood) của kỳ vọng Poisson khi đếm được k."""
    def cdf(n: int, mu: float) -> float:  # P(X ≤ n), pmf tính trong log-space (exp(−mu) tràn dưới khi mu > ~745)
        if mu <= 0:
            return 1.0
        lm = math.log(mu)
        return min(1.0, math.fsum(math.exp(i * lm - mu - math.lgamma(i + 1)) for i in range(n + 1)))

    def solve(f, lo: float, hi: float) -> float:  # f giảm theo mu, tìm f(mu) = 0
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
        return (lo + hi) / 2

    hi = max(10.0, 4.0 * k + 10)
    upper = solve(lambda mu: cdf(k, mu) - 0.025, 0.0, hi)
    lower = 0.0 if k == 0 else solve(lambda mu: 0.025 - (1 - cdf(k - 1, mu)), 0.0, hi)
    return lower, upper


def service_of(labels: dict) -> str | None:
    """Service của một chuỗi alert: `deployment` > `statefulset` > tên pod bỏ hậu tố ReplicaSet / StatefulSet >
    `service`. None nếu không có nhãn nào (vd alert cấp cluster).

    `service` đứng cuối vì alert lấy từ cAdvisor / kube-state-metrics mang nhãn `service` của TARGET scrape
    (vd `kps-kubelet`), không phải service app; rule golden signal gom theo `service` nên không có `pod`."""
    if labels.get("deployment"):
        return labels["deployment"]
    if labels.get("statefulset"):
        return labels["statefulset"]
    pod = labels.get("pod")
    if pod:
        return _POD_SUFFIX.sub("", pod) if _POD_SUFFIX.search(pod) else _STS_SUFFIX.sub("", pod)
    return labels.get("service") or None


# ---------------------------------------------------------------- fetch (stdlib, chạy trên node)

def _get(prom: str, path: str, params: dict, opener=urllib.request.urlopen) -> dict:
    url = prom.rstrip("/") + path + "?" + urllib.parse.urlencode(params)
    with opener(url, timeout=60) as r:
        body = json.loads(r.read())
    if body.get("status") != "success":
        raise RuntimeError(f"Prometheus {path}: {body.get('error', body)}")
    return body["data"]


def query_range(prom: str, query: str, start: datetime, end: datetime, step: int, opener=urllib.request.urlopen
                ) -> list[dict]:
    """Range query theo từng khúc `CHUNK`, gộp theo bộ nhãn, bỏ điểm trùng ở mép khúc. Trả [{metric, values}]."""
    series: dict[tuple, dict] = {}
    t = start
    while t < end:
        stop = min(t + CHUNK, end)
        data = _get(prom, "/api/v1/query_range", {"query": query, "start": t.timestamp(), "end": stop.timestamp(),
                                                  "step": step}, opener)
        for r in data["result"]:
            key = tuple(sorted(r["metric"].items()))
            s = series.setdefault(key, {"metric": r["metric"], "values": {}})
            for ts, v in r.get("values", []):
                s["values"][float(ts)] = v
        t = stop
    return [{"metric": s["metric"], "values": sorted(s["values"].items())} for s in series.values()]


def check_cluster(prom: str, opener=urllib.request.urlopen) -> list[str]:
    """Tên node của cluster mà Prometheus này giám sát; dừng nếu có node prod."""
    nodes = sorted({r["metric"].get("node", "") for r in
                    _get(prom, "/api/v1/query", {"query": "kube_node_info"}, opener)["result"]})
    if not nodes or any("prod" in n.lower() for n in nodes):
        raise SystemExit(f"Từ chối: node {nodes} không phải cluster testing")
    return nodes


def fetch(prom: str, start: datetime, end: datetime, out: Path, opener=urllib.request.urlopen) -> dict:
    nodes = check_cluster(prom, opener)
    series = []
    for signal, rule in GOLDEN_SIGNAL_QUERIES.items():
        for r in query_range(prom, rule, start, end, STEP_S, opener):
            svc = r["metric"].get("service")
            vals = [[t, float(v)] for t, v in r["values"] if v not in ("NaN", "+Inf", "-Inf")]
            if svc and vals:
                series.append({"service": svc, "signal": signal, "values": vals})
    alerts = []
    for r in query_range(prom, ALERTS_QUERY, start, end, INTERVAL_S, opener):
        alerts.append({"labels": r["metric"], "ts": [t for t, _ in r["values"]]})
    # Mỗi pod (theo uid: pod StatefulSet tạo lại giữ tên) một lần tạo; bước 60 s để không sót pod sống ngắn.
    created: dict[str, dict] = {}
    for r in query_range(prom, POD_CREATED_QUERY, start, end, 60, opener):
        uid = r["metric"].get("uid") or r["metric"].get("pod", "")
        for _, v in r["values"]:
            created.setdefault(f"{uid}:{v}", {"pod": r["metric"].get("pod", ""), "uid": uid, "ts": float(v)})
    created = sorted(created.values(), key=lambda c: c["ts"])
    restarts = []
    for r in query_range(prom, RESTART_QUERY, start, end, 60, opener):
        restarts.append({"pod": r["metric"].get("pod", ""), "ts": [t for t, _ in r["values"]]})
    cache = {"prometheus": prom, "nodes": nodes, "namespace": NAMESPACE, "start": start.isoformat(),
             "end": end.isoformat(), "step_s": STEP_S, "fetched": datetime.now(UTC).isoformat(timespec="seconds"),
             "queries": {"golden": GOLDEN_SIGNAL_QUERIES, "alerts": ALERTS_QUERY, "pod_created": POD_CREATED_QUERY,
                         "restarts": RESTART_QUERY},
             "series": series, "alerts": alerts, "pod_created": created, "restarts": restarts}
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump(cache, f)
    return cache


_UNITS = {"y": 365 * 86400, "w": 7 * 86400, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_retention(value: str) -> timedelta:
    """Duration Prometheus (vd `3d`, `2d12h`, `1w`). Không đọc được hoặc = 0 (chỉ giới hạn theo dung lượng) →
    SystemExit có thông báo, để người chạy truyền `--hours` thay vì âm thầm lấy 3 ngày."""
    parts = re.findall(r"(\d+)(ms|[ywdhms])", value or "")
    if not parts or "".join(n + u for n, u in parts) != value:
        raise SystemExit(f"Không đọc được storage.tsdb.retention.time = {value!r}; truyền --hours")
    secs = sum(int(n) * (0.001 if u == "ms" else _UNITS[u]) for n, u in parts)
    if secs <= 0:
        raise SystemExit(f"storage.tsdb.retention.time = {value!r} (không giới hạn theo thời gian); truyền --hours")
    return timedelta(seconds=secs)


def retention_start(prom: str, end: datetime, opener=urllib.request.urlopen) -> datetime:
    flags = _get(prom, "/api/v1/status/flags", {}, opener)
    value = flags.get("storage.tsdb.retention.time", "")
    span = parse_retention(value)
    print(f"retention {value} → từ {(end - span).isoformat()}")
    return end - span


# ---------------------------------------------------------------- khoảng loại / chaos

def load_chaos(paths: list[Path]) -> list[dict]:
    """Lần tiêm chaos từ events.jsonl của run_bench (`event` = injected, `chaos` = ChaosRun), file nhãn
    `CHAOS_LABELS_PATH` (mỗi dòng một ChaosRun), hoặc list JSON. Mỗi mục cần `started_at`; khử trùng theo `id`."""
    runs: dict[str, dict] = {}
    for p in paths:
        text = p.read_text(encoding="utf-8").strip()
        if not text:
            continue
        items = json.loads(text) if text.startswith("[") else [json.loads(x) for x in text.splitlines() if x.strip()]
        for it in items:
            run = it.get("chaos") if isinstance(it.get("chaos"), dict) else it
            if "event" in it and it["event"] != "injected":
                continue
            if not run.get("started_at"):
                continue
            start = _ts(run["started_at"])
            end = _ts(run["expires_at"]) if run.get("expires_at") else start + CHAOS_TTL
            key = run.get("id") or f"{start.isoformat()}:{run.get('target')}"
            runs[key] = {"id": key, "start": start, "end": end, "target": run.get("target"),
                         "scenario": run.get("scenario"), "fault_type": run.get("fault_type")}
    return sorted(runs.values(), key=lambda r: r["start"])


def exclusions(cache: dict, chaos: list[dict], pad: timedelta) -> dict[str, list[tuple[datetime, datetime]]]:
    """Khoảng loại khỏi giờ yên tĩnh: chaos [start, end + pad]; tạo pod / restart [t − 1 phút, t + pad]."""
    lo, hi = _ts(cache["start"]), _ts(cache["end"])
    pods = [_ts(c["ts"]) for c in cache["pod_created"]]
    rst = [_ts(t) for r in cache["restarts"] for t in r["ts"]]
    one = timedelta(minutes=1)
    return {
        "chaos": merge([(c["start"], c["end"] + pad) for c in chaos]),
        "pod_created": merge([(t - one, t + pad) for t in pods if lo - pad <= t <= hi]),
        "restart": merge([(t - one, t + pad) for t in rst]),
    }


def alert_intervals(cache: dict) -> list[dict]:
    """Mỗi chuỗi ALERTS → các khoảng firing liền (khe > 2 bước thì tách)."""
    out = []
    for a in cache["alerts"]:
        ts = sorted(_ts(t) for t in a["ts"])
        if not ts:
            continue
        s = prev = ts[0]
        for t in ts[1:] + [None]:
            if t is None or t - prev > timedelta(seconds=2 * INTERVAL_S):
                out.append({"alertname": a["labels"].get("alertname"), "service": service_of(a["labels"]),
                            "severity": a["labels"].get("severity"), "start": s,
                            "end": prev + timedelta(seconds=INTERVAL_S)})
                if t is not None:
                    s = t
            if t is not None:
                prev = t
    return sorted(out, key=lambda x: x["start"])


# ---------------------------------------------------------------- replay (lái AnomalyMonitor thật)

class HistoryDataSource:
    """Datasource giả: `metrics(window)` trả mẫu 15 s của cache trong [start, end], như `LiveDataSource.metrics`."""

    def __init__(self, cache: dict):
        from src.datasources.base import MetricSeries, Sample

        self._ms, self._sample = MetricSeries, Sample
        self._series = []
        for s in cache["series"]:
            vals = sorted((float(t), float(v)) for t, v in s["values"])
            self._series.append((s["service"], s["signal"], [t for t, _ in vals], [v for _, v in vals]))

    def metrics(self, window, services=None):
        a, b = window.start.timestamp(), window.end.timestamp()
        out = []
        for svc, sig, ts, vs in self._series:
            i, j = bisect.bisect_left(ts, a), bisect.bisect_right(ts, b)
            if i < j:
                out.append(self._ms(svc, sig, [self._sample(datetime.fromtimestamp(ts[n], UTC), vs[n])
                                               for n in range(i, j)]))
        return out

    def span(self) -> tuple[datetime, datetime]:
        firsts = [ts[0] for *_, ts, _ in self._series]
        lasts = [ts[-1] for *_, ts, _ in self._series]
        return _ts(min(firsts)), _ts(max(lasts))

    def fresh(self, t: datetime) -> bool:
        """Có chuỗi nào có mẫu trong [t − 60 s, t] (điều kiện monitor đánh giá chuỗi đó)."""
        a, b = (t - timedelta(seconds=2 * INTERVAL_S)).timestamp(), t.timestamp()
        return any(bisect.bisect_left(ts, a) < bisect.bisect_right(ts, b) for _, _, ts, _ in self._series)


class _Recorder:
    """Thay `IncidentService`: chỉ ghi lại alert trigger / resolve."""

    def __init__(self):
        self.events: list[tuple[str, object]] = []

    def ingest(self, alert, kind):
        from src.services.incident_service import IngestResult

        self.events.append((kind, alert))
        return IngestResult(outcome="created" if kind == "trigger" else "resolved", alert=alert, incident=None)

    def list_alerts(self):
        return []


def _fast_mean(xs) -> float:
    xs = list(xs)
    return math.fsum(xs) / len(xs)


@contextlib.contextmanager
def fast_mean():
    """Trong khối này `anomaly.resample` dùng fsum / len thay `statistics.mean` (cộng bằng Fraction, ~80 % thời
    gian replay). Lệch tối đa vài ulp, không đổi quyết định ở ngưỡng z / min_delta thực tế; code live không đổi."""
    from src.evidence import anomaly

    orig = anomaly.mean
    anomaly.mean = _fast_mean
    try:
        yield
    finally:
        anomaly.mean = orig


def replay(cache: dict, cfg: dict, ds: HistoryDataSource | None = None, *, fast: bool = True,
           excluded: list[tuple[datetime, datetime]] | None = None) -> dict:
    """Một cấu hình: chạy monitor live trên toàn bộ cache.

    Trả báo động (trigger, kèm lúc kết thúc và lý do) và các chu kỳ tính được giờ yên tĩnh. Mô phỏng người trực
    resolve tay (live không tự làm): (1) cặp có baseline đóng băng bị kẹp 3 h cắt (`end_reason` = "truncated":
    live giữ firing mãi, cặp đó mù cho tới khi có người resolve); (2) cặp bật trong một khoảng loại trừ (`excluded`:
    chaos / deploy, đã gộp) được resolve khi khoảng đó đã hết VÀ cặp hết bất thường so với baseline 45 phút mới
    (không đóng băng) — resolve ngay lúc hết khoảng thì lỗi còn kéo dài sẽ bật lại ngoài khoảng loại trừ thành FP mà
    người trực thật không tạo ra ("exclusion_end"). Warm-up: sau lúc bắt đầu và sau mỗi lỗ dữ liệu, `BASELINE_MIN`
    phút đầu không tính là giờ yên tĩnh (baseline chưa đủ). Lỗ chỉ được nhận khi KHÔNG chuỗi nào tươi; lỗ của riêng
    một service vẫn tính là yên tĩnh (baseline của cặp đó dựng lại dần, chấp nhận lệch nhỏ)."""
    with fast_mean() if fast else contextlib.nullcontext():
        return _replay(cache, cfg, ds, merge(excluded or []))


def _replay(cache: dict, cfg: dict, ds: HistoryDataSource | None, excluded: list[tuple[datetime, datetime]]) -> dict:
    from src.datasources.base import TimeWindow
    from src.evidence import anomaly
    from src.evidence.anomaly import AnomalyParams
    from src.services.anomaly_monitor import MAX_LOOKBACK, AnomalyMonitor, _key_of

    ds = ds or HistoryDataSource(cache)
    settings = SimpleNamespace(anomaly_z_threshold=cfg["z_threshold"], anomaly_consecutive=cfg["consecutive"],
                               anomaly_baseline_minutes=BASELINE_MIN, anomaly_interval_seconds=INTERVAL_S,
                               anomaly_resolve_cycles=RESOLVE_CYCLES, anomaly_max_alerts_per_cycle=MAX_ALERTS,
                               anomaly_min_failed_per_min=cfg.get("min_failed_per_min", 0.0))
    now = [datetime.min.replace(tzinfo=UTC)]
    rec = _Recorder()
    mon = AnomalyMonitor(ds, rec, SimpleNamespace(on_incident_created=lambda _id: None), settings,
                         clock=lambda: now[0])
    # rel_floor không có trong Settings: gán thẳng tham số (cùng thuật toán, xem docstring module).
    mon._params = AnomalyParams(z_threshold=cfg["z_threshold"], consecutive=cfg["consecutive"],
                                baseline_minutes=BASELINE_MIN, rel_floor=cfg["rel_floor"],
                                min_failed_per_min=cfg.get("min_failed_per_min", 0.0))
    first, last = ds.span()
    step = timedelta(seconds=INTERVAL_S)
    baseline = timedelta(minutes=BASELINE_MIN)
    t = first + baseline + cfg["consecutive"] * step
    warm_until = t
    cycles: list[float] = []
    warmup = 0
    triggers: list[dict] = []
    open_: dict[tuple[str, str], dict] = {}
    release: set[tuple[str, str]] = set()  # cặp bật trong khoảng loại trừ đã hết, chờ hết bất thường

    def normal_now(key) -> bool:
        """Cặp không bất thường so với baseline mới (không đóng băng) ở chu kỳ t. Thiếu căn cứ (chuỗi cũ như bộ lọc
        tươi của live, chưa đủ k điểm đánh giá hữu hạn hoặc chưa đủ `min_baseline_points`) → False: giữ firing, như
        live bỏ qua cặp không có trong `seen`."""
        k = mon._params.consecutive
        win = TimeWindow(t - baseline - k * step, t)
        for m in ds.metrics(win):
            if (m.service, m.signal) != key:
                continue
            if not m.samples or max(x.ts for x in m.samples) < t - 2 * step:
                return False
            r = anomaly.resample(m, INTERVAL_S)
            vals = [x.value for x in r.samples]
            if len(vals) < k + mon._params.min_baseline_points or not all(math.isfinite(v) for v in vals[-k:]):
                return False
            t_eval = r.samples[-k].ts  # cùng cửa sổ baseline với `detect`: [t_eval − baseline, t_eval)
            if sum(1 for x in r.samples[:-k] if x.ts >= t_eval - baseline and math.isfinite(x.value))                     < mon._params.min_baseline_points:
                return False
            return anomaly.detect(r, mon._params) is None
        return False

    def close(key, reason: str) -> None:
        release.discard(key)
        item = open_.pop(key)
        item.update(end=t.isoformat(), end_reason=reason)

    while t <= last:
        now[0] = t
        if not ds.fresh(t):
            warm_until = t + baseline
        elif t >= warm_until:
            cycles.append(t.timestamp())
        else:
            warmup += 1
        n = len(rec.events)
        mon.run_cycle()
        for kind, a in rec.events[n:]:
            key = _key_of(a)
            if kind == "trigger":
                item = {"service": a.service, "signal": a.signal, "at": t.isoformat(),
                        "first_seen": a.starts_at.isoformat(), "z": a.labels.get("z"), "summary": a.summary,
                        "end": None, "end_reason": "open"}
                triggers.append(item)
                open_[key] = item
            elif key in open_:
                close(key, "auto")
        for key, f in list(mon._firing.items()):  # (1) baseline bị cắt: live không bao giờ tự resolve
            if f.first_seen - baseline < t - MAX_LOOKBACK:
                del mon._firing[key]
                close(key, "truncated")
        for s, e in excluded:  # (2) hết khoảng loại trừ: chờ resolve các cặp bật trong khoảng đó
            if t - step < e <= t:
                release |= {key for key, item in open_.items() if s <= _ts(item["at"]) < e}
        for key in list(release):
            if key in open_ and normal_now(key):
                mon._firing.pop(key, None)
                close(key, "exclusion_end")
        t += step
    return {"params": cfg, "triggers": triggers, "cycles": cycles, "warmup_hours": warmup * INTERVAL_S / 3600,
            "floor_stats": dict(mon.floor_stats)}


def evaluate(run: dict, excl: dict[str, list], alerts: list[dict], chaos: list[dict]) -> dict:
    """FP/h trên giờ yên tĩnh (+ CI95), FP trùng alert rule, detection so với chaos, báo động không trùng rule.

    Giờ yên tĩnh = chu kỳ của `run["cycles"]` (đã bỏ warm-up) ngoài khoảng loại trừ và ngoài lúc có cặp KẸT firing
    (bật rồi chỉ hết nhờ resolve tay vì baseline bị cắt): trong lúc đó cặp ấy mù nên không được tính là đã yên.
    Alert không có service (cấp cluster) không dùng để so khớp; chỉ khớp đúng service."""
    allx = merge([iv for ivs in excl.values() for iv in ivs])
    stuck = [(_ts(tr["at"]), _ts(tr["end"])) for tr in run["triggers"] if tr["end_reason"] == "truncated"]
    stuck_m = merge(stuck)
    quiet_cycles = [c for c in run["cycles"] if not inside(_ts(c), allx) and not inside(_ts(c), stuck_m)]
    hours = len(quiet_cycles) * INTERVAL_S / 3600
    svc_alerts = [a for a in alerts if a["service"]]
    rule_iv = [(a["start"] - MATCH, a["end"] + MATCH, a) for a in svc_alerts]

    def rules_near(t: datetime, svc: str | None) -> list[dict]:
        return [a for s, e, a in rule_iv if s <= t <= e and a["service"] == svc]

    fp, fp_rule, fp_in_stuck, unmatched = [], [], [], []
    for tr in run["triggers"]:
        at = _ts(tr["at"])
        near = rules_near(at, tr["service"])
        if not near:
            unmatched.append({**tr, "excluded": [k for k, ivs in excl.items() if inside(at, ivs)]})
        if inside(at, allx):
            continue
        if tr["end_reason"] != "truncated" and inside(at, stuck_m):
            fp_in_stuck.append(tr)  # thời gian đó đã bỏ khỏi mẫu số: không tính vào tử số, báo riêng
            continue
        (fp_rule if near else fp).append(tr)
    n_fp = len(fp) + len(fp_rule)
    lo, hi = poisson_ci95(n_fp)
    det = []
    for c in chaos:
        win_end = c["start"] + max(c["end"] - c["start"], CHAOS_TTL)
        an = [tr for tr in run["triggers"] if c["start"] <= _ts(tr["at"]) <= win_end]
        an_t = [tr for tr in an if tr["service"] == c["target"]]
        ru = [a for a in svc_alerts if c["start"] <= a["start"] <= win_end]
        ru_t = [a for a in ru if a["service"] == c["target"]]

        def lat(xs, key):
            return (min(_ts(x[key]) if isinstance(x[key], str) else x[key] for x in xs) - c["start"]
                    ).total_seconds() if xs else None

        det.append({"id": c["id"], "scenario": c["scenario"], "target": c["target"], "fault_type": c["fault_type"],
                    "start": c["start"].isoformat(), "anomaly_any_s": lat(an, "at"), "anomaly_target_s": lat(an_t, "at"),
                    "rule_any_s": lat(ru, "start"), "rule_target_s": lat(ru_t, "start")})
    found = [d for d in det if d["anomaly_target_s"] is not None]
    return {
        "params": run["params"], "quiet_hours": round(hours, 3), "fp": n_fp, "fp_with_rule": len(fp_rule),
        "stuck_pairs": len(stuck), "stuck_pair_hours": round(sum((e - s).total_seconds() for s, e in stuck) / 3600, 3),
        "fp_in_stuck_window": len(fp_in_stuck),
        "stuck_excluded_hours": round(sum((e - s).total_seconds() for s, e in stuck_m) / 3600, 3),
        "warmup_hours": round(run.get("warmup_hours", 0.0), 3),
        "end_reasons": {r: sum(1 for tr in run["triggers"] if tr["end_reason"] == r)
                        for r in ("auto", "truncated", "exclusion_end", "open")},
        "fp_per_hour": n_fp / hours if hours else None,
        "fp_per_hour_ci95": [lo / hours, hi / hours] if hours else None,
        "fp_no_rule_per_hour": len(fp) / hours if hours else None,
        "triggers": len(run["triggers"]),
        "floor_stats": run.get("floor_stats", {}),
        "by_signal": {s: sum(1 for tr in fp + fp_rule if tr["signal"] == s) for s in ("errors", "latency", "traffic")},
        "by_signal_fp_per_hour": {s: _rate(sum(1 for tr in fp + fp_rule if tr["signal"] == s), hours)
                                  for s in ("errors", "latency", "traffic")},
        "chaos_detection": (len(found) / len(det)) if det else None,
        "chaos_latency_median_s": median([d["anomaly_target_s"] for d in found]) if found else None,
        "chaos": det, "unmatched": unmatched, "fp_events": fp + fp_rule,
    }


def _rate(n: int, hours: float) -> dict | None:
    """FP/h kèm CI95 Poisson; None khi không có giờ yên tĩnh."""
    if not hours:
        return None
    lo, hi = poisson_ci95(n)
    return {"n": n, "per_hour": n / hours, "ci95": [lo / hours, hi / hours]}


def grid(zs=GRID_Z, ks=GRID_K, rs=GRID_R, floors=GRID_FLOOR) -> list[dict]:
    return [{"z_threshold": z, "consecutive": k, "rel_floor": r, "min_failed_per_min": f}
            for z in zs for k in ks for r in rs for f in floors]


def _floats(text: str) -> tuple[float, ...]:
    return tuple(float(x) for x in text.split(",") if x.strip())


_CACHE: dict | None = None
_DS: HistoryDataSource | None = None


def _worker(args: tuple[str, dict, list]) -> dict:
    global _CACHE, _DS
    path, cfg, excluded = args
    if _CACHE is None:
        _CACHE = load_cache(Path(path))
        _DS = HistoryDataSource(_CACHE)
    return replay(_CACHE, cfg, _DS, excluded=excluded)


def load_cache(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def render(result: dict) -> str:
    def f(x, nd=3):
        return "—" if x is None else f"{x:.{nd}f}"

    lines = [
        "## Detector bất thường: chạy lại trên lịch sử Prometheus testing (G4-01, chọn mặc định live)",
        "",
        f"> Sinh bởi `eval/live/anomaly_replay.py` (git {result['git']}). Cách CHỌN mặc định live, ngoài các bước của "
        "ticket: chạy lại đúng vòng `AnomalyMonitor` (resample 30 s, baseline 45 phút, resolve 4 chu kỳ) trên "
        f"{result['span']['start']} → {result['span']['end']}, node {', '.join(result['nodes'])}.",
        f"> Giờ yên tĩnh loại chaos ({result['n_chaos']} lần tiêm), tạo pod / restart (+{result['pad_min']} phút), "
        f"warm-up {BASELINE_MIN} phút sau đầu chuỗi / lỗ dữ liệu, và lúc có cặp kẹt firing (baseline bị kẹp 3 h cắt, "
        "live chỉ hết khi người resolve; replay mô phỏng resolve tay ngay lúc đó). Alert Alertmanager không loại; "
        "`FP trùng rule` = FP có rule đúng service firing trong ±5 phút; alert không có service chỉ liệt kê riêng.",
        "> Giới hạn: (M1) chaos tạo bằng `make chaos-*` / kubectl không có trong file chaos nên bị tính là giờ yên "
        "tĩnh nếu không khai báo thêm; (M3) detection chỉ tính báo động trên đúng service `target` của chaos (lỗi mạng "
        "tới redis-cart hiện ở cartservice bị tính là trượt; cột JSON `anomaly_any_s` có số cho mọi service).",
        "",
        "| z | k | rel_floor | sàn lỗi/phút | giờ yên tĩnh | FP | FP/giờ | CI95 | FP trùng rule "
        "| FP errors / latency / traffic | cặp kẹt (giờ) | detection chaos | latency chaos (s) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in result["configs"]:
        p, ci = r["params"], r["fp_per_hour_ci95"] or [None, None]
        bs = r["by_signal"]
        lines.append(f"| {p['z_threshold']:g} | {p['consecutive']} | {p['rel_floor']:g} | "
                     f"{p.get('min_failed_per_min', 0.0):g} | {f(r['quiet_hours'], 1)} | "
                     f"{r['fp']} | {f(r['fp_per_hour'])} | {f(ci[0])}–{f(ci[1])} | {r['fp_with_rule']} | "
                     f"{bs['errors']} / {bs['latency']} / {bs['traffic']} | {r['stuck_pairs']} "
                     f"({f(r['stuck_pair_hours'], 1)}) | {f(r['chaos_detection'])} | "
                     f"{f(r['chaos_latency_median_s'], 0)} |")
    if result.get("alerts_without_service"):
        lines += ["", "Alert không có service (không dùng để so khớp): " + ", ".join(
            f"{a['alertname']} {a['start']}→{a['end']}" for a in result["alerts_without_service"])]
    return "\n".join(lines) + "\n"


def _git() -> str:
    import subprocess

    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    return r.stdout.strip() or "?"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="tải lịch sử Prometheus testing về cache (stdlib, chạy trên node)")
    f.add_argument("--prom", default=PROM)
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--hours", type=float, help="số giờ gần nhất (mặc định: toàn bộ retention)")
    r = sub.add_parser("replay", help="chạy lại monitor trên cache, lưới z × k × rel_floor × sàn request lỗi (--grid-*)")
    r.add_argument("--cache", type=Path, required=True)
    r.add_argument("--chaos", type=Path, nargs="*", default=[])
    r.add_argument("--pad-min", type=int, default=15, help="phút loại thêm sau chaos / tạo pod / restart")
    r.add_argument("--jobs", type=int, default=1)
    r.add_argument("--out", type=Path, default=RESULTS)
    r.add_argument("--grid-z", type=_floats, default=GRID_Z, help="vd 4,6,8")
    r.add_argument("--grid-k", type=lambda x: tuple(int(v) for v in x.split(",") if v.strip()), default=GRID_K)
    r.add_argument("--grid-r", type=_floats, default=GRID_R, help="rel_floor")
    r.add_argument("--grid-floor", type=_floats, default=GRID_FLOOR, help="min_failed_per_min")
    args = ap.parse_args(argv)

    if args.cmd == "fetch":
        sys.path.insert(0, str(ROOT))
        end = datetime.now(UTC).replace(microsecond=0)
        start = end - timedelta(hours=args.hours) if args.hours else retention_start(args.prom, end)
        t0 = time.monotonic()
        cache = fetch(args.prom, start, end, args.out)
        print(f"node {cache['nodes']}; {len(cache['series'])} chuỗi, {len(cache['alerts'])} chuỗi ALERTS, "
              f"{len(cache['pod_created'])} pod, {len(cache['restarts'])} chuỗi restart → {args.out} "
              f"({time.monotonic() - t0:.0f} s)")
        return 0

    sys.path.insert(0, str(ROOT))
    t0 = time.monotonic()
    cfgs = grid(args.grid_z, args.grid_k, args.grid_r, args.grid_floor)
    path, result = run_grid(args.cache, args.chaos, args.pad_min, args.jobs, args.out, cfgs=cfgs)
    print(render(result))
    print(f"kết quả: {path} ({time.monotonic() - t0:.0f} s)")
    return 0


def run_grid(cache_path: Path, chaos_paths: list[Path], pad_min: int, jobs: int, out: Path,
             cfgs: list[dict] | None = None) -> tuple[Path, dict]:
    cache = load_cache(cache_path)
    chaos = load_chaos(chaos_paths)
    excl = exclusions(cache, chaos, timedelta(minutes=pad_min))
    allx = merge([iv for ivs in excl.values() for iv in ivs])
    alerts = alert_intervals(cache)
    cfgs = cfgs or grid()
    t0 = time.monotonic()
    runs: list[dict | None] = [None] * len(cfgs)

    def done(i: int, run: dict) -> None:
        runs[i] = run
        p = run["params"]
        print(f"[{sum(r is not None for r in runs)}/{len(cfgs)}] z={p['z_threshold']:g} k={p['consecutive']} "
              f"r={p['rel_floor']:g} sàn={p.get('min_failed_per_min', 0.0):g}: {len(run['triggers'])} báo động ({time.monotonic() - t0:.0f} s)", flush=True)

    if jobs > 1:
        with ProcessPoolExecutor(jobs) as ex:
            futs = {ex.submit(_worker, (str(cache_path), c, allx)): i for i, c in enumerate(cfgs)}
            for fut in as_completed(futs):
                done(futs[fut], fut.result())
    else:
        ds = HistoryDataSource(cache)
        for i, c in enumerate(cfgs):
            done(i, replay(cache, c, ds, excluded=allx))
    rows = [evaluate(run, excl, alerts, chaos) for run in runs]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    iso = [{**a, "start": a["start"].isoformat(), "end": a["end"].isoformat()} for a in alerts]
    result = {"git": _git(), "created": stamp, "span": {"start": cache["start"], "end": cache["end"]},
              "nodes": cache["nodes"], "n_chaos": len(chaos), "pad_min": pad_min,
              "chaos_sources": [str(p) for p in chaos_paths],
              "excluded_hours": {k: round(sum((e - s).total_seconds() for s, e in v) / 3600, 2) for k, v in excl.items()},
              "alert_intervals": [a for a in iso if a["service"]],
              "alerts_without_service": [a for a in iso if not a["service"]],
              "configs": rows}
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"anomaly-replay-{stamp}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    path.with_suffix(".md").write_text(render(result), encoding="utf-8", newline="\n")
    return path, result


if __name__ == "__main__":
    raise SystemExit(main())
