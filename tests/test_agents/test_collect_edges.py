"""G3-05: latency theo cạnh gọi, đo phía caller (bench b1 finding F8, c14).

Span server của callee không chứa độ trễ mạng do Chaos Mesh tiêm → agent thấy trace callee ~0ms và loại nó.
Cạnh client → server (histogram service_graph) thì có. Bucket thô nên chỉ đưa cạnh bất thường (c04, c06).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from src.agents.collect import _edge_latency_evidence
from src.config import Settings
from src.datasources.base import MetricSeries, Sample, TimeWindow
from src.datasources.live import EDGE_LATENCY_SIGNAL, LiveDataSource
from src.datasources.recording import RecordedDataSource, RecordingDataSource, save_recording
from src.evidence.ledger import EvidenceLedger

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(T0, T0 + timedelta(minutes=10))
SPLIT = T0 + timedelta(minutes=6)


def _series(edge: str, base: float, recent: float) -> MetricSeries:
    samples = [Sample(T0 + timedelta(seconds=30 * i), base if i < 12 else recent) for i in range(20)]
    return MetricSeries(service=edge, signal=EDGE_LATENCY_SIGNAL, samples=samples)


def test_anomalous_edge_is_evidence_on_callee():
    ledger = EvidenceLedger()
    _edge_latency_evidence([_series("checkoutservice->productcatalogservice", 0.005, 0.9)],
                           {"productcatalogservice": SPLIT}, ledger)
    (e,) = ledger.all()
    assert e.service == "productcatalogservice" and e.source == "traces"
    assert "checkoutservice → productcatalogservice (đo phía checkoutservice)" in e.text
    assert e.text.endswith("[bất thường]")


def test_flat_edge_is_not_exculpatory_evidence():
    # b1 c06: callee hỏng trả lỗi nhanh, p99 cạnh vẫn kẹt ở bucket 5ms → dòng "bình thường" làm agent loại callee.
    ledger = EvidenceLedger()
    _edge_latency_evidence([_series("checkoutservice->cartservice", 0.005, 0.005)], {"cartservice": SPLIT}, ledger)
    assert len(ledger) == 0


def test_edge_split_falls_back_to_caller_and_skips_unrelated():
    ledger = EvidenceLedger()
    _edge_latency_evidence([_series("frontend->adservice", 0.005, 0.5), _series("a->b", 0.005, 0.5)],
                           {"frontend": SPLIT}, ledger)
    assert [e.service for e in ledger.all()] == ["adservice"]


def _prom(request: httpx.Request) -> httpx.Response:
    t0 = float(request.url.params["start"])
    values = [[t0, "0.005"], [t0 + 15, "NaN"], [t0 + 30, "0.9"]]
    result = [{"metric": {"client": c, "server": s}, "values": values}
              for c, s in [("checkoutservice", "productcatalogservice"), ("user", "frontend"), ("x", "y")]]
    return httpx.Response(200, json={"status": "success", "data": {"resultType": "matrix", "result": result}})


def test_live_edge_latency_filters_user_and_unrelated_edges():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params.get("query", ""))
        return _prom(request)

    ds = LiveDataSource(settings=Settings(_env_file=None, prometheus_url="http://prom.test:9090"),
                        http=httpx.Client(transport=httpx.MockTransport(handler)), now=lambda: WINDOW.end)
    (ms,) = ds.edge_latency(WINDOW, ["productcatalogservice", "frontend"])
    assert ms.service == "checkoutservice->productcatalogservice" and ms.signal == EDGE_LATENCY_SIGNAL
    assert [s.value for s in ms.samples] == [0.005, 0.9]  # NaN bị bỏ
    assert "traces_service_graph_request_client_seconds_bucket" in seen[0]


class _EdgeOnly:
    def window(self) -> TimeWindow:
        return WINDOW

    def edge_latency(self, window, services=None):
        return [_series("checkoutservice->productcatalogservice", 0.005, 0.9)]


def test_edge_latency_is_recorded_and_replayed(tmp_path):
    rec = RecordingDataSource(_EdgeOnly())
    live = rec.edge_latency(WINDOW, ["productcatalogservice"])
    path = save_recording(tmp_path, incident_id="inc-e", window=WINDOW, alerts=[], recorder=rec)
    ds = RecordedDataSource.load(path)
    assert ds.edge_latency(WINDOW, ["productcatalogservice"]) == live and not ds.misses
