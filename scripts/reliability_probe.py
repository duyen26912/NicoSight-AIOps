#!/usr/bin/env python3
"""Phép thử phục hồi (G6-4) trên cluster testing `khuathieu-server`. Chỉ dùng stdlib, chạy trên chính server.

    scp scripts/reliability_probe.py khuathieu-server:/tmp/ && ssh khuathieu-server python3 /tmp/reliability_probe.py <test>...

Test: baseline, backend-pod-delete, backend-kill-mid-diagnosis, postgres-down, jaeger-down, llm-unreachable, resolve.
Mỗi test in 1 dòng `RESULT {json}`. Gây lỗi thật (xoá pod, scale về 0, đổi env rồi `rollout undo`), nên script từ
chối chạy khi tên node không phải `khuathieu-server` (không chạy trên production). Server này nhận CD của `develop`:
chỉ chạy khi không có lượt CD nào đang / sắp chạy và đã hỏi người dùng.

Alert giả tên `G64*`, fingerprint `g64-<tên>`; `resolve` gửi bản resolved để đóng incident thử. Mật khẩu `sre1` và
token webhook đọc từ Secret lúc chạy, không in ra. API gọi thẳng ClusterIP của Service `aiops-backend`.
"""

from __future__ import annotations

import base64
import datetime as dt
import http.cookiejar
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ALLOWED_NODE = "khuathieu-server"
os.environ.setdefault("KUBECONFIG", os.path.expanduser("~/.kube/config"))
FINAL = ("uncertain", "awaiting_approval", "resolved", "failed")
FAKE_ALERTS = (("G64Baseline", "frontend"), ("G64KillMidDiagnosis", "frontend"), ("G64DuringPgOutage", "cartservice"),
               ("G64AfterPgOutage", "emailservice"), ("G64JaegerDown", "checkoutservice"),
               ("G64LlmUnreachable", "productcatalogservice"))


def kc(*args: str, check: bool = True) -> str:
    return subprocess.run(["kubectl", *args], check=check, capture_output=True, text=True).stdout


def secret(name: str, key: str) -> str:
    return base64.b64decode(kc("-n", "aiops", "get", "secret", name, "-o", f"jsonpath={{.data.{key}}}")).decode()


def log(*a: object) -> None:
    print(f"[{dt.datetime.now(dt.UTC):%H:%M:%S}]", *a, flush=True)


BASE = ""


class Api:
    def __init__(self) -> None:
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def req(self, method: str, path: str, body: object = None, headers: dict | None = None, timeout: float = 10):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(BASE + path, data=data, method=method,
                                   headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with self.op.open(r, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw[:200].decode(errors="replace")
        except Exception as e:  # timeout, connection refused: ghi lại để báo cáo
            return None, f"{type(e).__name__}: {e}"

    def login(self, user: str = "sre1"):
        return self.req("POST", "/api/v1/auth/login",
                        {"username": user, "password": secret("aiops-auth-passwords", user)})[0]

    def alert(self, name: str, service: str, status: str = "firing"):
        token = secret("aiops-webhook", "ALERTMANAGER_WEBHOOK_TOKEN")
        body = {"version": "4", "status": status, "receiver": "g64", "alerts": [{
            "status": status, "fingerprint": "g64-" + name.lower(),
            "labels": {"alertname": name, "severity": "warning", "service": service, "namespace": "boutique",
                       "signal": "errors"},
            "annotations": {"summary": f"G6-4 reliability test ({name})"},
            "startsAt": dt.datetime.now(dt.UTC).isoformat()}]}
        return self.req("POST", "/api/v1/alerts/alertmanager", body, {"Authorization": f"Bearer {token}"})

    def incident(self, iid: str) -> dict:
        b = self.req("GET", f"/api/v1/incidents/{iid}")[1]
        return b if isinstance(b, dict) else {}


def wait(pred, timeout: float, step: float = 0.5) -> float | None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if pred():
            return time.monotonic() - t0
        time.sleep(step)
    return None


def healthz() -> bool:
    return Api().req("GET", "/healthz", timeout=2)[0] == 200


def health_db() -> bool:
    s, b = Api().req("GET", "/health", timeout=5)
    return s == 200 and isinstance(b, dict) and bool(b["db"].get("ok"))


def poll_incident(api: Api, iid: str, timeout: float = 400):
    seen: list = []
    t0 = time.monotonic()
    body: dict = {}
    while time.monotonic() - t0 < timeout:
        body = api.incident(iid)
        st = body.get("status", "?")
        if not seen or seen[-1][1] != st:
            seen.append((round(time.monotonic() - t0, 1), st))
            log("  incident", iid, "→", st)
        if st in FINAL:
            return round(time.monotonic() - t0, 1), body, seen
        time.sleep(2)
    return None, body, seen


def rca(body: dict) -> dict:
    r = body.get("rca") or {}
    return {k: r.get(k) for k in ("root_cause", "fault_type", "confidence", "uncertain_reason", "cost_usd", "elapsed_s",
                                  "summary")}


def backend_pod() -> str:
    return kc("-n", "aiops", "get", "pod", "-l", "app=aiops-backend", "-o", "jsonpath={.items[0].metadata.name}")


def restart_probe(action) -> dict:
    """Chạy action, đo lúc /healthz bắt đầu lỗi, lúc OK lại và lúc /health báo db.ok."""
    t0 = time.monotonic()
    action()
    wait(lambda: not healthz(), 60, 0.25)
    down = time.monotonic() - t0
    wait(healthz, 300, 0.25)
    up = time.monotonic() - t0
    wait(health_db, 120)
    return {"healthz_down_after_s": round(down, 1), "healthz_ok_after_s": round(up, 1),
            "db_ok_after_s": round(time.monotonic() - t0, 1)}


def new_incident(api: Api, name: str, service: str, out: dict, timeout: float = 400) -> None:
    s, b = api.alert(name, service)
    out["webhook"] = s
    iid = b["results"][0]["incident_id"] if s == 200 else None
    out["incident"] = iid
    if iid:
        out["t_final_s"], body, out["states"] = poll_incident(api, iid, timeout)
        out["rca"] = rca(body)


def run(name: str) -> dict:
    out: dict = {"test": name, "start_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    api = Api()
    api.login()
    if name == "baseline":
        new_incident(api, "G64Baseline", "frontend", out)
    elif name == "backend-pod-delete":
        before = api.req("GET", "/api/v1/incidents")[1]
        out["pod_before"] = pod = backend_pod()
        out.update(restart_probe(lambda: kc("-n", "aiops", "delete", "pod", pod, "--wait=false")))
        out["old_session_after_restart"] = api.req("GET", "/api/v1/auth/me")[0]
        after = Api()
        out["login_after"] = after.login()
        out["incidents_before_after"] = [len(before), len(after.req("GET", "/api/v1/incidents")[1])]
    elif name == "backend-kill-mid-diagnosis":
        s, b = api.alert("G64KillMidDiagnosis", "frontend")
        iid = out["incident"] = b["results"][0]["incident_id"]
        wait(lambda: api.incident(iid).get("status") == "diagnosing", 30)
        time.sleep(5)
        pod = backend_pod()
        out.update(restart_probe(lambda: kc("-n", "aiops", "delete", "pod", pod, "--wait=false")))
        t_up = time.monotonic()
        out["status_after_restart"] = api.incident(iid).get("status")
        log("  sau restart:", out["status_after_restart"])
        out["rediagnose_now"] = api.req("POST", f"/api/v1/incidents/{iid}/diagnose")
        while time.monotonic() - t_up < 480:  # watchdog stale_diagnosis_s = 360 s
            s, _ = api.req("POST", f"/api/v1/incidents/{iid}/diagnose")
            if s == 202:
                break
            time.sleep(10)
        out["rediagnose_status"] = s
        out["rediagnose_accepted_after_up_s"] = round(time.monotonic() - t_up, 1)
        out["t_final_s"], body, out["states"] = poll_incident(api, iid)
        out["rca"] = rca(body)
    elif name == "postgres-down":
        t0 = time.monotonic()
        kc("-n", "aiops", "scale", "sts/aiops-postgres", "--replicas=0")
        try:
            wait(lambda: not health_db(), 90, 0.25)
            out["db_down_after_s"] = round(time.monotonic() - t0, 1)
            kc("-n", "aiops", "wait", "--for=delete", "pod/aiops-postgres-0", "--timeout=90s", check=False)
            out["during_outage"] = {
                "healthz": healthz(),
                "auth_me_old_session": api.req("GET", "/api/v1/auth/me", timeout=20)[0],
                "list_incidents": api.req("GET", "/api/v1/incidents", timeout=20),
                "webhook": api.alert("G64DuringPgOutage", "cartservice")[0],
                "login_new": Api().login(),
            }
            log("  trong lúc DB sập:", json.dumps(out["during_outage"], ensure_ascii=False, default=str)[:500])
            time.sleep(max(0.0, 60 - (time.monotonic() - t0)))
        finally:
            t1 = time.monotonic()
            kc("-n", "aiops", "scale", "sts/aiops-postgres", "--replicas=1")
            wait(health_db, 300)
            out["db_outage_total_s"] = round(time.monotonic() - t0, 1)
            out["db_ok_after_scale_up_s"] = round(time.monotonic() - t1, 1)
        out["list_incidents_after"] = api.req("GET", "/api/v1/incidents")[0]
        out["pod_restarts_backend"] = kc("-n", "aiops", "get", "pod", backend_pod(), "-o",
                                         "jsonpath={.status.containerStatuses[0].restartCount}")
        new_incident(api, "G64AfterPgOutage", "emailservice", out)
    elif name == "jaeger-down":
        kc("-n", "monitoring", "scale", "deploy/jaeger", "--replicas=0")
        kc("-n", "monitoring", "wait", "--for=delete", "pod", "-l", "app.kubernetes.io/name=jaeger", "--timeout=90s",
           check=False)
        try:
            new_incident(api, "G64JaegerDown", "checkoutservice", out)
        finally:
            t0 = time.monotonic()
            kc("-n", "monitoring", "scale", "deploy/jaeger", "--replicas=1")
            kc("-n", "monitoring", "rollout", "status", "deploy/jaeger", "--timeout=180s", check=False)
            out["jaeger_ready_after_s"] = round(time.monotonic() - t0, 1)
    elif name == "llm-unreachable":
        # LLM_BASE_URL → 192.0.2.1 (TEST-NET-1, không định tuyến được), xong `rollout undo` về template cũ
        rev = "jsonpath={.metadata.annotations.deployment\\.kubernetes\\.io/revision}"
        out["rev_before"] = kc("-n", "aiops", "get", "deploy/aiops-backend", "-o", rev)
        kc("-n", "aiops", "set", "env", "deploy/aiops-backend", "-c", "backend", "LLM_BASE_URL=http://192.0.2.1:81/v1")
        kc("-n", "aiops", "rollout", "status", "deploy/aiops-backend", "--timeout=300s")
        wait(health_db, 120)
        try:
            api = Api()
            api.login()
            new_incident(api, "G64LlmUnreachable", "productcatalogservice", out)
        finally:
            t0 = time.monotonic()
            kc("-n", "aiops", "rollout", "undo", "deploy/aiops-backend")
            kc("-n", "aiops", "rollout", "status", "deploy/aiops-backend", "--timeout=300s")
            wait(health_db, 120)
            out["rollback_s"] = round(time.monotonic() - t0, 1)
            out["rev_after"] = kc("-n", "aiops", "get", "deploy/aiops-backend", "-o", rev)
            env = kc("-n", "aiops", "set", "env", "deploy/aiops-backend", "-c", "backend", "--list")
            out["llm_base_url_override_left"] = "192.0.2.1" in env
    elif name == "resolve":
        for alert_name, service in FAKE_ALERTS:
            s, b = api.alert(alert_name, service, status="resolved")
            out[alert_name] = [s, [r["outcome"] for r in b["results"]] if isinstance(b, dict) else b]
    else:
        raise SystemExit(f"không có test {name}")
    return out


def main() -> None:
    global BASE
    node = kc("get", "nodes", "-o", "jsonpath={.items[0].metadata.name}")
    if node != ALLOWED_NODE:
        raise SystemExit(f"Chỉ chạy trên {ALLOWED_NODE} (node hiện tại: {node}). Không thử lỗi trên production.")
    ip = kc("-n", "aiops", "get", "svc", "aiops-backend", "-o", "jsonpath={.spec.clusterIP}")
    BASE = f"http://{ip}:8000"
    for name in sys.argv[1:]:
        print("RESULT " + json.dumps(run(name), ensure_ascii=False, default=str), flush=True)


if __name__ == "__main__":
    main()
