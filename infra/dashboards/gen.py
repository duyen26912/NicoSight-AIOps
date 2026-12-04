#!/usr/bin/env python3
"""Generates the Online Boutique Grafana dashboards (dashboards-as-code).

    python3 dashboards/gen.py      -> writes dashboards/*.json
    make dashboards                -> regenerate + apply as ConfigMaps
    APP_NAMESPACE=shop python3 dashboards/gen.py out/render/dashboards
                                   -> G4-19: namespace khác boutique, ghi ra thư mục khác (JSON trong git giữ boutique)

Mô phỏng dashboard một đội SRE thật dùng hằng ngày, KHÔNG phải dashboard
được thiết kế quanh các kịch bản chaos:
  aiops-incident-overview  "Online Boutique · Overview"
      SLO người dùng (availability, latency SLI, error budget, burn rate),
      business KPI (orders/min), RED cho mọi service, workload health,
      tài nguyên node (USE), service map, alert đang firing.
  aiops-service-detail     "Online Boutique · Service"
      RED theo operation, dependencies (inbound/outbound), tài nguyên pod
      (usage vs request vs limit), network, pod lifecycle.
Rollout và alert SEV0/SEV1 (`critical`, `error`; G5-37) hiện thành annotation trên mọi đồ thị.
UID giữ nguyên để link cũ (backend, deck) không gãy.
"""
import json
import os
import pathlib
import sys

DS = {"type": "prometheus", "uid": "prometheus"}
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent
NS = f'namespace="{os.environ.get("APP_NAMESPACE") or "boutique"}"'
NOISE = 'server!~"user|unknown|[0-9.]+"'
SLO = 0.999                   # frontend availability objective
SLO_LAT_MS = "500.0"          # latency SLI: request served under 500 ms
POD2SVC = '"service", "$1", "pod", "(.+)-[a-z0-9]+-[a-z0-9]{5}"'
_id = 0


def nid():
    global _id
    _id += 1
    return _id


def tgt(expr, legend="", ref="A", instant=False, fmt="time_series"):
    return {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref,
            "instant": instant, "range": not instant, "format": fmt}


def pos(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def ts(title, targets, unit="short", gp=None, desc="", stack=False, thresholds=None,
       max_=None, min_=None, bars=False, overrides=()):
    fc = {"unit": unit, "custom": {"lineWidth": 1, "fillOpacity": 10 if not bars else 80,
                                   "showPoints": "never", "spanNulls": True,
                                   "drawStyle": "bars" if bars else "line",
                                   "stacking": {"mode": "normal" if stack else "none"}}}
    if max_ is not None:
        fc["max"] = max_
    if min_ is not None:
        fc["min"] = min_
    if thresholds:
        fc["thresholds"] = {"mode": "absolute", "steps": thresholds}
        fc["custom"]["thresholdsStyle"] = {"mode": "dashed"}
    return {"id": nid(), "type": "timeseries", "title": title, "description": desc,
            "datasource": DS, "gridPos": gp, "targets": targets,
            "fieldConfig": {"defaults": fc, "overrides": list(overrides)},
            "options": {"legend": {"displayMode": "table", "placement": "right",
                                   "calcs": ["mean", "max", "lastNotNull"], "sortBy": "Max",
                                   "sortDesc": True},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def stat(title, expr, unit="short", gp=None, steps=None, desc="", decimals=None, text=None):
    d = {"unit": unit, "thresholds": {"mode": "absolute",
                                      "steps": steps or [{"color": "green", "value": None}]},
         "color": {"mode": "thresholds"}}
    if decimals is not None:
        d["decimals"] = decimals
    if text:
        d["mappings"] = text
    return {"id": nid(), "type": "stat", "title": title, "description": desc,
            "datasource": DS, "gridPos": gp, "targets": [tgt(expr, instant=True)],
            "fieldConfig": {"defaults": d, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "background",
                        "graphMode": "none", "textMode": "value"}}


def up(v):    # higher is worse: green -> orange -> red
    return [{"color": "green", "value": None}, {"color": "orange", "value": v[0]},
            {"color": "red", "value": v[1]}]


def down(v):  # lower is worse: red -> orange -> green
    return [{"color": "red", "value": None}, {"color": "orange", "value": v[0]},
            {"color": "green", "value": v[1]}]


def row(title, y):
    return {"id": nid(), "type": "row", "title": title, "collapsed": False,
            "gridPos": pos(0, y, 24, 1), "panels": []}


def line(v, color="red"):
    return [{"color": "transparent", "value": None}, {"color": color, "value": v}]


# ---- shared expressions ---------------------------------------------------
P99 = "aiops:service_latency_p99_seconds:2m"
ERR = "aiops:service_error_ratio:1m"
RPS = "aiops:service_request_rate:1m"
FIRING = 'ALERTS{alertstate="firing", alertname!~"Watchdog|InfoInhibitor"}'
FE = 'service_name="frontend", span_kind="SPAN_KIND_SERVER"'
NOT_HEALTH = 'span_name!~".*grpc.health.*"'


def fe_err(w):        # frontend 5xx ratio over window w
    return (f'(sum(rate(traces_span_metrics_calls_total{{{FE}, http_response_status_code=~"5.."}}[{w}])) or vector(0))'
            f' / sum(rate(traces_span_metrics_calls_total{{{FE}}}[{w}]))')


def fe_fast(w):       # share of frontend requests faster than the latency SLI
    return (f'sum(rate(traces_span_metrics_duration_milliseconds_bucket{{{FE}, le="{SLO_LAT_MS}"}}[{w}]))'
            f' / sum(rate(traces_span_metrics_duration_milliseconds_count{{{FE}}}[{w}]))')


def fe_q(phi, w="2m"):
    return (f'histogram_quantile({phi}, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket'
            f'{{{FE}}}[{w}]))) / 1000')


ORDERS = ('sum(rate(traces_span_metrics_calls_total{service_name="checkoutservice",'
          ' span_name="hipstershop.CheckoutService/PlaceOrder", span_kind="SPAN_KIND_SERVER"}[5m])) * 60')


def by_svc(inner):    # per-pod series -> per-service series
    return f'sum by (service) (label_replace({inner}, {POD2SVC}))'


CPU_POD = f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{NS}, container!="", container!="POD"}}[2m]))'
MEM_POD = f'sum by (pod) (container_memory_working_set_bytes{{{NS}, container!="", container!="POD"}})'
CPU_LIM = f'sum by (pod) (kube_pod_container_resource_limits{{{NS}, resource="cpu"}})'
MEM_LIM = f'sum by (pod) (kube_pod_container_resource_limits{{{NS}, resource="memory"}})'

# node (USE)
NODE_CPU = '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[2m]))'
NODE_MEM = '1 - sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes)'
NODE_DISK = '1 - sum(node_filesystem_avail_bytes{mountpoint="/"}) / sum(node_filesystem_size_bytes{mountpoint="/"})'
NODE_LOAD = 'sum(node_load5) / count(node_cpu_seconds_total{mode="idle"})'


def overview():
    p, y = [], 0
    rng = "$__range"
    p.append(row("User-facing SLO (frontend · objective 99.9% availability, 500 ms latency)", y))
    y += 1
    p += [
        stat("Availability (range)", f"1 - ({fe_err(rng)})", "percentunit", pos(0, y, 4, 4),
             down([0.995, SLO]), decimals=3,
             desc="1 - tỉ lệ HTTP 5xx của frontend trong khoảng thời gian đang chọn."),
        stat("Error budget left (range)", f"clamp_min(1 - ({fe_err(rng)}) / {1 - SLO:.4f}, -1)",
             "percentunit", pos(4, y, 4, 4), down([0, 0.5]), decimals=0,
             desc="Phần error budget (0.1% request được phép lỗi) còn lại trong khoảng đang chọn."),
        stat("Requests < 500 ms (range)", fe_fast(rng), "percentunit", pos(8, y, 4, 4),
             down([0.95, 0.99]), decimals=2),
        stat("p95 latency (now)", fe_q(0.95), "s", pos(12, y, 4, 4), up([0.3, 0.5])),
        stat("Traffic (now)", 'sum(rate(traces_span_metrics_calls_total{%s}[2m]))' % FE, "reqps",
             pos(16, y, 4, 4)),
        stat("Orders / min", ORDERS, "short", pos(20, y, 4, 4), decimals=1,
             steps=[{"color": "blue", "value": None}]),
    ]
    y += 4
    p += [
        ts("Frontend requests by status", [tgt(
            f'sum by (http_response_status_code) (rate(traces_span_metrics_calls_total{{{FE}}}[2m]))',
            "{{http_response_status_code}}")], "reqps", pos(0, y, 8, 8), stack=True,
            overrides=[{"matcher": {"id": "byRegexp", "options": "5.."},
                        "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}]}]),
        ts("Frontend latency", [tgt(fe_q(0.5), "p50", "A"), tgt(fe_q(0.95), "p95", "B"),
                                tgt(fe_q(0.99), "p99", "C")], "s", pos(8, y, 8, 8),
           thresholds=line(0.5)),
        ts("Error budget burn rate", [tgt(f"({fe_err('5m')}) / {1 - SLO:.4f}", "5m", "A"),
                                      tgt(f"({fe_err('1h')}) / {1 - SLO:.4f}", "1h", "B")],
           "short", pos(16, y, 8, 8), thresholds=line(14.4), min_=0,
           desc="Multi-window burn rate (Google SRE workbook). 1 = tiêu đúng budget; 14.4 trên cả"
                " cửa sổ 5m và 1h = page."),
    ]
    y += 8
    p.append(row("Services (RED)", y))
    y += 1
    tbl_q = [
        tgt(RPS, ref="A", instant=True, fmt="table"),
        tgt(ERR, ref="B", instant=True, fmt="table"),
        tgt(P99, ref="C", instant=True, fmt="table"),
        tgt(by_svc(CPU_POD) + " / " + by_svc(CPU_LIM), ref="D", instant=True, fmt="table"),
        tgt(by_svc(MEM_POD) + " / " + by_svc(MEM_LIM), ref="E", instant=True, fmt="table"),
        tgt(by_svc(f'increase(kube_pod_container_status_restarts_total{{{NS}}}[1h])'),
            ref="F", instant=True, fmt="table"),
    ]

    def col(name, unit, steps=None, decimals=None, gauge=False):
        props = [{"id": "unit", "value": unit}]
        if decimals is not None:
            props.append({"id": "decimals", "value": decimals})
        if steps:
            props += [{"id": "thresholds", "value": {"mode": "absolute", "steps": steps}},
                      {"id": "custom.cellOptions",
                       "value": {"type": "gauge", "mode": "basic"} if gauge else
                       {"type": "color-text"}}]
        return {"matcher": {"id": "byName", "options": name}, "properties": props}
    p.append({
        "id": nid(), "type": "table", "title": "Service health", "datasource": DS,
        "gridPos": pos(0, y, 24, 9), "targets": tbl_q,
        "transformations": [
            {"id": "merge", "options": {}},
            {"id": "organize", "options": {
                "excludeByName": {"Time": True},
                "renameByName": {"service": "Service", "Value #A": "Req/s", "Value #B": "Errors",
                                 "Value #C": "p99", "Value #D": "CPU / limit",
                                 "Value #E": "Memory / limit", "Value #F": "Restarts (1h)"},
                "indexByName": {"service": 0, "Value #A": 1, "Value #B": 2, "Value #C": 3,
                                "Value #D": 4, "Value #E": 5, "Value #F": 6}}},
            {"id": "sortBy", "options": {"sort": [{"field": "Service"}]}}],
        "fieldConfig": {"defaults": {"custom": {"align": "auto"}}, "overrides": [
            col("Req/s", "reqps", decimals=2),
            col("Errors", "percentunit", up([0.001, 0.01]), 2),
            col("p99", "s", up([0.25, 0.8])),
            col("CPU / limit", "percentunit", up([0.7, 0.9]), 0, gauge=True),
            col("Memory / limit", "percentunit", up([0.75, 0.9]), 0, gauge=True),
            col("Restarts (1h)", "short", up([1, 3]), 0),
            {"matcher": {"id": "byName", "options": "Service"}, "properties": [
                {"id": "links", "value": [{"title": "Service detail",
                                           "url": "/d/aiops-service-detail?var-service=${__value.text}&${__url_time_range}"}]}]}]},
        "options": {"showHeader": True, "cellHeight": "sm"}})
    y += 9
    p += [
        ts("Request rate", [tgt(RPS, "{{service}}")], "reqps", pos(0, y, 8, 8)),
        ts("Error ratio", [tgt(ERR, "{{service}}")], "percentunit", pos(8, y, 8, 8),
           thresholds=line(0.01)),
        ts("p99 latency", [tgt(P99, "{{service}}")], "s", pos(16, y, 8, 8)),
    ]
    y += 8
    p.append(row("Workloads (namespace boutique)", y))
    y += 1
    p += [
        ts("CPU usage by service", [tgt(by_svc(CPU_POD), "{{service}}")], "short",
           pos(0, y, 8, 8), stack=True, desc="Cores."),
        ts("Memory working set by service", [tgt(by_svc(MEM_POD), "{{service}}")], "bytes",
           pos(8, y, 8, 8), stack=True),
        ts("Unavailable replicas / restarts",
           [tgt(f'sum by (deployment) (kube_deployment_spec_replicas{{{NS}}}'
                f' - kube_deployment_status_replicas_available{{{NS}}}) > 0', "unavailable {{deployment}}", "A"),
            tgt(by_svc(f'increase(kube_pod_container_status_restarts_total{{{NS}}}[5m])') + " > 0",
                "restarts {{service}}", "B")],
           "short", pos(16, y, 8, 8), bars=True, desc="Trống = mọi deployment đủ replica, không restart."),
    ]
    y += 8
    p.append(row("Node (USE)", y))
    y += 1
    p += [
        stat("CPU utilisation", NODE_CPU, "percentunit", pos(0, y, 3, 4), up([0.7, 0.9]), decimals=0),
        stat("Memory utilisation", NODE_MEM, "percentunit", pos(3, y, 3, 4), up([0.8, 0.9]), decimals=0),
        stat("Load5 / core", NODE_LOAD, "short", pos(0, y + 4, 3, 4), up([0.8, 1.5]), decimals=2),
        stat("Root disk used", NODE_DISK, "percentunit", pos(3, y + 4, 3, 4), up([0.8, 0.9]), decimals=0),
        ts("CPU / memory", [tgt(NODE_CPU, "cpu", "A"), tgt(NODE_MEM, "memory", "B")], "percentunit",
           pos(6, y, 9, 8), max_=1, min_=0),
        ts("Network & disk",
           [tgt('sum(rate(node_network_receive_bytes_total{device=~"eth0|tailscale0"}[2m]))', "net rx", "A"),
            tgt('sum(rate(node_network_transmit_bytes_total{device=~"eth0|tailscale0"}[2m]))', "net tx", "B"),
            tgt('sum(rate(node_disk_read_bytes_total{device="vda"}[2m]))', "disk read", "C"),
            tgt('sum(rate(node_disk_written_bytes_total{device="vda"}[2m]))', "disk write", "D")],
           "Bps", pos(15, y, 9, 8)),
    ]
    y += 8
    p.append(row("Service map & active alerts", y))
    y += 1
    # Topology as a node graph: frames are recognised by field names (id / source,target).
    p.append({
        "id": nid(), "type": "nodeGraph", "title": "Service map (req/s)",
        "description": "Từ OTel service_graph. cartservice/adservice không có tracing (virtual node).",
        "datasource": DS, "gridPos": pos(0, y, 12, 12),
        "targets": [
            tgt('label_replace(label_replace(label_join(sum by (client, server) '
                f'(rate(traces_service_graph_request_total{{client!="user",{NOISE}}}[5m])) > 0,'
                ' "id", "->", "client", "server"), "source", "$1", "client", "(.*)"),'
                ' "target", "$1", "server", "(.*)")', ref="edges", instant=True, fmt="table"),
        ],
        # Edges-only frame: the node graph derives nodes from source/target.
        "transformations": [
            {"id": "labelsToFields", "options": {"mode": "columns"}},
            {"id": "merge", "options": {}},
            {"id": "organize", "options": {
                "excludeByName": {"Time": True, "client": True, "server": True, "__name__": True},
                "renameByName": {"Value": "mainstat", "Value #edges": "mainstat"}}}],
        "fieldConfig": {"defaults": {"unit": "reqps", "decimals": 2}, "overrides": []},
        "options": {}})
    p.append({
        "id": nid(), "type": "table", "title": "Active alerts",
        "datasource": DS, "gridPos": pos(12, y, 12, 12),
        "targets": [tgt(FIRING, instant=True, fmt="table")],
        "transformations": [{"id": "organize", "options": {
            "excludeByName": {"__name__": True, "Value": True, "alertstate": True, "container": True,
                              "endpoint": True, "instance": True, "job": True, "prometheus": True,
                              "uid": True, "server": True, "namespace": True},
            "indexByName": {"Time": 0, "severity": 1, "service": 2, "alertname": 3, "signal": 4}}},
            {"id": "sortBy", "options": {"sort": [{"field": "severity"}]}}],
        "fieldConfig": {"defaults": {}, "overrides": [
            {"matcher": {"id": "byName", "options": "severity"}, "properties": [
                {"id": "custom.cellOptions", "value": {"type": "color-background"}},
                {"id": "mappings", "value": [{"type": "value", "options": {
                    "critical": {"color": "dark-red", "index": 0},
                    "error": {"color": "red", "index": 1},
                    "warning": {"color": "orange", "index": 2},
                    "info": {"color": "blue", "index": 3}}}]}]}]},
        "options": {"showHeader": True}})
    return dash("aiops-incident-overview", "Online Boutique · Overview", p,
                links=[{"title": "Service detail", "type": "link", "url": "/d/aiops-service-detail"}])


def detail():
    s = 'service="$service"'
    pod = f'{NS},pod=~"$service-[a-z0-9]+-[a-z0-9]{{5}}"'
    cpu = f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{pod},container!="",container!="POD"}}[2m]))'
    mem = f'sum by (pod) (container_memory_working_set_bytes{{{pod},container!="",container!="POD"}})'
    p, y = [], 0
    p += [
        stat("Traffic", f"{RPS}{{{s}}}", "reqps", pos(0, y, 4, 4)),
        stat("Error ratio", f"{ERR}{{{s}}}", "percentunit", pos(4, y, 4, 4), up([0.001, 0.01]),
             decimals=2),
        stat("p99", f"{P99}{{{s}}}", "s", pos(8, y, 4, 4), up([0.25, 0.8])),
        stat("CPU / limit", f"sum({cpu}) / sum(kube_pod_container_resource_limits{{{pod},resource=\"cpu\"}})",
             "percentunit", pos(12, y, 4, 4), up([0.7, 0.9]), decimals=0),
        stat("Memory / limit", f"sum({mem}) / sum(kube_pod_container_resource_limits{{{pod},resource=\"memory\"}})",
             "percentunit", pos(16, y, 4, 4), up([0.75, 0.9]), decimals=0),
        stat("Replicas available",
             f'sum(kube_deployment_status_replicas_available{{{NS},deployment="$service"}})'
             f' / sum(kube_deployment_spec_replicas{{{NS},deployment="$service"}})',
             "percentunit", pos(20, y, 4, 4), down([0.5, 1]), decimals=0),
    ]
    y += 4
    p.append(row("RED", y))
    y += 1

    def q(phi):
        return (f'histogram_quantile({phi}, sum by (le) (rate(traces_service_graph_request_client_seconds_bucket'
                f'{{server="$service",client!="user"}}[2m])))'
                f' or histogram_quantile({phi}, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket'
                f'{{service_name="$service",span_kind="SPAN_KIND_SERVER",{NOT_HEALTH}}}[2m]))) / 1000')
    op = f'service_name="$service",span_kind="SPAN_KIND_SERVER",{NOT_HEALTH}'
    p += [
        ts("Requests by operation",
           [tgt(f'sum by (span_name) (rate(traces_span_metrics_calls_total{{{op}}}[2m]))', "{{span_name}}", "A"),
            tgt(f'{RPS}{{{s}}} unless on () count(traces_span_metrics_calls_total{{{op}}})', "all (callers' view)", "B")],
           "reqps", pos(0, y, 8, 8), stack=True,
           desc="Service không có tracing (cartservice, adservice) chỉ có số liệu từ phía caller."),
        ts("Errors", [tgt(f"{ERR}{{{s}}}", "error ratio")], "percentunit", pos(8, y, 8, 8),
           thresholds=line(0.01)),
        ts("Latency", [tgt(q(0.5), "p50", "A"), tgt(q(0.95), "p95", "B"), tgt(q(0.99), "p99", "C")],
           "s", pos(16, y, 8, 8)),
    ]
    y += 8
    p.append(row("Dependencies", y))
    y += 1
    rate_e = 'sum by (client, server) (rate(traces_service_graph_request_total{{{f}}}[2m]))'
    p99_e = ('histogram_quantile(0.99, sum by (client, server, le) (rate(traces_service_graph_request_client_seconds_bucket'
             '{{{f}}}[2m])))')
    err_e = ('(sum by (client, server) (rate(traces_service_graph_request_failed_total{{{f}}}[2m]))'
             ' or 0 * sum by (client, server) (rate(traces_service_graph_request_total{{{f}}}[2m])))'
             ' / sum by (client, server) (rate(traces_service_graph_request_total{{{f}}}[2m]))')
    inb = 'server="$service",client!="user"'
    outb = f'client="$service",{NOISE}'
    p += [
        ts("Inbound: req/s by caller", [tgt(rate_e.format(f=inb), "{{client}}")], "reqps", pos(0, y, 8, 8)),
        ts("Outbound: req/s by dependency", [tgt(rate_e.format(f=outb), "{{server}}")], "reqps", pos(8, y, 8, 8)),
        ts("Outbound: p99 by dependency", [tgt(p99_e.format(f=outb), "{{server}}")], "s", pos(16, y, 8, 8)),
    ]
    y += 8
    p += [ts("Outbound: error ratio by dependency", [tgt(err_e.format(f=outb), "{{server}}")],
             "percentunit", pos(0, y, 24, 6), thresholds=line(0.01))]
    y += 6
    p.append(row("Resources", y))
    y += 1

    def res(metric, kind):
        return f'max(kube_pod_container_resource_{kind}{{{pod},resource="{metric}"}})'
    dashed = [{"matcher": {"id": "byRegexp", "options": "request|limit"}, "properties": [
        {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
        {"id": "custom.fillOpacity", "value": 0}]}]
    p += [
        ts("CPU (cores)", [tgt(cpu, "{{pod}}", "A"), tgt(res("cpu", "requests"), "request", "B"),
                           tgt(res("cpu", "limits"), "limit", "C")], "short", pos(0, y, 8, 8),
           overrides=dashed, min_=0),
        ts("Memory working set", [tgt(mem, "{{pod}}", "A"), tgt(res("memory", "requests"), "request", "B"),
                                  tgt(res("memory", "limits"), "limit", "C")], "bytes", pos(8, y, 8, 8),
           overrides=dashed, min_=0),
        ts("CPU throttling",
           [tgt(f'sum by (pod) (rate(container_cpu_cfs_throttled_periods_total{{{pod},container!=""}}[2m]))'
                f' / sum by (pod) (rate(container_cpu_cfs_periods_total{{{pod},container!=""}}[2m]))', "{{pod}}")],
           "percentunit", pos(16, y, 8, 8), max_=1, min_=0),
    ]
    y += 8
    p += [
        ts("Network I/O",
           [tgt(f'sum by (pod) (rate(container_network_receive_bytes_total{{{pod}}}[2m]))', "rx {{pod}}", "A"),
            tgt(f'-sum by (pod) (rate(container_network_transmit_bytes_total{{{pod}}}[2m]))', "tx {{pod}}", "B")],
           "Bps", pos(0, y, 12, 7), desc="rx dương, tx âm."),
        ts("Restarts", [tgt(f'sum by (pod) (increase(kube_pod_container_status_restarts_total{{{pod}}}[5m]))',
                            "{{pod}}")], "short", pos(12, y, 6, 7), bars=True, min_=0),
        ts("Pod phase", [tgt(f'sum by (phase) (kube_pod_status_phase{{{pod}}}) > 0', "{{phase}}")],
           "short", pos(18, y, 6, 7), stack=True, bars=True, min_=0),
    ]
    var = {"name": "service", "label": "Service", "type": "query", "datasource": DS,
           "query": {"query": f'label_values(kube_deployment_spec_replicas{{{NS},deployment!="loadgenerator"}}, deployment)',
                     "refId": "svc"},
           "definition": f'label_values(kube_deployment_spec_replicas{{{NS},deployment!="loadgenerator"}}, deployment)',
           "refresh": 2, "sort": 1, "current": {"text": "frontend", "value": "frontend"}}
    return dash("aiops-service-detail", "Online Boutique · Service", p, variables=[var],
                links=[{"title": "Overview", "type": "link", "url": "/d/aiops-incident-overview",
                        "keepTime": True}])


ANNOTATIONS = [
    {"name": "SEV0/SEV1 alerts", "datasource": DS, "enable": True, "iconColor": "red",
     "expr": 'ALERTS{alertstate="firing", severity=~"critical|error"}', "step": "30s",
     "titleFormat": "{{alertname}}", "textFormat": "{{service}}", "tagKeys": "service,signal",
     "useValueForTime": False},
    {"name": "Rollouts", "datasource": DS, "enable": True, "iconColor": "blue",
     "expr": 'changes(kube_deployment_status_observed_generation{namespace="boutique"}[1m]) > 0',
     "step": "30s", "titleFormat": "rollout {{deployment}}", "tagKeys": "deployment",
     "useValueForTime": False},
]


def dash(uid, title, panels, variables=(), links=()):
    return {"uid": uid, "title": title, "tags": ["online-boutique", "sre", "itops-03"],
            "timezone": "browser", "schemaVersion": 39, "version": 1, "editable": True,
            "refresh": "30s", "time": {"from": "now-1h", "to": "now"}, "graphTooltip": 1,
            "annotations": {"list": ANNOTATIONS},
            "templating": {"list": list(variables)}, "links": list(links), "panels": panels}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for d in (overview(), detail()):
        f = OUT / f"{d['uid']}.json"
        f.write_text(json.dumps(d, indent=1) + "\n")
        print("wrote", f.name, len(d["panels"]), "panels")
