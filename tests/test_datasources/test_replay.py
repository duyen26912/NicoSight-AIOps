"""G3-15: ReplayDataSource đọc đề mù RCAEval (case tổng hợp, không dùng case thật)."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta

import pytest

from src.datasources.base import DataSource, EdgeSample
from src.datasources.replay import (
    REPLAY_AFTER,
    REPLAY_BEFORE,
    ReplayDataSource,
    _is_error,
    _service_of,
    _to_datetime,
)
from tests.fixtures.rcaeval_case import ALERT, CASE_ID, ROOT, SERVICES, T0, make_case

ALERT_DT = datetime.fromtimestamp(ALERT, UTC)


@pytest.fixture
def ds(tmp_path) -> ReplayDataSource:
    return ReplayDataSource.load(make_case(tmp_path))


def test_is_datasource_with_alert_time(ds):
    assert isinstance(ds, DataSource)
    assert ds.name == "replay" and ds.case_id == CASE_ID and ds.dataset == "re2-ob"
    assert ds.alert_time == ALERT_DT


def test_window_is_live_sized_around_alert(ds):
    w = ds.window()
    assert (w.start, w.end) == (ALERT_DT - REPLAY_BEFORE, ALERT_DT + REPLAY_AFTER)
    assert w.duration == timedelta(minutes=15)


def test_window_clipped_to_data_range(tmp_path):
    w = ReplayDataSource.load(make_case(tmp_path, n=50)).window()  # dữ liệu tới phút 12:15
    assert w.start == ALERT_DT - REPLAY_BEFORE
    assert w.end == datetime.fromtimestamp(T0 + 49 * 15, UTC) and w.end > w.start


def test_metrics_latency_and_trace_signals(ds):
    series = ds.metrics(ds.window())
    keys = {(m.service, m.signal) for m in series}
    for s in SERVICES:
        assert (s, "latency_p99_seconds") in keys
        assert (s, "error_ratio") in keys and (s, "request_rate") in keys
    assert not any(m.signal.endswith(("cpu", "cpu_cores")) for m in series)  # tài nguyên ở resources()


def test_metrics_skip_blank_and_nan(ds):
    vals = [s.value for m in ds.metrics(ds.window()) + ds.resources(ds.window()) for s in m.samples]
    assert vals and all(math.isfinite(v) for v in vals)


def test_metrics_respect_window_and_service_filter(ds):
    w = ds.window()
    series = ds.metrics(w, services=[ROOT])
    assert {m.service for m in series} == {ROOT}
    assert all(w.start <= s.ts <= w.end for m in series for s in m.samples)


def test_error_ratio_rises_after_alert(ds):
    err = next(m for m in ds.metrics(ds.window(), [ROOT]) if m.signal == "error_ratio")
    before = [s.value for s in err.samples if s.ts < ALERT_DT]
    after = [s.value for s in err.samples if s.ts >= ALERT_DT]
    assert max(before) == 0.0 and min(after) == 1.0


def test_request_rate_has_only_full_buckets(ds):
    w = ds.window()  # 15 phút = 60 bucket 15 s; span đúng mốc w.end không tạo bucket cụt
    rate = next(m for m in ds.metrics(w, [ROOT]) if m.signal == "request_rate")
    assert len(rate.samples) == 60 and {s.value for s in rate.samples} == {1 / 15}
    assert rate.samples[-1].ts < w.end


def test_request_rate_drops_to_zero_when_service_dies(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path, root_dies=True))
    w = ds.window()
    series = {m.signal: m for m in ds.metrics(w, [ROOT])}
    after = [s.value for s in series["request_rate"].samples if s.ts >= ALERT_DT]
    assert after and set(after) == {0.0}
    assert all(s.ts < ALERT_DT for s in series["error_ratio"].samples)  # không có span thì không có tỉ lệ lỗi


def test_resources_names(ds):
    keys = {(m.service, m.signal) for m in ds.resources(ds.window())}
    # mem đã xác nhận là byte trên dữ liệu thật → memory_bytes; cpu chưa rõ đơn vị → giữ tên gốc
    assert {(ROOT, "cpu"), (ROOT, "memory_bytes"), (ROOT, "diskio")} <= keys
    assert not any("latency" in sig for _, sig in keys)


def test_real_latency_columns_use_p90_and_drop_p50(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path, real_latency_cols=True))
    w = ds.window()
    lat = next(m for m in ds.metrics(w, [ROOT]) if m.signal == "latency_p99_seconds")
    assert max(s.value for s in lat.samples) == pytest.approx(0.4001)  # cột latency-90, không phải latency-50
    assert not any("latency" in m.signal for m in ds.resources(w))


def test_one_second_metrics_still_bucket_traces_at_15s(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path, step=1, n=1200, blank_cells=False))
    w = ds.window()
    rate = next(m for m in ds.metrics(w, [ROOT]) if m.signal == "request_rate")
    gaps = {(b.ts - a.ts).total_seconds() for a, b in zip(rate.samples, rate.samples[1:])}
    assert gaps == {15.0} and len(rate.samples) == 60


@pytest.mark.parametrize(("code", "error"), [("0", False), ("1", False), ("", False), ("200", False),
                                             ("2", True), ("14", True), ("500", True), ("STATUS_CODE_ERROR", True)])
def test_status_code_mapping(code, error):
    assert _is_error(code) is error


def test_topology_from_parent_spans(ds):
    edges = {(e.client, e.server): e for e in ds.topology(ds.window())}
    assert set(edges) == {("frontend", "checkoutservice"), ("checkoutservice", "cartservice")}
    cart = edges[("checkoutservice", "cartservice")]
    assert isinstance(cart, EdgeSample) and cart.requests == 61 and cart.failed == 21  # cửa sổ 10′ + 5′, 21 sau lỗi


def test_traces_most_recent_first_and_limited(ds):
    w = ds.window()
    tr = ds.traces(ROOT, w, limit=5)
    assert len(tr) == 5 and all(t.service == ROOT for t in tr)
    assert [t.start for t in tr] == sorted((t.start for t in tr), reverse=True) and tr[0].start == w.end
    assert tr[0].error and tr[0].duration_ms == pytest.approx(400.0)  # duration µs → ms
    all_tr = ds.traces(ROOT, w, limit=100)
    assert sum(t.error for t in all_tr) == 21 and len(all_tr) == 61  # không lọc thiên về trace lỗi


def test_logs_filtered_by_service_and_limited(ds):
    logs = ds.logs(ROOT, ds.window(), limit=3)
    assert len(logs) == 3 and all(entry.service == ROOT for entry in logs)
    assert logs[-1].line.startswith("redis timeout") and logs[-1].pod == "cartservice-7d9f8c6b5-abcde"


def test_case_without_traces(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path, traces=False))
    w = ds.window()
    assert {m.signal for m in ds.metrics(w)} == {"latency_p99_seconds"}
    assert ds.topology(w) == [] and ds.traces(ROOT, w) == []


def test_millisecond_time_column(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path, time_scale=1000))
    first = min(s.ts for m in ds.metrics(ds.window()) for s in m.samples)
    assert first == ALERT_DT - REPLAY_BEFORE


def test_repeated_time_header_reads_first_column(tmp_path):
    """Một số case RE1-OB lặp tiêu đề `time`, cột hai lệch cả ngày: đọc cột đầu như pandas (cột hai là `time.1`)."""
    normal = ReplayDataSource.load(make_case(tmp_path / "a"))
    dup = ReplayDataSource.load(make_case(tmp_path / "b", dup_time_offset=86_400))
    w = normal.window()
    assert dup.window() == w
    assert dup.metrics(w) == normal.metrics(w) and dup.resources(w) == normal.resources(w)


def test_to_datetime_guesses_unit():
    expect = datetime.fromtimestamp(T0, UTC)
    assert _to_datetime(T0) == _to_datetime(T0 * 1000) == _to_datetime(T0 * 1_000_000) == expect
    assert _to_datetime(T0 * 1_000_000_000) == expect


def test_service_name_normalised():
    known = {"cartservice", "catalogue"}
    assert _service_of("cartservice-7d9f8c6b5-abcde", known) == "cartservice"
    assert _service_of("catalogue-db", known) == "catalogue"
    assert _service_of("redis", known) == "redis"  # không có trong ứng viên: giữ nguyên


def test_refuses_task_with_inject_time(tmp_path):
    case = make_case(tmp_path, task_extra={"inject_time": ALERT})
    with pytest.raises(ValueError, match="đề mù"):
        ReplayDataSource.load(case)


def test_refuses_dir_outside_blind(tmp_path):
    case = make_case(tmp_path)
    other = tmp_path / "_staging" / "re2-ob" / "cases"
    other.mkdir(parents=True)
    moved = case.rename(other / CASE_ID)
    with pytest.raises(ValueError, match="blind"):
        ReplayDataSource.load(moved)


def test_refuses_unknown_task_key(tmp_path):
    with pytest.raises(ValueError, match="khóa ngoài"):
        ReplayDataSource.load(make_case(tmp_path, task_extra={"ground_truth": "cartservice_cpu"}))


def test_refuses_staging_even_under_blind(tmp_path):
    case = make_case(tmp_path / "_staging")
    with pytest.raises(ValueError, match="blind"):
        ReplayDataSource.load(case)


def test_refuses_non_numeric_alert_time(tmp_path):
    with pytest.raises(ValueError, match="alert_time"):
        ReplayDataSource.load(make_case(tmp_path, task_extra={"alert_time": "2024-01-15T10:00:00Z"}))


def test_missing_metrics_is_an_error(tmp_path):
    case = make_case(tmp_path)
    (case / "metrics.csv").unlink()
    with pytest.raises(ValueError, match="metrics.csv"):
        ReplayDataSource.load(case).window()


def test_requires_alert_time(tmp_path):
    case = make_case(tmp_path)
    task = json.loads((case / "task.json").read_text(encoding="utf-8"))
    del task["alert_time"]
    (case / "task.json").write_text(json.dumps(task), encoding="utf-8")
    with pytest.raises(ValueError, match="alert_time"):
        ReplayDataSource.load(case)


def test_never_exposes_answer_fields(ds):
    assert not hasattr(ds, "inject_time")
    assert not any("inject" in k or "root_cause" in k or "fault" in k for k in vars(ds))
