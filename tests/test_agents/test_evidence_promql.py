"""G4-23.2: evidence metrics / cạnh gọi mang PromQL đã chạy (`ref.query`) để dashboard mở Prometheus đúng truy vấn.

PromQL ghi vào evidence là CÙNG biểu thức `LiveDataSource` đã gửi, thu hẹp nhãn về đúng chuỗi evidence nói tới.
Replay (RCAEval) không có PromQL → không có `ref.query` (evidence replay giữ nguyên). `ref` không vào prompt.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from src.agents.collect import _edge_error_evidence, _edge_latency_evidence, _series_evidence
from src.config import Settings
from src.datasources.base import MetricSeries, Sample, TimeWindow
from src.datasources.live import (
    EDGE_FAILED_SIGNAL,
    EDGE_LATENCY_SIGNAL,
    EDGE_REQUEST_SIGNAL,
    GOLDEN_SIGNAL_QUERIES,
    RESOURCE_QUERIES,
    LiveDataSource,
    edge_selector,
    golden_query,
    resource_query,
)
from src.datasources.recording import _series
from src.evidence.ledger import EvidenceLedger

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(T0, T0 + timedelta(minutes=10))
SPLIT = T0 + timedelta(minutes=6)


def _ts(i: int) -> datetime:
    return T0 + timedelta(seconds=40 * i)


def _live(rows_for):
    """Prometheus giả: `rows_for(query)` → danh sách (metric, giá trị) cho mọi mốc; ghi lại câu PromQL đã nhận."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        q = request.url.params["query"]
        seen.append(q)
        t0 = float(request.url.params["start"])
        result = [{"metric": m, "values": [[t0 + 40 * i, str(v)] for i in range(3)]} for m, v in rows_for(q)]
        return httpx.Response(200, json={"status": "success", "data": {"resultType": "matrix", "result": result}})

    ds = LiveDataSource(settings=Settings(_env_file=None, prometheus_url="http://prom.test:9090"),
                        http=httpx.Client(transport=httpx.MockTransport(handler)), now=lambda: WINDOW.end)
    return ds, seen


# ---------------- PromQL của một chuỗi ----------------
def test_golden_query_is_the_rule_narrowed_to_one_service():
    assert golden_query("latency_p99_seconds", "paymentservice") == \
        'aiops:service_latency_p99_seconds:2m{service="paymentservice"}'
    assert golden_query("không_có", "x") is None
    assert golden_query("error_ratio", 'a"b') == 'aiops:service_error_ratio:1m{service="a\\"b"}'  # thoát nháy


def test_resource_query_filters_pods_of_service_and_aggregates_like_code():
    q = resource_query("cpu_cores", "paymentservice", "boutique")
    assert q == ('sum(sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="boutique",'
                 'pod=~"paymentservice|paymentservice-[a-z0-9]{6,10}-[a-z0-9]{5}",container!="",container!="POD"}[1m])))')
    ratio = resource_query("memory_limit_ratio", "paymentservice", "boutique")
    assert ratio.startswith("max(") and ratio.count('pod=~"paymentservice|') == 2  # cả tử và mẫu
    assert "{ns}" not in ratio
    assert resource_query("cpu_cores", "Bad Name", "boutique") is None  # không dựng regex từ tên lạ
    assert resource_query("không_có", "paymentservice", "boutique") is None


def test_edge_selector_quotes_labels():
    assert edge_selector("checkoutservice", "cartservice") == '{client="checkoutservice",server="cartservice"}'


# ---------------- LiveDataSource gắn query vào chuỗi ----------------
def test_live_metrics_attach_per_service_query_and_keep_sent_query():
    ds, seen = _live(lambda q: [({"service": "checkoutservice"}, 0.5), ({"service": "cartservice"}, 0.1)])
    series = ds.metrics(WINDOW, services=["checkoutservice", "cartservice"])
    assert 'aiops:service_error_ratio:1m{service=~"checkoutservice|cartservice"}' in seen  # câu gửi đi không đổi
    by = {(s.service, s.signal): s.query for s in series}
    assert by[("cartservice", "error_ratio")] == 'aiops:service_error_ratio:1m{service="cartservice"}'
    assert len(by) == 2 * len(GOLDEN_SIGNAL_QUERIES)


def test_live_resources_attach_query():
    ds, seen = _live(lambda q: [({"pod": "paymentservice-5bfff7cddc-nd9js"}, 0.2)])
    series = ds.resources(WINDOW, services=["paymentservice"])
    assert {s.signal for s in series} == set(RESOURCE_QUERIES)
    cpu = next(s for s in series if s.signal == "cpu_cores")
    assert cpu.query == resource_query("cpu_cores", "paymentservice", "boutique")
    assert all('pod=~"' not in q for q in seen)  # câu gửi đi vẫn lấy cả namespace


def test_live_edges_attach_query():
    edge = {"client": "checkoutservice", "server": "cartservice"}
    ds, seen = _live(lambda q: [(edge, 1.0)])
    (lat,) = ds.edge_latency(WINDOW, services=["cartservice"])
    sel = '{client="checkoutservice",server="cartservice"}'
    assert lat.signal == EDGE_LATENCY_SIGNAL
    assert lat.query == ("histogram_quantile(0.99, sum by (client, server, le) "
                         f"(rate(traces_service_graph_request_client_seconds_bucket{sel}[2m])))")
    req, failed = ds.edge_errors(WINDOW, services=["cartservice"])
    assert req.query == f"sum by (client, server) (rate(traces_service_graph_request_total{sel}[2m]))"
    assert failed.query == f"sum by (client, server) (rate(traces_service_graph_request_failed_total{sel}[2m]))"
    assert all("{client=" not in q for q in seen)  # câu gửi đi không đổi


# ---------------- evidence chép query ----------------
def _flat_then_jump(query: str | None, service="paymentservice", signal="latency_p99_seconds"):
    return MetricSeries(service, signal, [Sample(_ts(i), 0.1 if _ts(i) < SPLIT else 2.0) for i in range(15)], query)


def test_metric_evidence_carries_query_only_when_series_has_one():
    ledger = EvidenceLedger()
    _series_evidence([_flat_then_jump("Q_LIVE")], {"paymentservice": SPLIT}, ledger, "metrics.golden")
    _series_evidence([_flat_then_jump(None, service="cartservice")], {"cartservice": SPLIT}, ledger, "metrics.golden")
    live, replay = ledger.all()
    assert live.ref["query"] == "Q_LIVE" and live.ref["tool"] == "metrics.golden"
    assert "query" not in replay.ref  # replay: không tự dựng PromQL
    assert "Q_LIVE" not in ledger.render()  # PromQL không vào prompt


def test_restart_evidence_carries_query():
    ms = MetricSeries("paymentservice", "restarts", [Sample(_ts(i), 0 if _ts(i) < SPLIT else 2) for i in range(15)],
                      "Q_RESTART")
    ledger = EvidenceLedger()
    _series_evidence([ms], {"paymentservice": SPLIT}, ledger, "metrics.resources")
    assert ledger.all()[0].ref == {"tool": "metrics.resources", "signal": "restarts", "query": "Q_RESTART"}


def test_edge_latency_evidence_carries_query():
    ms = _flat_then_jump("Q_EDGE", service="checkoutservice->cartservice", signal=EDGE_LATENCY_SIGNAL)
    ledger = EvidenceLedger()
    _edge_latency_evidence([ms], {"cartservice": SPLIT}, ledger)
    (e,) = ledger.all()
    assert e.ref["query"] == "Q_EDGE" and e.ref["client"] == "checkoutservice"


def test_edge_error_evidence_query_is_failed_over_requests():
    name = "checkoutservice->cartservice"
    req = MetricSeries(name, EDGE_REQUEST_SIGNAL, [Sample(_ts(i), 2.0) for i in range(15)], "REQ")
    failed = MetricSeries(name, EDGE_FAILED_SIGNAL, [Sample(_ts(i), 0.0 if _ts(i) < SPLIT else 1.0) for i in range(15)],
                          "FAIL")
    ledger = EvidenceLedger()
    _edge_error_evidence([req, failed], {"cartservice": SPLIT}, ledger)
    (e,) = ledger.all()
    assert e.ref["query"] == "FAIL / REQ"

    ledger = EvidenceLedger()
    req.query = None  # thiếu một vế → không ghép nửa câu
    _edge_error_evidence([req, failed], {"cartservice": SPLIT}, ledger)
    assert "query" not in ledger.all()[0].ref


def test_recording_round_trips_query_and_reads_old_recordings():
    old = _series({"service": "a", "signal": "cpu_cores", "samples": []})
    assert old.query is None
    new = _series({"service": "a", "signal": "cpu_cores", "samples": [], "query": "Q"})
    assert new.query == "Q"
