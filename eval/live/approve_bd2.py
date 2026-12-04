"""G5-28 bd2: tự động bước người (sre1 gửi duyệt, lead1 duyệt) theo ủy quyền, luật cố định (runs/bd2/PROTOCOL.md).

Chỉ duyệt đề xuất `draft` của agent, `rollout_undo productcatalogservice`, dry-run OK, incident mở sau `--since`.
Đi qua API như dashboard: backend vẫn kiểm policy, SoD, IC, recheck dry-run. Mật khẩu đọc từ Secret lúc chạy.
"""

from __future__ import annotations

import argparse
import base64
import http.cookiejar
import json
import os
import subprocess
import time
import urllib.request
from datetime import UTC, datetime

KC = os.path.expanduser("~/.kube/config")


def kubectl(*a: str) -> str:
    return subprocess.run(["kubectl", *a], capture_output=True, text=True, check=True,
                          env={**os.environ, "KUBECONFIG": KC}).stdout


class Client:
    def __init__(self, base: str, user: str, password: str):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.call("POST", "/auth/login", {"username": user, "password": password})

    def call(self, method: str, path: str, body=None):
        req = urllib.request.Request(self.base + path, method=method, headers={"Content-Type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            return json.loads(self.op.open(req, timeout=20).read() or b"null")
        except urllib.error.HTTPError as e:
            return {"_http": e.code, "_body": e.read().decode()[:300]}


def log(path: str, **kw) -> None:
    kw = {"at": datetime.now(UTC).isoformat(timespec="seconds"), **kw}
    print(json.dumps(kw, ensure_ascii=False), flush=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="ISO UTC; chỉ xét incident mở sau mốc này")
    ap.add_argument("--log", required=True)
    args = ap.parse_args()
    be = kubectl("-n", "aiops", "get", "svc", "aiops-backend", "-o", "jsonpath={.spec.clusterIP}")
    pw = {k: base64.b64decode(v).decode() for k, v in json.loads(
        kubectl("-n", "aiops", "get", "secret", "aiops-auth-passwords", "-o", "jsonpath={.data}")).items()}
    base = f"http://{be}:8000/api/v1"
    sre, lead = Client(base, "sre1", pw["sre1"]), Client(base, "lead1", pw["lead1"])
    handled: set[str] = set()
    while True:
        for inc in sre.call("GET", "/incidents") or []:
            if inc["opened_at"] < args.since:
                continue
            for p in (sre.call("GET", f"/incidents/{inc['id']}") or {}).get("proposals", []):
                if p["id"] in handled or p["status"] != "draft":
                    continue
                handled.add(p["id"])
                ok = (p["created_by"] == "agent" and p["action"] == "rollout_undo"
                      and p["target"] == "productcatalogservice" and (p.get("dry_run") or {}).get("ok"))
                info = {"incident": inc["id"], "proposal": p["id"], "action": p["action"], "target": p["target"],
                        "from_revision": p.get("from_revision"), "revision": p.get("revision"),
                        "undo_diff": p.get("undo_diff"), "created_at": p["created_at"]}
                if not ok:
                    log(args.log, event="skip", reason="không khớp luật duyệt", **info)
                    continue
                r1 = sre.call("POST", f"/proposals/{p['id']}/submit")
                log(args.log, event="submit", result=r1.get("status", r1), **info)
                if r1.get("status") != "pending":
                    continue
                r2 = lead.call("POST", f"/proposals/{p['id']}/approve", {"comment": "bd2: duyệt tự động theo giao thức"})
                log(args.log, event="approve", result=r2.get("status", r2), **info)
        time.sleep(5)


if __name__ == "__main__":
    main()
