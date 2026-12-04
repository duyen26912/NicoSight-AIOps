"""Runner benchmark live (MVP-20): tiêm chaos theo kế hoạch, chờ chẩn đoán, chụp snapshot, sang case kế.

Ba lệnh:

    # 1. Sinh kế hoạch (nhãn) — chạy ở máy dev (cần repo), COMMIT trước khi chạy.
    python eval/live/run_bench.py plan --batch b1 --reps 2 --seed 1

    # 2. Chạy kế hoạch — trên node k3s (vd. trong `screen`), chỉ cần python3 + pyyaml + kubectl.
    python3 eval/live/run_bench.py run --batch b1 [--user sre2] [--only c01]

    # 3. Đo thời gian yên (FP): không tiêm, ghi incident tự mở. Batch không cần plan.yaml (đợt chỉ quiet, G5-13).
    python3 eval/live/run_bench.py quiet --batch q1 --hours 8

Kết quả ở `eval/live/runs/<batch>/`:
    plan.yaml             nhãn (scenario, service, fault_type) theo thứ tự tiêm — viết TRƯỚC khi tiêm
    events.jsonl          nhật ký runner (resume: case đã `case_done` thì bỏ qua)
    cases/<case>.json     snapshot: ChaosRun, incident mở trong cửa sổ (chi tiết + RCA), mẫu RAM/CPU host
    recordings/*.json.gz  recording chẩn đoán (MVP-22) copy từ pod backend
    baseline.json         nền trước đợt (median 30 phút, mỗi tín hiệu × service); resume dùng lại, không đo lại
    quiet.json            kết quả lệnh quiet
    audit.json            audit cuối đợt

Định nghĩa cửa sổ / nhãn / metric: eval/mvp_metrics.md. Runner KHÔNG approve đề xuất (giữ HITL); chỉ đo phát
hiện + chẩn đoán. Mật khẩu tài khoản đọc từ env BENCH_PASSWORD hoặc Secret `aiops-auth-passwords` lúc chạy,
không ghi ra file.
"""

from __future__ import annotations

import argparse
import base64
import http.cookiejar
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
_POD_SUFFIX = re.compile(r"-[a-z0-9]{6,10}-[a-z0-9]{5}$")
NS = "aiops"
POLL_S = 10
WINDOW_TAIL = timedelta(minutes=5)  # cửa sổ = [started_at, expires_at + 5')
SETTLE = timedelta(minutes=5)  # yên tối thiểu giữa hai case (sau khi mọi incident resolved)
MAX_WAIT_CLEAN = timedelta(minutes=30)
# G3-04: sau kịch bản mem / cpu phải yên lâu hơn (RAM, hàng đợi CPU hồi chậm hơn alert).
SETTLE_HEAVY = timedelta(minutes=10)
HEAVY_FAULTS = {"mem", "cpu"}
# Đã sạch + đủ yên mà tín hiệu chưa về nền thì chờ thêm tối đa chừng này, rồi vẫn chạy và ghi `baseline: timeout`
# (không loại case: luật loại ở eval/mvp_metrics.md §1 không đổi; report phải nêu).
MAX_WAIT_BASELINE = timedelta(minutes=15)
BASELINE_OK_POLLS = 2  # số lần đo liên tiếp gần nền
BASELINE_MIN = 30
MAX_PROM_FAILS = 3  # Prometheus lỗi liên tiếp chừng này lần thì thôi chờ nền, ghi `unavailable`
# Can thiệp môi trường (findings F3): container dùng > ngưỡng này của memory limit trước khi tiêm thì rollout restart
# deployment đó. Ghi event `env_reset` + vào snapshot; report phải nêu. 0 = tắt.
MEM_RESET_RATIO = 0.80
BOUTIQUE = "boutique"
_MEM_RATIO_Q = (
    'max by (pod) (container_memory_working_set_bytes{namespace="boutique",container!="",container!="POD"}'
    ' / on (pod, container) kube_pod_container_resource_limits{namespace="boutique",resource="memory"})'
)

_POD_TO_SERVICE = ', "service", "$1", "pod", "(.*)-[a-z0-9]{6,10}-[a-z0-9]{5}")'
_C_SEL = '{namespace="' + BOUTIQUE + '",container!="",container!="POD"}'
# Golden signals + CPU / RAM theo service.
SIGNALS = {
    "request_rate": "max by (service) (aiops:service_request_rate:1m)",
    "error_ratio": "max by (service) (aiops:service_error_ratio:1m)",
    "latency_p99_s": "max by (service) (aiops:service_latency_p99_seconds:2m)",
    "cpu_cores": ("sum by (service) (label_replace(rate(container_cpu_usage_seconds_total" + _C_SEL + "[2m])"
                  + _POD_TO_SERVICE + ")"),
    "memory_bytes": ("sum by (service) (label_replace(container_memory_working_set_bytes" + _C_SEL
                     + _POD_TO_SERVICE + ")"),
}


def now() -> datetime:
    return datetime.now(UTC)


def parse_dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def log(msg: str) -> None:
    print(f"[{now():%H:%M:%S}] {msg}", flush=True)


# ---------------- plan ----------------
def cmd_plan(args) -> int:
    sys.path.insert(0, str(HERE.parents[1]))
    from src.models.chaos import CHAOS_SCENARIOS

    out = RUNS / args.batch / "plan.yaml"
    if out.exists():
        print(f"{out} đã có — không ghi đè nhãn đã chốt", file=sys.stderr)
        return 2
    rng = random.Random(args.seed)
    # G5-26.3: mặc định 7 kịch bản Chaos Mesh của Track C gốc; `--kind deploy` = kịch bản deploy lỗi, đợt riêng.
    scenarios = [s for s in CHAOS_SCENARIOS if s.kind == args.kind]
    order: list = []
    for _ in range(100):  # xáo trộn, không để cùng kịch bản đứng liền nhau (trừ khi chỉ có 1 kịch bản)
        order = [s for s in scenarios for _ in range(args.reps)]
        rng.shuffle(order)
        if len(scenarios) == 1 or all(a.id != b.id for a, b in zip(order, order[1:], strict=False)):
            break
    plan = {
        "batch": args.batch,
        "created_at": now().isoformat(timespec="seconds"),
        "seed": args.seed,
        "purpose": args.purpose,
        "kind": args.kind,
        "note": "Nhãn chốt TRƯỚC khi tiêm (eval/mvp_metrics.md §1). Không sửa sau khi đã thấy kết quả.",
        "cases": [
            {"id": f"c{i:02d}", "scenario": s.id, "service": s.target, "fault_type": s.fault_type}
            for i, s in enumerate(order, 1)
        ],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"Đã ghi {out} ({len(order)} case). Commit file này trước khi chạy.")
    return 0


# ---------------- API ----------------
class Api:
    def __init__(self, base: str, user: str, password: str):
        self.base = base.rstrip("/") + "/api/v1"
        self.user, self.password = user, password
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method: str, path: str, body: dict | None = None, *, retry_auth: bool = True):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            payload = json.loads(raw) if raw else None
            if e.code == 401 and retry_auth and path != "/auth/login":
                self.login()
                return self.call(method, path, body, retry_auth=False)
            return e.code, payload

    def login(self) -> None:
        code, payload = self.call("POST", "/auth/login", {"username": self.user, "password": self.password})
        if code != 200:
            raise SystemExit(f"Đăng nhập {self.user} thất bại: {code} {payload}")

    def get(self, path: str):
        for attempt in range(5):
            try:
                code, payload = self.call("GET", path)
                if code == 200:
                    return payload
                log(f"GET {path} → {code}")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                log(f"GET {path} lỗi mạng: {e}")
            time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"GET {path} thất bại liên tiếp")


def kubectl(*args: str, binary: bool = False):
    r = subprocess.run(["kubectl", *args], capture_output=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"kubectl {' '.join(args)}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout if binary else r.stdout.decode()


def backend_url() -> str:
    ip = kubectl("-n", NS, "get", "svc", "aiops-backend", "-o", "jsonpath={.spec.clusterIP}").strip()
    return f"http://{ip}:8000"


def password_for(user: str) -> str:
    if os.environ.get("BENCH_PASSWORD"):
        return os.environ["BENCH_PASSWORD"]
    raw = kubectl("-n", NS, "get", "secret", "aiops-auth-passwords", "-o", f"jsonpath={{.data.{user}}}").strip()
    if not raw:
        raise SystemExit(f"Không có mật khẩu cho {user} (đặt BENCH_PASSWORD)")
    return base64.b64decode(raw).decode()


def backend_pod() -> dict:
    p = json.loads(kubectl("-n", NS, "get", "pods", "-l", "app=aiops-backend", "-o", "json"))["items"]
    p = [x for x in p if x["status"].get("phase") == "Running"]
    if not p:
        return {}
    x = p[0]
    cs = (x["status"].get("containerStatuses") or [{}])[0]
    return {"name": x["metadata"]["name"], "uid": x["metadata"]["uid"], "restarts": cs.get("restartCount"),
            "image": cs.get("image")}


def host_sample() -> dict:
    s: dict = {"at": now().isoformat(timespec="seconds")}
    try:
        mem = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        s["mem_available_mb"] = int(mem["MemAvailable"].split()[0]) // 1024
        s["mem_total_mb"] = int(mem["MemTotal"].split()[0]) // 1024
        s["load1"] = float(Path("/proc/loadavg").read_text().split()[0])
    except (OSError, KeyError, ValueError):
        pass
    return s


# ---------------- run ----------------
class Batch:
    def __init__(self, name: str):
        self.dir = RUNS / name
        plan_p = self.dir / "plan.yaml"
        # Đợt chỉ đo quiet (G5-13) không có kế hoạch tiêm: plan rỗng, measure.py chấm riêng fp_per_8h.
        self.plan = (yaml.safe_load(plan_p.read_text(encoding="utf-8")) if plan_p.exists()
                     else {"batch": name, "purpose": "quiet", "cases": []})
        self.events = self.dir / "events.jsonl"
        (self.dir / "cases").mkdir(parents=True, exist_ok=True)
        (self.dir / "recordings").mkdir(parents=True, exist_ok=True)

    def event(self, kind: str, **fields) -> None:
        rec = {"at": now().isoformat(timespec="seconds"), "event": kind, **fields}
        with self.events.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def done_cases(self) -> set[str]:
        if not self.events.exists():
            return set()
        return {json.loads(line)["case"] for line in self.events.read_text(encoding="utf-8").splitlines()
                if '"case_done"' in line}

    def last_injected(self) -> dict | None:
        """Case của lần tiêm gần nhất trong đợt (kể cả case lỗi giữa chừng), theo events.jsonl."""
        if not self.events.exists():
            return None
        ids = [e["case"] for e in map(json.loads, self.events.read_text(encoding="utf-8").splitlines())
               if e["event"] == "injected"]
        return next((c for c in self.plan["cases"] if c["id"] == ids[-1]), None) if ids else None


def open_incidents(api: Api) -> list[dict]:
    return [i for i in api.get("/incidents") if i["status"] != "resolved"]


def prometheus_url() -> str:
    ip = kubectl("-n", "monitoring", "get", "svc", "kps-prometheus", "-o", "jsonpath={.spec.clusterIP}").strip()
    return f"http://{ip}:9090"


def prom_query(query: str) -> list[dict]:
    url = prometheus_url() + "/api/v1/query?" + urllib.parse.urlencode({"query": query})
    with urllib.request.urlopen(url, timeout=15) as r:
        return json.loads(r.read())["data"]["result"]


def memory_ratios() -> dict[str, float]:
    """pod → working set / memory limit (Prometheus). Lỗi thì trả rỗng (không chặn đợt chạy)."""
    try:
        return {x["metric"]["pod"]: float(x["value"][1]) for x in prom_query(_MEM_RATIO_Q)}
    except Exception as e:  # noqa: BLE001
        log(f"không đọc được memory ratio: {e}")
        return {}


def reset_high_memory(batch: Batch, case_id: str, threshold: float) -> list[dict]:
    """Rollout restart deployment có container vượt ngưỡng memory/limit; chờ rollout xong. Trả danh sách đã reset."""
    if threshold <= 0:
        return []
    done, resets = set(), []
    for pod, ratio in sorted(memory_ratios().items()):
        if ratio <= threshold:
            continue
        deploy = _POD_SUFFIX.sub("", pod)
        if deploy in done:
            continue
        done.add(deploy)
        log(f"{case_id}: {pod} dùng {ratio:.0%} memory limit > {threshold:.0%} → rollout restart deploy/{deploy}")
        try:
            kubectl("-n", BOUTIQUE, "rollout", "restart", f"deploy/{deploy}")
            kubectl("-n", BOUTIQUE, "rollout", "status", f"deploy/{deploy}", "--timeout=180s")
            ok = True
        except RuntimeError as e:
            log(f"{case_id}: restart {deploy} lỗi: {e}")
            ok = False
        rec = {"deployment": deploy, "pod": pod, "memory_limit_ratio": round(ratio, 3), "ok": ok}
        resets.append(rec)
        batch.event("env_reset", case=case_id, **rec)
    return resets


def read_signals(median_min: int | None = None) -> dict[str, dict[str, float]] | None:
    """tín hiệu → service → giá trị: hiện tại, hoặc median `median_min` phút qua. NaN / inf (không có traffic) bị bỏ.
    Không đọc được Prometheus, hoặc thiếu hẳn một tín hiệu → None (không được coi là đã về nền)."""
    out: dict[str, dict[str, float]] = {}
    try:
        for name, q in SIGNALS.items():
            if median_min:
                q = f"quantile_over_time(0.5, ({q})[{median_min}m:30s])"
            vals = {x["metric"]["service"]: float(x["value"][1]) for x in prom_query(q) if x["metric"].get("service")}
            out[name] = {k: v for k, v in vals.items() if math.isfinite(v)}
            if not out[name]:
                raise RuntimeError(f"tín hiệu {name} không có số liệu")
    except Exception as e:  # noqa: BLE001
        log(f"không đọc được tín hiệu nền: {e}")
        return None
    return out


def deviations(base: dict, cur: dict) -> list[str]:
    """Các tín hiệu CHƯA gần nền. Chỉ xét phía xấu; dung sai tuyệt đối để service ít traffic / ít tải không kẹt vì nhiễu.

    - error_ratio: ≤ nền + 0,01 (bằng ngưỡng alert ServiceErrorRateHigh).
    - latency_p99_s: ≤ max(2 × nền, nền + 0,1 s) (bucket histogram thô).
    - request_rate: ≥ 0,5 × nền, chỉ service có nền > 0,1 req/s (như alert ServiceTrafficDrop).
    - cpu_cores: ≤ max(1,5 × nền, nền + 0,05). memory_bytes: ≤ max(1,2 × nền, nền + 16 MiB).
    Mất hẳn số liệu: error / p99 bỏ qua (không có request); request_rate (nền > 0,1), CPU, RAM là chưa về nền.
    """
    limits = {"error_ratio": lambda b: b + 0.01, "latency_p99_s": lambda b: max(2 * b, b + 0.1),
              "cpu_cores": lambda b: max(1.5 * b, b + 0.05), "memory_bytes": lambda b: max(1.2 * b, b + 16 * 2**20)}
    out = []
    for name, per_service in base.items():
        for svc, b in sorted(per_service.items()):
            v = cur.get(name, {}).get(svc)
            if name == "request_rate":
                if b > 0.1 and (v is None or v < 0.5 * b):
                    out.append(f"{svc}.{name}: {'mất số liệu' if v is None else f'{v:.4g}'} (nền {b:.4g})")
                continue
            if v is None:
                if name in ("cpu_cores", "memory_bytes"):
                    out.append(f"{svc}.{name}: mất số liệu (nền {b:.4g})")
            elif v > limits[name](b):
                out.append(f"{svc}.{name}: {v:.4g} (nền {b:.4g})")
    # service không có nền error (30 phút trước không có request) vẫn không được lỗi
    for svc, v in sorted(cur.get("error_ratio", {}).items()):
        if svc not in base.get("error_ratio", {}) and v > 0.01:
            out.append(f"{svc}.error_ratio: {v:.4g} (không có nền)")
    return out


def load_baseline(api: Api, batch: Batch) -> dict | None:
    """Nền của đợt: đo một lần TRƯỚC case đầu rồi dùng lại khi resume (30 phút trước lúc resume đã dính chaos)."""
    path = batch.dir / "baseline.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if batch.last_injected():
        log("đợt đã tiêm mà không có baseline.json: không đo lại (30 phút qua dính chaos), bỏ bước chờ về nền")
        batch.event("baseline_unavailable", reason="resume không có baseline.json")
        return None
    signals = read_signals(BASELINE_MIN)
    if signals is None:
        batch.event("baseline_unavailable", reason="không đọc được Prometheus")
        return None
    start = now() - timedelta(minutes=BASELINE_MIN)
    st = api.get("/chaos")
    dirty = [i["id"] for i in api.get("/incidents")
             if i["status"] != "resolved" or (parse_dt(i.get("resolved_at")) or now()) >= start]
    base = {"at": now().isoformat(timespec="seconds"), "minutes": BASELINE_MIN, "signals": signals,
            "suspect": bool(dirty or st.get("active") or st.get("external")), "incidents_in_window": dirty}
    if base["suspect"]:
        log(f"CẢNH BÁO: 30 phút lấy nền không yên (incident {dirty}, chaos {st.get('active')} {st.get('external')}); "
            "nên dừng, chờ ≥ 30 phút yên, xoá baseline.json rồi chạy lại")
    path.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    batch.event("baseline", suspect=base["suspect"], incidents=dirty)
    return base


def wait_clean(api: Api, batch: Batch, case_id: str, baseline: dict | None = None) -> dict:
    """Chờ: không có chaos đang chạy, mọi incident resolved, đã yên đủ lâu, hết cooldown; rồi tín hiệu về gần nền.

    Trả `clean` (điều kiện loại case, như trước G3-04), `settle_s` (tổng thời gian chờ), `min_settle_s`,
    `baseline` = ok | timeout | unavailable | not_checked, `deviations` (lần đo cuối)."""
    t0 = now()
    last = batch.last_injected()
    min_settle = SETTLE_HEAVY if last and last.get("fault_type") in HEAVY_FAULTS else SETTLE
    deadline = t0 + MAX_WAIT_CLEAN + (min_settle - SETTLE)
    quiet_since: datetime | None = None
    ready_at: datetime | None = None  # lúc đã sạch + đủ yên, bắt đầu chờ về nền
    ok_polls, fails, requiets, devs, state = 0, 0, 0, [], "not_checked"

    def result(clean: bool) -> dict:
        return {"clean": clean, "settle_s": round((now() - t0).total_seconds(), 1),
                "min_settle_s": min_settle.total_seconds(), "baseline": state, "deviations": devs}

    # Tổng thời gian chờ có chặn trên: incident mở giữa lúc chờ nền chỉ được gia hạn một lần.
    while now() < (deadline if ready_at is None else max(deadline, ready_at + MAX_WAIT_BASELINE)):
        st = api.get("/chaos")
        busy = st.get("active") is not None
        opened = open_incidents(api)
        cooldown = parse_dt(st.get("cooldown_until"))
        if busy or opened:
            quiet_since, ok_polls, state, devs = None, 0, "not_checked", []
            if ready_at is not None:  # lẽ ra đã tiêm: cho đủ thời gian yên lại, không để việc chờ nền làm case bị loại
                ready_at = None
                if requiets == 0:
                    deadline = max(deadline, now() + min_settle + SETTLE_HEAVY)
                requiets += 1
            log(f"{case_id}: chờ môi trường sạch (chaos={'có' if busy else 'không'}, incident mở={len(opened)})")
        else:
            quiet_since = quiet_since or now()
            if now() - quiet_since >= min_settle and (cooldown is None or now() >= cooldown):
                if baseline is None:
                    state = "unavailable"
                    return result(True)
                ready_at = ready_at or now()
                cur = read_signals()
                if cur is None:
                    state, devs, ok_polls, fails = "unavailable", [], 0, fails + 1
                    if fails >= MAX_PROM_FAILS:
                        break
                else:
                    fails = 0
                    devs = deviations(baseline["signals"], cur)
                    ok_polls = 0 if devs else ok_polls + 1
                    state = "ok" if ok_polls >= BASELINE_OK_POLLS else "timeout"
                    if state == "ok":
                        return result(True)
                    if devs:
                        log(f"{case_id}: chưa về nền: {'; '.join(devs[:5])}{' …' if len(devs) > 5 else ''}")
                if now() - ready_at >= MAX_WAIT_BASELINE:
                    break
        time.sleep(30)
    if state != "not_checked":  # lần kiểm cuối vẫn sạch + đủ yên, chỉ chưa về nền
        batch.event("baseline_timeout", case=case_id, baseline=state, deviations=devs)
        return result(True)
    batch.event("dirty", case=case_id, open_incidents=[i["id"] for i in open_incidents(api)])
    return result(False)


def inject(api: Api, scenario: str) -> dict:
    while True:
        code, payload = api.call("POST", "/chaos", {"scenario": scenario})
        if code == 202:
            return payload
        if code in (409, 429):  # đang có chaos / cooldown
            log(f"POST /chaos → {code}, chờ 30s: {payload}")
            time.sleep(30)
            continue
        raise RuntimeError(f"POST /chaos → {code}: {payload}")


def copy_recordings(batch: Batch, incident_ids: list[str]) -> list[str]:
    got = []
    for inc in incident_ids:
        try:
            data = kubectl("-n", NS, "exec", "deploy/aiops-backend", "--", "cat",
                           f"/app/data/recordings/{inc}.json.gz", binary=True)
        except RuntimeError as e:
            log(f"không lấy được recording {inc}: {e}")
            continue
        (batch.dir / "recordings" / f"{inc}.json.gz").write_bytes(data)
        got.append(inc)
    return got


def run_case(api: Api, batch: Batch, case: dict, baseline: dict | None = None) -> None:
    cid = case["id"]
    resets = reset_high_memory(batch, cid, MEM_RESET_RATIO)
    settle = wait_clean(api, batch, cid, baseline)
    clean = settle["clean"]
    pod_before = backend_pod()
    batch.event("case_start", case=cid, scenario=case["scenario"], clean=clean,
                settle_s=settle["settle_s"], baseline=settle["baseline"], backend=pod_before)
    run = inject(api, case["scenario"])
    started, expires = parse_dt(run["started_at"]), parse_dt(run["expires_at"])
    window_end = expires + WINDOW_TAIL
    batch.event("injected", case=cid, chaos=run)
    log(f"{cid}: tiêm {case['scenario']} ({run['id']}), cửa sổ tới {window_end:%H:%M:%S}")

    host, seen = [], {}
    while now() < window_end:
        host.append(host_sample())
        for inc in api.get("/incidents"):
            opened = parse_dt(inc["opened_at"])
            if started <= opened < window_end and inc["id"] not in seen:
                seen[inc["id"]] = opened
                log(f"{cid}: incident {inc['id']} mở sau {(opened - started).total_seconds():.0f}s")
        time.sleep(POLL_S)

    details = [api.get(f"/incidents/{i}") for i in seen]
    for d in details:
        rca = d.get("rca") or {}
        log(f"{cid}: {d['id']} status={d['status']} root={rca.get('root_cause')} "
            f"fault={rca.get('fault_type')} conf={rca.get('confidence')} cost={rca.get('cost_usd')}")
    recs = copy_recordings(batch, list(seen))
    pod_after = backend_pod()
    snap = {
        "case": case,
        "chaos": run,
        "window": {"start": started.isoformat(), "end": window_end.isoformat()},
        "clean_before": clean,
        "settle_s": settle["settle_s"],
        "settle": settle,
        "env_resets": resets,
        "backend": {"before": pod_before, "after": pod_after,
                    "restarted": pod_before.get("uid") != pod_after.get("uid")
                    or pod_before.get("restarts") != pod_after.get("restarts")},
        "incidents": details,
        "recordings": recs,
        "host": host,
        "snapshot_at": now().isoformat(timespec="seconds"),
    }
    (batch.dir / "cases" / f"{cid}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    batch.event("case_done", case=cid, incidents=list(seen), recordings=recs)


def cmd_run(args) -> int:
    batch = Batch(args.batch)
    api = Api(args.api or backend_url(), args.user, password_for(args.user))
    api.login()
    redo = set(args.redo or [])
    for cid in redo:  # giữ snapshot cũ (tên không khớp *.json nên measure.py không đọc)
        old = batch.dir / "cases" / f"{cid}.json"
        if old.exists():
            old.rename(old.with_name(f"{cid}.json.prev-{now():%Y%m%dT%H%M%S}"))
            batch.event("redo", case=cid)
    done = batch.done_cases() - redo
    cases = [c for c in batch.plan["cases"] if (not args.only or c["id"] in args.only) and c["id"] not in done]
    log(f"batch {args.batch}: {len(cases)} case cần chạy (đã xong {len(done)})")
    batch.event("run_start", user=args.user, cases=[c["id"] for c in cases], backend=backend_pod())
    global MEM_RESET_RATIO
    MEM_RESET_RATIO = args.mem_reset
    baseline = None if args.no_baseline or not cases else load_baseline(api, batch)
    if args.no_baseline:
        batch.event("baseline_disabled")
    for case in cases:
        try:
            run_case(api, batch, case, baseline)
        except Exception as e:  # không dừng cả đợt vì 1 case; case không có case_done sẽ chạy lại khi resume
            log(f"{case['id']}: LỖI {e}")
            batch.event("case_error", case=case["id"], error=str(e))
    audit = api.get("/audit?limit=1000")
    (batch.dir / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1), encoding="utf-8")
    batch.event("run_done")
    log("xong")
    return 0


def cmd_quiet(args) -> int:
    """Không tiêm; mỗi phút ghi incident mới mở, chaos đang chạy, backend pod, RAM / load host.

    `quiet.json` được ghi lại sau mỗi vòng (`complete: false`) để lượt bị ngắt (VM khởi động lại, 18/11) vẫn còn
    số liệu tới lúc ngắt. Lỗi API tạm thời không làm dừng lượt đo: ghi vào `gaps` rồi đo tiếp.
    """
    batch = Batch(args.batch)
    api = Api(args.api or backend_url(), args.user, password_for(args.user))
    api.login()
    start = now()
    end = start + timedelta(hours=args.hours)
    pod0 = backend_pod()
    batch.event("quiet_start", hours=args.hours, backend=pod0)
    log(f"quiet tới {end:%Y-%m-%d %H:%M:%S}")
    seen: dict[str, dict] = {}
    host: list[dict] = []
    gaps: list[dict] = []
    violations: list[str] = []
    backends = [pod0]

    def dump(complete: bool) -> None:
        details = []
        for i, inc in seen.items():
            try:
                details.append(api.get(f"/incidents/{i}") if complete else inc)
            except RuntimeError:
                details.append(inc)
        out = {"start": start.isoformat(), "end": now().isoformat(), "hours": args.hours,
               "observed_hours": round((now() - start).total_seconds() / 3600, 3), "complete": complete,
               "incidents": details, "backend": backends[-1], "backends": backends, "chaos_violations": violations,
               "gaps": gaps, "host": host}
        tmp = batch.dir / "quiet.json.tmp"
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(batch.dir / "quiet.json")

    while now() < end:
        try:
            if api.get("/chaos").get("active") is not None:
                log("CẢNH BÁO: có chaos đang chạy trong thời gian yên")
                violations.append(now().isoformat(timespec="seconds"))
                batch.event("quiet_violation")
            for inc in api.get("/incidents"):
                opened = parse_dt(inc["opened_at"])
                if start <= opened < end and inc["id"] not in seen:
                    seen[inc["id"]] = inc
                    batch.event("quiet_incident", incident=inc["id"], services=inc.get("services"))
                    log(f"quiet: incident {inc['id']} services={inc.get('services')}")
        except RuntimeError as e:
            gaps.append({"at": now().isoformat(timespec="seconds"), "error": str(e)})
            log(f"quiet: bỏ qua vòng này ({e})")
        try:
            pod = backend_pod()
        except Exception as e:  # noqa: BLE001  kubectl lỗi tạm thời không được dừng lượt đo
            pod = {"error": str(e)}
        if pod.get("uid") != backends[-1].get("uid") or pod.get("restarts") != backends[-1].get("restarts"):
            log(f"CẢNH BÁO: backend đổi / restart: {pod}")
            batch.event("quiet_backend_changed", backend=pod)
            backends.append(pod)
        host.append(host_sample())
        dump(complete=False)
        time.sleep(60)
    dump(complete=True)
    batch.event("quiet_done", incidents=list(seen))
    log(f"quiet xong: {len(seen)} incident")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--batch", required=True)
    p.add_argument("--reps", type=int, default=2)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--purpose", default="dev", choices=["dev", "report"])
    p.add_argument("--kind", default="chaos_mesh", choices=["chaos_mesh", "deploy"],
                   help="chaos_mesh: 7 kịch bản Track C gốc; deploy: kịch bản deploy lỗi (G5-26.3), báo cáo riêng")
    for name in ("run", "quiet"):
        p = sub.add_parser(name)
        p.add_argument("--batch", required=True)
        p.add_argument("--api", help="Gốc backend (mặc định ClusterIP của svc aiops-backend)")
        p.add_argument("--user", default="sre2")
        if name == "run":
            p.add_argument("--only", nargs="*", help="Chỉ chạy các case này")
            p.add_argument("--redo", nargs="*", help="Chạy lại các case này dù đã xong (snapshot cũ đổi tên .prev-*)")
            p.add_argument("--mem-reset", type=float, default=MEM_RESET_RATIO,
                           help="Ngưỡng memory/limit để restart deployment trước case (0 = tắt)")
            p.add_argument("--no-baseline", action="store_true", help="Không chờ tín hiệu về nền trước khi tiêm (G3-04)")
        else:
            p.add_argument("--hours", type=float, default=8)
    args = ap.parse_args(argv)
    return {"plan": cmd_plan, "run": cmd_run, "quiet": cmd_quiet}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
