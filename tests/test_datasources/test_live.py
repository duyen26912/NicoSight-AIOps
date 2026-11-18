"""datasources/live.py với Prometheus / Jaeger / K8s API giả (không cần cluster)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from src.config import Settings
from src.datasources.base import DataSource, TimeWindow
from src.datasources.live import DataSourceError, LiveDataSource

NOW = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
PROM = "http://prom.test:9090"
JAEGER = "http://jaeger.test:16686"


def _settings(**kw):
    return Settings(_env_file=None, prometheus_url=PROM, jaeger_url=JAEGER, **kw)


def _vec(metric: dict, value: float) -> dict:
    return {"metric": metric, "value": [NOW.timestamp(), str(value)]}


class FakeProm:
    """Trả kết quả theo câu PromQL, ghi lại các request."""

    def __init__(self):
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        q = request.url.params.get("query", "")
        if request.url.path == "/api/v1/query_range":
            t0 = float(request.url.params["start"])
            values = [[t0, "0.5"], [t0 + 15, "NaN"], [t0 + 30, "0.7"]]
            result = [{"metric": {"service": "checkoutservice"}, "values": values}]
            if "error_ratio" in q:
                result.append({"metric": {"server": "x"}, "values": values})  # không có nhãn service → bỏ
            return httpx.Response(200, json={"status": "success", "data": {"resultType": "matrix", "result": result}})
        if request.url.path == "/api/v1/query":
            if "failed_total" in q:
                res = [_vec({"client": "checkoutservice", "server": "paymentservice"}, 4)]
            else:
                res = [
                    _vec({"client": "user", "server": "frontend"}, 100),
                    _vec({"client": "checkoutservice", "server": "paymentservice"}, 40),
                    _vec({"client": "user", "server": "paymentservice"}, 3),
                ]
            return httpx.Response(200, json={"status": "success", "data": {"resultType": "vector", "result": res}})
        if request.url.path == "/api/v3/traces":
            return httpx.Response(200, json=JAEGER_V3)
        return httpx.Response(404)


JAEGER_V3 = {
    "result": {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "checkoutservice"}}]},
                "scopeSpans": [
                    {
                        "spans": [
                            {"traceId": "t1", "name": "PlaceOrder", "startTimeUnixNano": "1794736800000000000",
                             "endTimeUnixNano": "1794736800250000000", "status": {}},
                            {"traceId": "t1", "name": "Charge", "startTimeUnixNano": "1794736800100000000",
                             "endTimeUnixNano": "1794736800200000000", "status": {"code": 2}},
                            {"traceId": "t2", "name": "PlaceOrder", "startTimeUnixNano": "1794736805000000000",
                             "endTimeUnixNano": "1794736805010000000", "status": {}},
                        ]
                    }
                ],
            },
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "frontend"}}]},
                "scopeSpans": [{"spans": [{"traceId": "t1", "name": "GET /cart", "startTimeUnixNano": "1",
                                           "endTimeUnixNano": "2"}]}],
            },
        ]
    }
}


@pytest.fixture
def prom():
    return FakeProm()


@pytest.fixture
def ds(prom):
    return LiveDataSource(settings=_settings(), http=httpx.Client(transport=httpx.MockTransport(prom)), now=lambda: NOW)


def test_satisfies_protocol(ds):
    assert isinstance(ds, DataSource)


def test_window_uses_setting(ds):
    w = ds.window()
    assert w.end == NOW and w.duration == timedelta(minutes=15)


def test_metrics_range_query_golden_signals(ds, prom):
    w = TimeWindow.last(timedelta(minutes=10), NOW)
    series = ds.metrics(w, services=["checkoutservice"])
    assert {s.signal for s in series} == {"request_rate", "error_ratio", "latency_p99_seconds"}
    assert all(s.service == "checkoutservice" for s in series)
    assert [x.value for x in series[0].samples] == [0.5, 0.7]  # NaN bị bỏ
    queries = [r.url.params["query"] for r in prom.requests]
    assert 'aiops:service_error_ratio:1m{service=~"checkoutservice"}' in queries
    assert all(r.url.path == "/api/v1/query_range" for r in prom.requests)
    assert prom.requests[0].url.params["step"] == "15"


def test_topology_queries_service_graph_over_window(ds, prom):
    w = TimeWindow.last(timedelta(minutes=10), NOW)
    edges = {(e.client, e.server): e for e in ds.topology(w)}
    assert edges[("checkoutservice", "paymentservice")].failed == 4
    assert edges[("user", "paymentservice")].requests == 3  # thô: làm sạch là việc của evidence/topology
    q = [r.url.params["query"] for r in prom.requests]
    assert any("traces_service_graph_request_total[600s]" in x for x in q)
    assert float(prom.requests[0].url.params["time"]) == NOW.timestamp()


def test_prometheus_error_raises(prom):
    def broken(request):
        return httpx.Response(200, json={"status": "error", "error": "bad query"})

    ds = LiveDataSource(settings=_settings(), http=httpx.Client(transport=httpx.MockTransport(broken)), now=lambda: NOW)
    with pytest.raises(DataSourceError, match="bad query"):
        ds.metrics(ds.window())


def test_traces_from_jaeger_v3(ds, prom):
    traces = ds.traces("checkoutservice", ds.window())
    assert [t.trace_id for t in traces] == ["t2", "t1"]  # mới nhất trước
    t1 = traces[1]
    assert t1.operation == "PlaceOrder" and t1.error and t1.duration_ms == pytest.approx(250)
    assert not traces[0].error
    req = prom.requests[-1]
    assert req.url.params["query.service_name"] == "checkoutservice"
    assert req.url.params["query.start_time_min"].endswith("Z")


class FakeCore:
    def __init__(self):
        self.calls = []

    def list_namespaced_pod(self, ns, label_selector):
        assert ns == "boutique"
        cs = [SimpleNamespace(restart_count=2)]
        pod = SimpleNamespace(metadata=SimpleNamespace(name="paymentservice-abc"), status=SimpleNamespace(container_statuses=cs))
        return SimpleNamespace(items=[pod])

    def read_namespaced_pod_log(self, name, ns, **kw):
        self.calls.append(kw)
        return "old crash: OOM\n" if kw["previous"] else "line 1\n\nline 2\n"


def test_logs_include_previous_container_after_restart():
    core = FakeCore()
    ds = LiveDataSource(settings=_settings(), http=httpx.Client(transport=httpx.MockTransport(FakeProm())), core_v1=core, now=lambda: NOW)
    lines = ds.logs("paymentservice", TimeWindow.last(timedelta(minutes=5), NOW))
    assert [(ln.line, ln.previous) for ln in lines] == [("line 1", False), ("line 2", False), ("old crash: OOM", True)]
    assert core.calls[0]["since_seconds"] == 300
    assert core.calls[1]["previous"] is True


class FakePodsCore:
    """Pod có container trước kết thúc vì OOM, container hiện tại đang chạy (MVP-27: cần mốc thời gian)."""

    def list_namespaced_pod(self, ns, label_selector):
        assert label_selector == "app=paymentservice"
        created = datetime(2026, 11, 18, 4, 0, tzinfo=UTC)
        cs = SimpleNamespace(
            ready=True,
            restart_count=13,
            state=SimpleNamespace(waiting=None, running=SimpleNamespace(started_at=datetime(2026, 11, 18, 7, 48, 31))),
            last_state=SimpleNamespace(terminated=SimpleNamespace(
                reason="OOMKilled", finished_at=datetime(2026, 11, 18, 7, 48, 30, tzinfo=UTC))),
        )
        pod = SimpleNamespace(
            metadata=SimpleNamespace(name="paymentservice-7f6dd7cd7f-rfv4n", creation_timestamp=created),
            status=SimpleNamespace(phase="Running", container_statuses=[cs]),
        )
        return SimpleNamespace(items=[pod])


def test_pods_carry_timestamps_for_window_filtering():
    ds = LiveDataSource(settings=_settings(), http=httpx.Client(transport=httpx.MockTransport(FakeProm())),
                        core_v1=FakePodsCore(), now=lambda: NOW)
    (p,) = ds.pods("paymentservice")
    assert p.restarts == 13 and p.last_terminated_reason == "OOMKilled"
    assert p.last_terminated_at == datetime(2026, 11, 18, 7, 48, 30, tzinfo=UTC)
    assert p.started_at == datetime(2026, 11, 18, 7, 48, 31, tzinfo=UTC)  # naive → UTC
    assert p.created_at == datetime(2026, 11, 18, 4, 0, tzinfo=UTC)
