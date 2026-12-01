"""eval/live/anomaly_replay.py: chạy lại AnomalyMonitor trên lịch sử Prometheus (G4-01, chọn mặc định live)."""

from __future__ import annotations

import io
import json
import urllib.parse
from datetime import UTC, datetime, timedelta

import pytest

from eval.live import anomaly_replay as ar
from src.datasources.live import GOLDEN_SIGNAL_QUERIES

T0 = datetime(2026, 11, 28, tzinfo=UTC)


def _cache(series: list[dict], *, alerts=None, created=None, restarts=None, hours: float = 3) -> dict:
    return {"start": T0.isoformat(), "end": (T0 + timedelta(hours=hours)).isoformat(), "nodes": ["k3s-docker"],
            "series": series, "alerts": alerts or [], "pod_created": created or [], "restarts": restarts or []}


def _flat(service: str, signal: str, value: float, hours: float = 3, spikes: dict[float, float] | None = None) -> dict:
    """Chuỗi 15 s; `spikes` = {phút bắt đầu: giá trị} kéo dài 3 phút."""
    vals = []
    for i in range(int(hours * 3600 / 15)):
        t = T0 + timedelta(seconds=15 * i)
        v = value + (0.001 if i % 2 else 0.0)
        for m, sv in (spikes or {}).items():
            if timedelta(minutes=m) <= t - T0 < timedelta(minutes=m + 3):
                v = sv
        vals.append([t.timestamp(), v])
    return {"service": service, "signal": signal, "values": vals}


CFG = {"z_threshold": 4.0, "consecutive": 2, "rel_floor": 0.0}


def test_golden_queries_match_live():
    assert ar.GOLDEN_SIGNAL_QUERIES == GOLDEN_SIGNAL_QUERIES


def test_poisson_ci95():
    lo, hi = ar.poisson_ci95(0)
    assert lo == 0 and hi == pytest.approx(3.689, abs=1e-3)
    lo, hi = ar.poisson_ci95(4)
    assert lo == pytest.approx(1.090, abs=1e-3) and hi == pytest.approx(10.242, abs=1e-3)


def test_merge_and_inside():
    a = T0
    m = ar.merge([(a, a + timedelta(minutes=5)), (a + timedelta(minutes=3), a + timedelta(minutes=8)),
                  (a + timedelta(minutes=20), a + timedelta(minutes=21))])
    assert m == [(a, a + timedelta(minutes=8)), (a + timedelta(minutes=20), a + timedelta(minutes=21))]
    assert ar.inside(a + timedelta(minutes=7), m)
    assert not ar.inside(a + timedelta(minutes=8), m)
    assert not ar.inside(a - timedelta(minutes=1), m)


@pytest.mark.parametrize(("labels", "want"), [
    ({"service": "cartservice"}, "cartservice"),
    ({"service": "kps-kubelet", "pod": "cartservice-7d4b9c8f6d-abcde"}, "cartservice"),
    ({"pod": "redis-cart-0"}, "redis-cart"),
    ({"deployment": "frontend"}, "frontend"),
    ({}, None),
])
def test_service_of(labels, want):
    assert ar.service_of(labels) == want


def test_load_chaos_formats(tmp_path):
    ev = tmp_path / "events.jsonl"
    run = {"id": "ch_1", "scenario": "pod-kill", "target": "cartservice", "fault_type": "pod_failure",
           "started_at": "2026-11-28T01:00:00Z", "expires_at": "2026-11-28T01:10:00Z"}
    ev.write_text("\n".join(json.dumps(x) for x in [
        {"event": "baseline"}, {"event": "injected", "case": "c1", "chaos": run}]), encoding="utf-8")
    labels = tmp_path / "labels.jsonl"
    labels.write_text(json.dumps(run) + "\n" + json.dumps({**run, "id": "ch_2", "started_at": "2026-11-28T02:00:00Z",
                                                           "expires_at": None}) + "\n", encoding="utf-8")
    out = ar.load_chaos([ev, labels])
    assert [c["id"] for c in out] == ["ch_1", "ch_2"]  # ch_1 khử trùng
    assert out[1]["end"] - out[1]["start"] == ar.CHAOS_TTL


def test_alert_intervals_split_on_gap():
    ts = [(T0 + timedelta(seconds=30 * i)).timestamp() for i in (0, 1, 2, 10, 11)]
    iv = ar.alert_intervals(_cache([], alerts=[{"labels": {"alertname": "ServiceErrorRateHigh",
                                                           "service": "cartservice"}, "ts": ts}]))
    assert len(iv) == 2 and iv[0]["service"] == "cartservice"
    assert iv[0]["end"] == T0 + timedelta(seconds=90)


def test_replay_fires_once_and_resolves():
    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5}),
                    _flat("frontend", "request_rate", 10.0)])
    run = ar.replay(cache, CFG)
    assert [(t["service"], t["signal"]) for t in run["triggers"]] == [("cartservice", "errors")]
    at = ar._ts(run["triggers"][0]["at"])
    assert timedelta(minutes=90) < at - T0 <= timedelta(minutes=92)
    assert run["triggers"][0]["end_reason"] == "auto"
    assert len(run["cycles"]) > 200


def test_evaluate_quiet_hours_exclusions_and_rules():
    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5, 150: 0.5})],
                   created=[{"pod": "cartservice-7d4b9c8f6d-abcde", "uid": "u1",
                             "ts": (T0 + timedelta(minutes=149)).timestamp()}])
    run = ar.replay(cache, CFG)
    assert len(run["triggers"]) == 2
    excl = ar.exclusions(cache, [], timedelta(minutes=15))
    # rule firing quanh spike đầu → FP đó "trùng rule"; spike thứ hai nằm trong khoảng tạo pod → không phải FP
    alerts = [{"alertname": "ServiceErrorRateHigh", "service": "cartservice", "severity": "critical",
               "start": T0 + timedelta(minutes=91), "end": T0 + timedelta(minutes=95)}]
    row = ar.evaluate(run, excl, alerts, [])
    assert row["fp"] == 1 and row["fp_with_rule"] == 1 and row["fp_no_rule_per_hour"] == 0
    assert row["by_signal"]["errors"] == 1
    assert [u["excluded"] for u in row["unmatched"]] == [["pod_created"]]
    total_h = len(run["cycles"]) * ar.INTERVAL_S / 3600
    assert row["quiet_hours"] == pytest.approx(total_h - 16 / 60, abs=0.02)
    assert row["fp_per_hour_ci95"][0] > 0


def test_evaluate_chaos_detection():
    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5})])
    run = ar.replay(cache, CFG)
    chaos = [{"id": "ch_1", "start": T0 + timedelta(minutes=89), "end": T0 + timedelta(minutes=99),
              "target": "cartservice", "scenario": "x", "fault_type": "y"}]
    excl = ar.exclusions(cache, chaos, timedelta(minutes=15))
    row = ar.evaluate(run, excl, [], chaos)
    assert row["fp"] == 0 and row["chaos_detection"] == 1.0
    assert 60 <= row["chaos"][0]["anomaly_target_s"] <= 210
    assert row["chaos"][0]["rule_target_s"] is None


def test_fast_mean_same_result_and_restored():
    from src.evidence import anomaly

    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5}),
                    _flat("frontend", "latency_p99_seconds", 0.3, spikes={60: 0.9})])
    fast, exact = ar.replay(cache, CFG), ar.replay(cache, CFG, fast=False)
    assert fast["triggers"] == exact["triggers"]
    assert anomaly.mean is __import__("statistics").mean


def test_rel_floor_suppresses_small_latency_bump():
    s = _flat("frontend", "latency_p99_seconds", 0.3, spikes={90: 0.5})
    assert len(ar.replay(_cache([s]), CFG)["triggers"]) == 1
    assert ar.replay(_cache([s]), {**CFG, "rel_floor": 1.0})["triggers"] == []


def _fake_prom(responses: dict[str, list[dict]], calls: list[dict]):
    def opener(url, timeout):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        calls.append(q)
        path = urllib.parse.urlsplit(url).path
        if path.endswith("/flags"):
            data = {"storage.tsdb.retention.time": "3d"}
        elif path.endswith("/query"):
            data = {"result": responses.get(q["query"], [])}
        else:
            start, end, step = float(q["start"]), float(q["end"]), int(q["step"])
            res = []
            for r in responses.get(q["query"], []):
                vals = [[t, v] for t, v in r["values"] if start <= t <= end]
                if vals:
                    res.append({"metric": r["metric"], "values": vals})
            del step
            data = {"result": res}
        return io.BytesIO(json.dumps({"status": "success", "data": data}).encode())
    return opener


def test_fetch_chunks_and_dedupes(tmp_path):
    start, end = T0, T0 + timedelta(hours=30)
    pts = [[(start + timedelta(minutes=m)).timestamp(), "1.5"] for m in range(0, 30 * 60 + 1, 60)]
    responses = {"kube_node_info": [{"metric": {"node": "k3s-docker"}, "value": [0, "1"]}],
                 "aiops:service_request_rate:1m": [{"metric": {"service": "frontend"}, "values": pts}],
                 ar.ALERTS_QUERY: [{"metric": {"alertname": "X", "service": "frontend"}, "values": pts[:3]}]}
    calls: list[dict] = []
    out = tmp_path / "c.json.gz"
    cache = ar.fetch("http://p", start, end, out, opener=_fake_prom(responses, calls))
    assert sum(1 for c in calls if c.get("query") == "aiops:service_request_rate:1m") == 3  # 30 h / 12 h
    rr = [s for s in cache["series"] if s["signal"] == "request_rate"]
    assert len(rr) == 1 and len(rr[0]["values"]) == len(pts)  # mép khúc không bị đếm hai lần
    assert ar.load_cache(out)["nodes"] == ["k3s-docker"]


def test_fetch_refuses_prod(tmp_path):
    responses = {"kube_node_info": [{"metric": {"node": "doan-prod"}, "value": [0, "1"]}]}
    with pytest.raises(SystemExit):
        ar.fetch("http://p", T0, T0 + timedelta(hours=1), tmp_path / "c.json.gz", opener=_fake_prom(responses, []))


# ---------------------------------------------------------------- sau review (I1–I4, M4, M6)

def _shift(service: str, signal: str, at_min: float, hours: float, low=0.0, high=0.5) -> dict:
    """Chuỗi 15 s đổi mức hẳn từ phút `at_min` (vd sau rollout): cặp bật rồi kẹt firing."""
    s = _flat(service, signal, low, hours=hours)
    for p in s["values"]:
        if p[0] >= (T0 + timedelta(minutes=at_min)).timestamp():
            p[1] = high
    return s


def test_stuck_pair_resolved_by_hand_and_not_quiet():
    cache = _cache([_shift("cartservice", "error_ratio", 60, 4.5)], hours=4.5)
    run = ar.replay(cache, CFG)
    assert [t["end_reason"] for t in run["triggers"]] == ["truncated"]  # mức mới thành baseline: không bật lại
    tr = run["triggers"][0]
    held = ar._ts(tr["end"]) - ar._ts(tr["at"])
    assert timedelta(hours=2, minutes=14) <= held <= timedelta(hours=2, minutes=17)
    row = ar.evaluate(run, {"chaos": []}, [], [])
    assert row["stuck_pairs"] == 1 and row["stuck_pair_hours"] == pytest.approx(held.total_seconds() / 3600, abs=1e-3)
    total_h = len(run["cycles"]) * ar.INTERVAL_S / 3600
    assert row["quiet_hours"] == pytest.approx(total_h - held.total_seconds() / 3600, abs=0.02)
    assert row["fp"] == 1 and row["end_reasons"]["truncated"] == 1


def test_pair_fired_in_exclusion_released_only_when_normal_again():
    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5}, hours=3)])
    for p in cache["series"][0]["values"]:  # lỗi kéo dài 40 phút, quá khoảng loại trừ [89, 100)
        if timedelta(minutes=90) <= ar._ts(p[0]) - T0 < timedelta(minutes=130):
            p[1] = 0.5
    excl = [(T0 + timedelta(minutes=89), T0 + timedelta(minutes=100))]
    run = ar.replay(cache, CFG, excluded=excl)
    # không resolve ngay lúc 100 phút (sẽ bật lại thành FP giả), chờ tới khi baseline mới coi mức đó là bình thường
    assert [t["end_reason"] for t in run["triggers"]] == ["exclusion_end"]
    assert ar._ts(run["triggers"][0]["end"]) - T0 > timedelta(minutes=100)
    assert ar.evaluate(run, {"chaos": excl}, [], [])["fp"] == 0


def test_pair_in_exclusion_kept_firing_while_data_missing():
    s = _flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5}, hours=3)
    # lỗi 90–93, chuỗi mất từ phút 94 tới 140: lúc khoảng loại trừ [89, 100) hết, mẫu cuối (93:45) bình thường nhưng
    # đã cũ → không đủ căn cứ, giữ firing (trước đây resolve tay lúc 100 phút)
    s["values"] = [p for p in s["values"] if not timedelta(minutes=94) <= ar._ts(p[0]) - T0 < timedelta(minutes=140)]
    other = _flat("frontend", "request_rate", 10.0, hours=3)  # giữ cluster "có dữ liệu"
    excl = [(T0 + timedelta(minutes=89), T0 + timedelta(minutes=100))]
    run = ar.replay(_cache([s, other]), CFG, excluded=excl)
    first = run["triggers"][0]
    assert first["service"] == "cartservice" and first["end_reason"] == "auto"
    assert ar._ts(first["end"]) - T0 >= timedelta(minutes=140)


def test_fp_of_other_pair_inside_stuck_window_not_counted():
    stuck = _shift("cartservice", "error_ratio", 60, 4.5)
    other = _flat("frontend", "error_ratio", 0.0, spikes={120: 0.5}, hours=4.5)
    run = ar.replay(_cache([stuck, other], hours=4.5), CFG)
    assert sorted(t["end_reason"] for t in run["triggers"]) == ["auto", "truncated"]
    row = ar.evaluate(run, {"chaos": []}, [], [])
    assert row["fp"] == 1 and row["fp_in_stuck_window"] == 1


def test_warmup_after_data_gap_not_quiet():
    s = _flat("frontend", "request_rate", 10.0, hours=4)
    s["values"] = [p for p in s["values"]
                   if not timedelta(minutes=100) <= ar._ts(p[0]) - T0 < timedelta(minutes=110)]
    run = ar.replay(_cache([s], hours=4), CFG)
    mins = [(ar._ts(c) - T0).total_seconds() / 60 for c in run["cycles"]]
    assert not [m for m in mins if 101 <= m < 154.5]  # mẫu cuối 99:45 còn tươi tới 100:30; chu kỳ hỏng cuối 109:30
    assert run["warmup_hours"] == pytest.approx(0.75, abs=0.02)


def test_poisson_ci95_large_k():
    lo, hi = ar.poisson_ci95(800)
    assert lo == pytest.approx(745.6, abs=1.5) and hi == pytest.approx(857.7, abs=1.5)
    lo, hi = ar.poisson_ci95(2000)
    assert 1910 < lo < 1920 and 2085 < hi < 2095


def test_alert_without_service_or_other_service_does_not_match():
    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5})])
    run = ar.replay(cache, CFG)
    around = {"start": T0 + timedelta(minutes=85), "end": T0 + timedelta(minutes=100), "severity": "warning"}
    alerts = [{**around, "alertname": "KubeCPUOvercommit", "service": None},
              {**around, "alertname": "ServiceErrorRateHigh", "service": "frontend"}]
    row = ar.evaluate(run, {"chaos": []}, alerts, [])
    assert row["fp"] == 1 and row["fp_with_rule"] == 0 and len(row["unmatched"]) == 1


def test_restart_excluded():
    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={150: 0.5})],
                   restarts=[{"pod": "cartservice-7d4b9c8f6d-abcde", "ts": [(T0 + timedelta(minutes=149)).timestamp()]}])
    run = ar.replay(cache, CFG)
    row = ar.evaluate(run, ar.exclusions(cache, [], timedelta(minutes=15)), [], [])
    assert len(run["triggers"]) == 1 and row["fp"] == 0
    assert row["unmatched"][0]["excluded"] == ["restart"]


def test_load_chaos_json_list(tmp_path):
    f = tmp_path / "chaos.json"
    f.write_text(json.dumps([{"id": "a", "target": "frontend", "started_at": "2026-11-28T01:00:00+00:00"},
                             {"note": "không có started_at"}]), encoding="utf-8")
    out = ar.load_chaos([f])
    assert [c["id"] for c in out] == ["a"] and out[0]["end"] - out[0]["start"] == ar.CHAOS_TTL


@pytest.mark.parametrize(("value", "hours"), [("3d", 72), ("2d12h", 60), ("1w", 168), ("90m", 1.5)])
def test_parse_retention(value, hours):
    assert ar.parse_retention(value) == timedelta(hours=hours)


@pytest.mark.parametrize("value", ["", "0s", "3 days", "abc"])
def test_parse_retention_rejects(value):
    with pytest.raises(SystemExit):
        ar.parse_retention(value)


def test_fetch_keeps_every_pod_creation(tmp_path):
    c1, c2 = (T0 + timedelta(minutes=10)).timestamp(), (T0 + timedelta(minutes=50)).timestamp()
    grid = [[(T0 + timedelta(minutes=m)).timestamp(), None] for m in range(0, 61)]
    responses = {
        "kube_node_info": [{"metric": {"node": "k3s-docker"}, "value": [0, "1"]}],
        ar.POD_CREATED_QUERY: [
            {"metric": {"pod": "redis-cart-0", "uid": "u1"}, "values": [[t, str(c1)] for t, _ in grid if t <= c2]},
            {"metric": {"pod": "redis-cart-0", "uid": "u2"}, "values": [[t, str(c2)] for t, _ in grid if t >= c2]},
        ],
    }
    calls: list[dict] = []
    cache = ar.fetch("http://p", T0, T0 + timedelta(hours=1), tmp_path / "c.json.gz",
                     opener=_fake_prom(responses, calls))
    assert [(c["uid"], c["ts"]) for c in cache["pod_created"]] == [("u1", c1), ("u2", c2)]
    assert {c["step"] for c in calls if c.get("query") == ar.POD_CREATED_QUERY} == {"60"}


def test_run_grid_process_pool(tmp_path):
    import gzip

    from src.evidence import anomaly

    cache = _cache([_flat("cartservice", "error_ratio", 0.0, spikes={90: 0.5}, hours=2)], hours=2)
    path = tmp_path / "c.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(cache, f)
    chaos = tmp_path / "chaos.json"
    chaos.write_text(json.dumps([{"id": "a", "target": "cartservice", "started_at": (T0 + timedelta(minutes=89)).isoformat(),
                                  "expires_at": (T0 + timedelta(minutes=95)).isoformat()}]), encoding="utf-8")
    cfgs = [CFG, {**CFG, "z_threshold": 6.0}]
    out, result = ar.run_grid(path, [chaos], 15, 2, tmp_path, cfgs=cfgs)
    assert all(r["fp"] == 0 and r["triggers"] == 1 for r in result["configs"])  # khoảng loại trừ tới được worker
    assert all(r["chaos_detection"] == 1.0 for r in result["configs"])
    assert out.exists() and out.with_suffix(".md").exists()
    assert anomaly.mean is __import__("statistics").mean


def _err_blips(hours: float = 3) -> list[dict]:
    """paymentservice: 12 req/phút; 1 request lỗi (error_ratio 1/12) ở phút 90–93 và 30 lỗi/phút ở phút 150–153."""
    er = _flat("paymentservice", "error_ratio", 0.0, spikes={90: 1 / 12, 150: 0.5}, hours=hours)
    for p in er["values"]:
        p[1] = round(p[1], 6) if p[1] >= 0.05 else 0.0
    rr = _flat("paymentservice", "request_rate", 0.2, spikes={150: 1.0}, hours=hours)
    return [er, rr]


def test_failed_floor_in_replay_drops_single_request_blip():
    cache = _cache(_err_blips())
    base = ar.replay(cache, CFG)
    floor = ar.replay(cache, {**CFG, "min_failed_per_min": 2.0})
    errs = lambda run: [round((ar._ts(t["at"]) - T0).total_seconds() / 60) for t in run["triggers"]  # noqa: E731
                        if t["signal"] == "errors"]
    assert len(errs(base)) == 2 and len(errs(floor)) == 1 and errs(floor)[0] >= 150


def test_grid_and_cli_parsing():
    g = ar.grid((4.0, 6.0), (2,), (0.0,), (0.0, 2.0))
    assert len(g) == 4 and g[1] == {"z_threshold": 4.0, "consecutive": 2, "rel_floor": 0.0, "min_failed_per_min": 2.0}
    assert ar._floats("4, 6,8") == (4.0, 6.0, 8.0)


def test_by_signal_rate_with_ci():
    run = ar.replay(_cache(_err_blips()), CFG)
    row = ar.evaluate(run, {"chaos": []}, [], [])
    e = row["by_signal_fp_per_hour"]["errors"]
    assert e["n"] == 2 and e["ci95"][0] < e["per_hour"] < e["ci95"][1]
    assert row["by_signal_fp_per_hour"]["latency"]["n"] == 0


def test_failed_floor_in_replay_with_error_series_starting_late():
    """Như live: error_ratio = NaN khi request_rate = 0 nên mẫu đầu bị bỏ, chuỗi bắt đầu muộn 15 s."""
    er, rr = _err_blips()
    er["values"] = er["values"][1:]
    run = ar.replay(_cache([er, rr]), {**CFG, "min_failed_per_min": 2.0})
    assert len([t for t in run["triggers"] if t["signal"] == "errors"]) == 1
    assert run["floor_stats"].get("failed_floor_dropped", 0) >= 1 and "failed_floor_no_rate" not in run["floor_stats"]
