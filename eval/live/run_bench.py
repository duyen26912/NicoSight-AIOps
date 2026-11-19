"""Runner benchmark live (MVP-20): tiêm chaos theo kế hoạch, chờ chẩn đoán, chụp snapshot, sang case kế.

Ba lệnh:

    # 1. Sinh kế hoạch (nhãn) — chạy ở máy dev (cần repo), COMMIT trước khi chạy.
    python eval/live/run_bench.py plan --batch b1 --reps 2 --seed 1

    # 2. Chạy kế hoạch — trên node k3s (vd. trong `screen`), chỉ cần python3 + pyyaml + kubectl.
    python3 eval/live/run_bench.py run --batch b1 [--user sre2] [--only c01]

    # 3. Đo thời gian yên (FP): không tiêm, ghi incident tự mở.
    python3 eval/live/run_bench.py quiet --batch b1 --hours 8

Kết quả ở `eval/live/runs/<batch>/`:
    plan.yaml             nhãn (scenario, service, fault_type) theo thứ tự tiêm — viết TRƯỚC khi tiêm
    events.jsonl          nhật ký runner (resume: case đã `case_done` thì bỏ qua)
    cases/<case>.json     snapshot: ChaosRun, incident mở trong cửa sổ (chi tiết + RCA), mẫu RAM/CPU host
    recordings/*.json.gz  recording chẩn đoán (MVP-22) copy từ pod backend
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
# Can thiệp môi trường (findings F3): container dùng > ngưỡng này của memory limit trước khi tiêm thì rollout restart
# deployment đó. Ghi event `env_reset` + vào snapshot; report phải nêu. 0 = tắt.
MEM_RESET_RATIO = 0.80
BOUTIQUE = "boutique"
_MEM_RATIO_Q = (
    'max by (pod) (container_memory_working_set_bytes{namespace="boutique",container!="",container!="POD"}'
    ' / on (pod, container) kube_pod_container_resource_limits{namespace="boutique",resource="memory"})'
)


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
    scenarios = list(CHAOS_SCENARIOS)
    order: list = []
    for _ in range(100):  # xáo trộn, không để cùng kịch bản đứng liền nhau
        order = [s for s in scenarios for _ in range(args.reps)]
        rng.shuffle(order)
        if all(a.id != b.id for a, b in zip(order, order[1:], strict=False)):
            break
    plan = {
        "batch": args.batch,
        "created_at": now().isoformat(timespec="seconds"),
        "seed": args.seed,
        "purpose": args.purpose,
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
        self.plan = yaml.safe_load((self.dir / "plan.yaml").read_text(encoding="utf-8"))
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


def open_incidents(api: Api) -> list[dict]:
    return [i for i in api.get("/incidents") if i["status"] != "resolved"]


def prometheus_url() -> str:
    ip = kubectl("-n", "monitoring", "get", "svc", "kps-prometheus", "-o", "jsonpath={.spec.clusterIP}").strip()
    return f"http://{ip}:9090"


def memory_ratios() -> dict[str, float]:
    """pod → working set / memory limit (Prometheus). Lỗi thì trả rỗng (không chặn đợt chạy)."""
    try:
        url = prometheus_url() + "/api/v1/query?" + urllib.parse.urlencode({"query": _MEM_RATIO_Q})
        with urllib.request.urlopen(url, timeout=15) as r:
            res = json.loads(r.read())["data"]["result"]
        return {x["metric"]["pod"]: float(x["value"][1]) for x in res}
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


def wait_clean(api: Api, batch: Batch, case_id: str) -> bool:
    """Chờ: không có chaos đang chạy, mọi incident resolved, đã yên ≥ SETTLE, hết cooldown của tài khoản."""
    deadline = now() + MAX_WAIT_CLEAN
    quiet_since: datetime | None = None
    while now() < deadline:
        st = api.get("/chaos")
        busy = st.get("active") is not None
        opened = open_incidents(api)
        cooldown = parse_dt(st.get("cooldown_until"))
        if busy or opened:
            quiet_since = None
            log(f"{case_id}: chờ môi trường sạch (chaos={'có' if busy else 'không'}, incident mở={len(opened)})")
        else:
            quiet_since = quiet_since or now()
            ready = now() - quiet_since >= SETTLE and (cooldown is None or now() >= cooldown)
            if ready:
                return True
        time.sleep(30)
    batch.event("dirty", case=case_id, open_incidents=[i["id"] for i in open_incidents(api)])
    return False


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


def run_case(api: Api, batch: Batch, case: dict) -> None:
    cid = case["id"]
    resets = reset_high_memory(batch, cid, MEM_RESET_RATIO)
    clean = wait_clean(api, batch, cid)
    pod_before = backend_pod()
    batch.event("case_start", case=cid, scenario=case["scenario"], clean=clean, backend=pod_before)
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
    for case in cases:
        try:
            run_case(api, batch, case)
        except Exception as e:  # không dừng cả đợt vì 1 case; case không có case_done sẽ chạy lại khi resume
            log(f"{case['id']}: LỖI {e}")
            batch.event("case_error", case=case["id"], error=str(e))
    audit = api.get("/audit?limit=1000")
    (batch.dir / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1), encoding="utf-8")
    batch.event("run_done")
    log("xong")
    return 0


def cmd_quiet(args) -> int:
    batch = Batch(args.batch)
    api = Api(args.api or backend_url(), args.user, password_for(args.user))
    api.login()
    start = now()
    end = start + timedelta(hours=args.hours)
    batch.event("quiet_start", hours=args.hours, backend=backend_pod())
    log(f"quiet tới {end:%Y-%m-%d %H:%M:%S}")
    seen: dict[str, dict] = {}
    host = []
    while now() < end:
        if api.get("/chaos").get("active") is not None:
            log("CẢNH BÁO: có chaos đang chạy trong thời gian yên")
            batch.event("quiet_violation")
        for inc in api.get("/incidents"):
            if parse_dt(inc["opened_at"]) >= start and inc["id"] not in seen:
                seen[inc["id"]] = inc
                log(f"quiet: incident {inc['id']} services={inc.get('services')}")
        host.append(host_sample())
        time.sleep(60)
    out = {"start": start.isoformat(), "end": now().isoformat(), "hours": args.hours,
           "incidents": [api.get(f"/incidents/{i}") for i in seen], "backend": backend_pod(), "host": host}
    (batch.dir / "quiet.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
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
        else:
            p.add_argument("--hours", type=float, default=8)
    args = ap.parse_args(argv)
    return {"plan": cmd_plan, "run": cmd_run, "quiet": cmd_quiet}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
