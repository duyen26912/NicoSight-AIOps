"""G3-07: tỉ lệ lỗi theo cạnh gọi, có so nền (bench b1 c06 cart-pod-kill).

Callee chết thì lời gọi lỗi nhanh: p99 cạnh (G3-05) không thấy, còn `_edge_evidence` chỉ ghi tổng lỗi cả cửa sổ nên sự
cố ngắn bị pha loãng. Cạnh nào có tỉ lệ lỗi tăng so với nền (và đủ số lời gọi lỗi) mới thành bằng chứng, gắn vào callee.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from src.agents.collect import _edge_error_evidence
from src.config import Settings
from src.datasources.base import MetricSeries, Sample, TimeWindow
from src.datasources.live import (
    EDGE_FAILED_SIGNAL,
    EDGE_REQUEST_SIGNAL,
    DataSourceError,
    LiveDataSource,
)
from src.datasources.recording import RecordedDataSource, RecordingDataSource, save_recording
from src.evidence.ledger import EvidenceLedger

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(T0, T0 + timedelta(minutes=10))
SPLIT = T0 + timedelta(minutes=6)
EDGE = "checkoutservice->cartservice"


# ---------------- LiveDataSource.edge_errors ----------------
def _matrix(rows: dict[tuple[str | None, str | None], list[tuple[float, str]]]) -> httpx.Response:
    result = []
    for (c, s), values in rows.items():
        metric = {k: v for k, v in (("client", c), ("server", s)) if v is not None}
        result.append({"metric": metric, "values": [[t, v] for t, v in values]})
    return httpx.Response(200, json={"status": "success", "data": {"resultType": "matrix", "result": result}})


def _live(handler) -> LiveDataSource:
    return LiveDataSource(settings=Settings(_env_file=None, prometheus_url="http://prom.test:9090"),
                          http=httpx.Client(transport=httpx.MockTransport(handler)), now=lambda: WINDOW.end)


def _serve(req_rows, fail_rows, seen: list[httpx.Request] | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        q = request.url.params["query"]
        return _matrix(fail_rows if "request_failed_total" in q else req_rows)

    return handler


def test_live_edge_errors_fills_missing_failed_with_zero():
    t = T0.timestamp()
    req = {("checkoutservice", "cartservice"): [(t, "2.0"), (t + 15, "2.0"), (t + 30, "2.0")]}
    fail = {("checkoutservice", "cartservice"): [(t + 15, "1.5")]}  # chuỗi failed chỉ có 1 mốc
    ds = _live(_serve(req, fail))
    r, f = ds.edge_errors(WINDOW, ["cartservice"])
    assert r.service == f.service == EDGE and (r.signal, f.signal) == (EDGE_REQUEST_SIGNAL, EDGE_FAILED_SIGNAL)
    assert [s.value for s in r.samples] == [2.0, 2.0, 2.0]
    assert [s.value for s in f.samples] == [0.0, 1.5, 0.0]
    # cạnh không có chuỗi failed nào (chưa từng lỗi) → toàn 0
    ds = _live(_serve(req, {}))
    _, f = ds.edge_errors(WINDOW, ["cartservice"])
    assert [s.value for s in f.samples] == [0.0, 0.0, 0.0]


def test_live_edge_errors_filters_user_unrelated_and_nan():
    t = T0.timestamp()
    ok = [(t, "1.0"), (t + 15, "NaN"), (t + 30, "+Inf"), (t + 45, "3.0")]
    req = {
        ("checkoutservice", "cartservice"): ok,
        ("user", "frontend"): [(t, "1.0")],
        ("x", "y"): [(t, "1.0")],
        (None, "cartservice"): [(t, "1.0")],
        ("checkoutservice", None): [(t, "1.0")],
        ("checkoutservice", "emailservice"): [(t, "NaN")],  # không còn mẫu hữu hạn → bỏ
    }
    fail = {("checkoutservice", "cartservice"): [(t, "NaN"), (t + 45, "0.5")]}
    out = _live(_serve(req, fail)).edge_errors(WINDOW, ["cartservice", "frontend", "emailservice"])
    assert [(m.service, m.signal) for m in out] == [(EDGE, EDGE_REQUEST_SIGNAL), (EDGE, EDGE_FAILED_SIGNAL)]
    assert [s.value for s in out[0].samples] == [1.0, 3.0]  # mốc request NaN/Inf bị bỏ
    assert [s.value for s in out[1].samples] == [0.0, 0.5]  # failed NaN = 0


def test_live_edge_errors_aligns_failed_to_request_timestamps():
    t = T0.timestamp()
    req = {("checkoutservice", "cartservice"): [(t, "1.0"), (t + 15, "1.0"), (t + 30, "1.0")],
           ("a", "cartservice"): [(t, "1.0")]}
    fail = {("checkoutservice", "cartservice"): [(t + 30, "0.7"), (t + 60, "9.0")],  # t+60 không có request
            ("ghost", "cartservice"): [(t, "5.0")]}  # chỉ có failed, không có request → bỏ
    out = _live(_serve(req, fail)).edge_errors(WINDOW, ["cartservice"])
    by = {(m.service, m.signal): m for m in out}
    assert set(by) == {(EDGE, EDGE_REQUEST_SIGNAL), (EDGE, EDGE_FAILED_SIGNAL),
                       ("a->cartservice", EDGE_REQUEST_SIGNAL), ("a->cartservice", EDGE_FAILED_SIGNAL)}
    r, f = by[(EDGE, EDGE_REQUEST_SIGNAL)], by[(EDGE, EDGE_FAILED_SIGNAL)]
    assert [s.ts for s in f.samples] == [s.ts for s in r.samples]
    assert [s.value for s in f.samples] == [0.0, 0.0, 0.7]
    assert r.samples[0].ts == datetime.fromtimestamp(t, UTC)


def test_live_edge_errors_makes_two_queries():
    seen: list[httpx.Request] = []
    _live(_serve({}, {}, seen)).edge_errors(WINDOW, ["cartservice"])
    assert len(seen) == 2
    q = [r.url.params["query"] for r in seen]
    assert "traces_service_graph_request_total" in q[0] and "request_failed_total" not in q[0]
    assert "traces_service_graph_request_failed_total" in q[1]
    assert all("rate(" in x and "[2m]" in x and "sum by (client, server)" in x for x in q)
    assert seen[0].url.params["step"] == seen[1].url.params["step"]
    assert seen[0].url.params["start"] == seen[1].url.params["start"]


def test_live_edge_errors_raises_datasource_error():
    def boom(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="oops")

    with pytest.raises(DataSourceError):
        _live(boom).edge_errors(WINDOW, ["cartservice"])

    def bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "error", "error": "bad query"})

    with pytest.raises(DataSourceError):
        _live(bad).edge_errors(WINDOW, ["cartservice"])


# ---------------- recording ----------------
def _pair(edge: str = EDGE) -> list[MetricSeries]:
    samples = [Sample(T0 + timedelta(seconds=15 * i), 1.0) for i in range(4)]
    return [MetricSeries(edge, EDGE_REQUEST_SIGNAL, samples),
            MetricSeries(edge, EDGE_FAILED_SIGNAL, [Sample(s.ts, 0.0) for s in samples])]


class _ErrOnly:
    def window(self) -> TimeWindow:
        return WINDOW

    def edge_errors(self, window, services=None):
        return _pair()


def test_edge_errors_is_recorded_and_replayed(tmp_path):
    rec = RecordingDataSource(_ErrOnly())
    live = rec.edge_errors(WINDOW, ["cartservice"])
    path = save_recording(tmp_path, incident_id="inc-e", window=WINDOW, alerts=[], recorder=rec)
    ds = RecordedDataSource.load(path)
    assert ds.edge_errors(WINDOW, ["cartservice"]) == live and not ds.misses


def test_old_recording_without_edge_errors_has_no_capability():
    from pathlib import Path

    path = sorted((Path(__file__).parents[2] / "eval/live/runs/b1/recordings").glob("*.json.gz"))[0]
    ds = RecordedDataSource.load(path)
    assert ds.edge_errors is None


def test_recorder_hides_edge_errors_when_inner_lacks_it():
    class _NoErrors:
        def window(self) -> TimeWindow:
            return WINDOW

    assert RecordingDataSource(_NoErrors()).edge_errors is None


# ---------------- _edge_error_evidence ----------------
STEP = 40  # giây; 15 mẫu, mẫu cuối ở T0+560s; mốc chia SPLIT = T0+360s (mẫu thứ 10 trở đi là "gần đây")


def _edge(edge: str, base: tuple[float, float], recent: tuple[float, float], n: int = 15,
          extra: dict[int, tuple[float, float]] | None = None) -> list[MetricSeries]:
    """(request/s, failed/s) cho nền và gần đây; `extra` ghi đè từng mẫu theo chỉ số."""
    ts = [T0 + timedelta(seconds=STEP * i) for i in range(n)]
    vals = [base if t < SPLIT else recent for t in ts]
    for i, v in (extra or {}).items():
        vals[i] = v
    return [MetricSeries(edge, EDGE_REQUEST_SIGNAL, [Sample(t, v[0]) for t, v in zip(ts, vals, strict=True)]),
            MetricSeries(edge, EDGE_FAILED_SIGNAL, [Sample(t, v[1]) for t, v in zip(ts, vals, strict=True)])]


def _run(series: list[MetricSeries], split: dict[str, datetime] | None = None) -> EvidenceLedger:
    ledger = EvidenceLedger()
    _edge_error_evidence(series, {"cartservice": SPLIT} if split is None else split, ledger)
    return ledger


def test_failing_edge_gives_exactly_one_line_on_callee():
    ledger = _run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0), extra={12: (2.0, 1.9)}))
    (e,) = ledger.all()
    assert e.service == "cartservice" and e.source == "traces"
    assert e.text.endswith("[bất thường]")
    peak_ts = T0 + timedelta(seconds=STEP * 12)
    assert e.text == (  # gần đây: (5×1,0 + 1,9) / (6×2,0) = 57,5%; 1,15 lỗi/s × 200s = 230 lời gọi lỗi
        "Lời gọi checkoutservice → cartservice (đo phía checkoutservice) tỉ lệ lỗi: nền 0.0% → gần đây 57.5% "
        f"(khoảng 230 lời gọi lỗi), đỉnh 95.0% lúc {peak_ts:%H:%M:%S} [bất thường]"
    )
    assert e.observed_at == peak_ts
    assert e.ref == {"tool": "service_graph.edge_errors", "client": "checkoutservice", "server": "cartservice",
                     "split_at": SPLIT.isoformat()}


def test_failing_edge_text_has_baseline_recent_and_call_count():
    ledger = _run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)))  # nền 0%, gần đây 50%, 1 lỗi/s × 200s
    (e,) = ledger.all()
    assert "nền 0.0% → gần đây 50.0% (khoảng 200 lời gọi lỗi), đỉnh 50.0%" in e.text


def test_flat_zero_error_edge_gives_no_line():
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 0.0)))) == 0


def test_high_ratio_but_few_failed_calls_gives_no_line():
    # cạnh ít lưu lượng (~0,09 req/s): tỉ lệ nhảy 11% nhưng chỉ ~2 lời gọi lỗi → nhiễu
    assert len(_run(_edge(EDGE, (0.09, 0.0), (0.09, 0.01)))) == 0


def test_steady_noisy_baseline_gives_no_line():
    assert len(_run(_edge(EDGE, (2.0, 0.5), (2.0, 0.5)))) == 0  # 25% cả nền lẫn gần đây


def test_one_point_rise_on_heavy_traffic_gives_no_line():
    assert len(_run(_edge(EDGE, (100.0, 1.0), (100.0, 2.0)))) == 0  # +1 điểm %, 400 lời gọi lỗi


def test_threshold_boundaries_are_inclusive():
    assert len(_run(_edge(EDGE, (1.0, 0.0), (1.0, 0.025)))) == 1  # đúng 5 lời gọi lỗi (0,025/s × 200s), 2,5%
    assert len(_run(_edge(EDGE, (1.0, 0.0), (1.0, 0.02)))) == 0  # 4 lời gọi lỗi
    assert len(_run(_edge(EDGE, (25.0, 0.0), (25.0, 0.5)))) == 1  # đúng +2 điểm % (0,5/25), 100 lời gọi lỗi
    assert len(_run(_edge(EDGE, (50.0, 0.0), (50.0, 0.5)))) == 0  # +1 điểm %


def test_cut_falls_back_to_caller():
    ledger = _run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"checkoutservice": SPLIT})
    (e,) = ledger.all()
    assert e.service == "cartservice" and e.ref["split_at"] == SPLIT.isoformat()


def test_callee_cut_wins_over_caller_cut():
    late = T0 + timedelta(seconds=STEP * 13)  # còn 2 mẫu "gần đây", 40s × 1 lỗi/s = 40 lời gọi
    ledger = _run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"checkoutservice": SPLIT, "cartservice": late})
    (e,) = ledger.all()
    assert e.ref["split_at"] == late.isoformat() and "(khoảng 40 lời gọi lỗi)" in e.text


def test_edge_outside_top5_is_skipped():
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"frontend": SPLIT})) == 0


def test_no_recent_requests_is_skipped():
    assert len(_run(_edge(EDGE, (2.0, 0.0), (0.0, 0.3)))) == 0  # tổng request gần đây = 0 → không chia được


def test_no_baseline_requests_is_skipped():
    assert len(_run(_edge(EDGE, (0.0, 0.0), (2.0, 1.0)))) == 0  # cạnh không có nền thì không kết luận


def test_fewer_than_two_baseline_samples_is_skipped():
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"cartservice": T0 + timedelta(seconds=STEP)})) == 0


def test_no_recent_samples_is_skipped():
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"cartservice": T0 + timedelta(minutes=30)})) == 0


def test_edge_missing_failed_or_request_series_is_skipped():
    req, fail = _edge(EDGE, (2.0, 0.0), (2.0, 1.0))
    assert len(_run([req])) == 0
    assert len(_run([fail])) == 0


def test_ratio_is_weighted_by_traffic_not_mean_of_ratios():
    # 5 mẫu 100 req/s không lỗi + 1 mẫu 1 req/s lỗi hết: trung bình tỉ lệ 16,7% nhưng theo lưu lượng chỉ 0,2%
    spike = {9: (1.0, 1.0)}
    quiet = _edge(EDGE, (100.0, 0.0), (100.0, 0.0), extra=spike)
    assert len(_run(quiet)) == 0
    # ngược lại: 1 mẫu 100 req/s lỗi 50%, 5 mẫu 1 req/s không lỗi → theo lưu lượng 47,6% (50/105)
    busy = _edge(EDGE, (1.0, 0.0), (1.0, 0.0), extra={9: (100.0, 50.0)})
    (e,) = _run(busy).all()
    assert "gần đây 47.6%" in e.text


def test_input_order_does_not_change_result():
    a = _edge("checkoutservice->cartservice", (2.0, 0.0), (2.0, 1.0))
    b = _edge("frontend->adservice", (2.0, 0.0), (2.0, 0.5))
    split = {"cartservice": SPLIT, "adservice": SPLIT}
    first = _run(a + b, split)
    second = _run(list(reversed(b + a)), split)
    assert [(e.service, e.text) for e in first.all()] == [(e.service, e.text) for e in second.all()]
    assert [e.service for e in first.all()] == ["cartservice", "adservice"]  # theo tên cạnh (checkoutservice->… < frontend->…) đã sắp xếp


# ---------------- qua collect_evidence ----------------
class _FakeDS:
    """Datasource giả tối thiểu: chỉ có edge_errors (và nguồn bắt buộc rỗng)."""

    def __init__(self, error: Exception | None = None):
        self.error = error

    def window(self) -> TimeWindow:
        return WINDOW

    def metrics(self, window, services=None):
        return []

    def logs(self, service, window, limit=200):
        return []

    def traces(self, service, window, limit=20):
        return []

    def edge_errors(self, window, services=None):
        if self.error:
            raise self.error
        return _edge(EDGE, (2.0, 0.0), (2.0, 1.0))


def _collect(ds):
    from src.agents.collect import collect_evidence
    from src.evidence.topology import ServiceGraph
    from src.models.rca import Suspect

    ledger = EvidenceLedger()
    top5 = [Suspect(service="cartservice", score=1.0, rank=1, first_anomaly_at=SPLIT)]
    return ledger, collect_evidence(ds, WINDOW, ServiceGraph(), top5, [], ledger)


def test_collect_evidence_includes_edge_errors():
    ledger, report = _collect(_FakeDS())
    assert report.counts["edge_errors"] == 1
    assert [e.ref["tool"] for e in ledger.all() if e.ref.get("tool") == "service_graph.edge_errors"] == [
        "service_graph.edge_errors"]


def test_collect_evidence_survives_edge_errors_failure():
    ledger, report = _collect(_FakeDS(error=RuntimeError("prometheus chết")))
    assert any("edge_errors" in n and "prometheus chết" in n for n in report.notes)
    assert report.counts["edge_errors"] == 0
    assert "metrics" in report.counts and "logs" in report.counts  # nguồn khác vẫn chạy
    assert any("không thấy dòng log lỗi" in e.text for e in ledger.all())


def test_baseline_needs_exactly_two_samples():
    two = T0 + timedelta(seconds=STEP * 2)  # nền: mẫu 0 và 1
    one = T0 + timedelta(seconds=STEP)  # nền: chỉ mẫu 0
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"cartservice": two})) == 1
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0)), split={"cartservice": one})) == 0


def test_failed_call_threshold_is_exact_at_five():
    cut = T0 + timedelta(seconds=STEP * 12)  # 3 mẫu gần đây, 80s từ mốc chia tới mẫu cuối
    assert len(_run(_edge(EDGE, (1.0, 0.0), (1.0, 0.0625)), split={"cartservice": cut})) == 1  # 0,0625 × 80 = 5,0
    assert len(_run(_edge(EDGE, (1.0, 0.0), (1.0, 0.062)), split={"cartservice": cut})) == 0  # 4,96


def test_peak_ignores_samples_without_requests():
    ledger = _run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0), extra={13: (0.0, 0.5)}))
    (e,) = ledger.all()
    assert "đỉnh 50.0%" in e.text  # mẫu 0 request không chia được, không thành đỉnh


def test_non_finite_input_is_skipped():
    nan = float("nan")
    assert len(_run(_edge(EDGE, (2.0, 0.0), (2.0, 1.0), extra={10: (nan, nan)}))) == 0
