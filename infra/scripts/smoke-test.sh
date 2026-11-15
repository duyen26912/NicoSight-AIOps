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

exit $fail
