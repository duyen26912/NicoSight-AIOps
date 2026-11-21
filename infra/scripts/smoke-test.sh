#!/usr/bin/env bash
# End-to-end telemetry checks: does every signal the agent needs actually exist?
# Needs only curl + python3 + kubectl (no jq on the server).
set -uo pipefail
PROM="${PROM:-http://127.0.0.1:30090}"
fail=0
ok()  { printf "  ok   %s\n" "$*"; }
bad() { printf "  FAIL %s\n" "$*"; fail=1; }
# json <python-expr over d>   e.g. json 'len(d["data"]["result"])'
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
q()   { curl -fsS --get "$PROM/api/v1/query" --data-urlencode "query=$1" | json 'len(d["data"]["result"])'; }

echo "Prometheus targets"
down=$(curl -fsS "$PROM/api/v1/targets?state=active" | json 'sum(t["health"]!="up" for t in d["data"]["activeTargets"])')
[[ "$down" == 0 ]] && ok "all active targets up" || bad "$down targets not up"

echo "Saturation (cAdvisor, kube-state-metrics)"
n=$(q 'container_memory_working_set_bytes{namespace="boutique",container!="",container!="POD"}')
[[ "$n" -ge 12 ]] && ok "memory series for $n boutique containers" || bad "cAdvisor memory: $n series"
n=$(q 'kube_pod_container_status_restarts_total{namespace="boutique"}')
[[ "$n" -ge 12 ]] && ok "restart counters: $n" || bad "kube-state-metrics: $n series"

echo "Golden signals + topology (from traces)"
# 5m window: email/payment only see ~0.05 req/s, a 1m window can be empty.
n=$(q 'sum by (server)(increase(traces_service_graph_request_total{server!~"user|unknown|[0-9.]+"}[5m])) > 0')
[[ "$n" -ge 10 ]] && ok "traffic seen for $n services (incl. virtual cart/ad)" || bad "traffic: $n services"
n=$(q 'aiops:service_latency_p99_seconds:2m')
[[ "$n" -ge 10 ]] && ok "p99 latency for $n services" || bad "p99 latency: $n services"
edges=$(curl -fsS --get "$PROM/api/v1/query" --data-urlencode \
  'query=sum by (client, server)(rate(traces_service_graph_request_total{client!="user",server!~"user|unknown|[0-9.]+"}[2m])) > 0' \
  | json '" ".join(sorted(r["metric"]["client"]+">"+r["metric"]["server"] for r in d["data"]["result"]))')
for e in frontend\>checkoutservice checkoutservice\>paymentservice frontend\>cartservice recommendationservice\>productcatalogservice; do
  [[ " $edges " == *" $e "* ]] && ok "edge $e" || bad "missing edge $e"
done

echo "Traces (Jaeger API v3)"
svcs=$(kubectl get --raw "/api/v1/namespaces/monitoring/services/jaeger:16686/proxy/api/v3/services" | json 'len(d["services"])')
[[ "$svcs" -ge 8 ]] && ok "jaeger knows $svcs services" || bad "jaeger services: $svcs"

echo "Alerting"
kubectl get --raw "/api/v1/namespaces/monitoring/services/kps-alertmanager:9093/proxy/-/ready" >/dev/null 2>&1 \
  && ok "alertmanager ready" || bad "alertmanager not ready"
groups=$(curl -fsS "$PROM/api/v1/rules" | json '" ".join(g["name"] for g in d["data"]["groups"] if g["name"].startswith("aiops"))')
[[ "$groups" == *aiops.golden-signals* && "$groups" == *aiops.saturation* ]] && ok "rule groups: $groups" || bad "aiops rule groups: '$groups'"
firing=$(curl -fsS "$PROM/api/v1/alerts" | json '" ".join(sorted({a["labels"]["alertname"] for a in d["data"]["alerts"] if a["state"]=="firing" and a["labels"]["alertname"] not in ("Watchdog","InfoInhibitor")}))')
[[ -z "$firing" ]] && ok "no alerts firing at baseline" || printf "  warn firing at baseline: %s\n" "$firing"

echo "Alertmanager -> backend webhook (G3-22: Bearer token)"
am_cfg=$(kubectl get --raw "/api/v1/namespaces/monitoring/services/kps-alertmanager:9093/proxy/api/v2/status" 2>/dev/null \
  | json 'd["config"]["original"]')
[[ "$am_cfg" == *"/etc/alertmanager/secrets/alertmanager-aiops-webhook/token"* ]] \
  && ok "alertmanager sends Authorization from secret alertmanager-aiops-webhook" \
  || bad "alertmanager webhook has no credentials_file (make aiops-webhook)"
sum_of() { kubectl -n "$1" get secret "$2" -o jsonpath="{.data.$3}" 2>/dev/null | base64 -d | sha256sum | cut -c1-16; }
a=$(sum_of aiops aiops-webhook ALERTMANAGER_WEBHOOK_TOKEN); m=$(sum_of monitoring alertmanager-aiops-webhook token)
[[ -n "$a" && "$a" == "$m" && "$a" != "e3b0c44298fc1c14" ]] && ok "same token in aiops/aiops-webhook and monitoring/alertmanager-aiops-webhook" \
  || bad "webhook token secrets missing or different (make aiops-webhook-secret)"
# Gọi từ trong pod backend (localhost, token lấy từ env của chính pod, không in ra): body rỗng, không tạo incident.
codes=$(kubectl -n aiops exec deploy/aiops-backend -c backend -- python -c '
import os, httpx
u = "http://127.0.0.1:8000/api/v1/alerts/alertmanager"
t = os.environ.get("ALERTMANAGER_WEBHOOK_TOKEN") or "unset"  # pod chưa nạp Secret: vẫn gọi được, kết quả sai
print(httpx.post(u, json={"alerts": []}).status_code,
      httpx.post(u, json={"alerts": []}, headers={"Authorization": "Bearer wrong"}).status_code,
      httpx.post(u, json={"alerts": []}, headers={"Authorization": f"Bearer {t}"}).status_code)' 2>/dev/null)
[[ "$codes" == "401 401 200" ]] && ok "backend webhook: no token 401, wrong token 401, right token 200" \
  || bad "backend webhook auth: got '${codes:-error}' (want '401 401 200')"
failed=$(curl -fsS --get "$PROM/api/v1/query" --data-urlencode \
  'query=sum(increase(alertmanager_notifications_failed_total{integration="webhook"}[15m]))' \
  | json 'round(float(d["data"]["result"][0]["value"][1])) if d["data"]["result"] else 0')
[[ "$failed" == 0 ]] && ok "no failed webhook notifications in 15m" || bad "$failed failed webhook notifications in 15m (401?)"

exit $fail
