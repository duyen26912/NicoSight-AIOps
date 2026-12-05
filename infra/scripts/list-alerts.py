"""Đọc danh sách alert qua loopback từ pod backend. Cookie phiên được truyền qua stdin."""

import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

request = Request("http://127.0.0.1:8000/api/v1/alerts", headers={"Cookie": f"itops_session={sys.stdin.read().strip()}"})
try:
    with urlopen(request, timeout=15) as response:
        alerts = json.load(response)
except HTTPError as exc:
    if exc.code == 401:
        raise SystemExit("AIOPS_SESSION không hợp lệ hoặc đã hết hạn") from None
    raise

for alert in alerts:
    print(f"{alert['received_at']} {alert['status']:8} {str(alert['severity']):8} "
          f"{str(alert['service']):22} {alert['alertname']}")
