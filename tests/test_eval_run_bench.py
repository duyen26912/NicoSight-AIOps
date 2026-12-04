"""MVP-20: sinh kế hoạch tiêm (nhãn) đúng và không ghi đè nhãn đã chốt."""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from src.models.chaos import CHAOS_SCENARIOS, ORIGINAL_SCENARIOS

ROOT = Path(__file__).resolve().parents[1]


def _mod(tmp_path):
    spec = importlib.util.spec_from_file_location("run_bench", ROOT / "eval/live/run_bench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.RUNS = tmp_path
    return mod


def test_plan_covers_every_scenario_with_labels_and_no_back_to_back(tmp_path):
    mod = _mod(tmp_path)
    assert mod.main(["plan", "--batch", "t", "--reps", "2", "--seed", "3"]) == 0
    plan = yaml.safe_load((tmp_path / "t" / "plan.yaml").read_text(encoding="utf-8"))
    cases = plan["cases"]
    assert len(cases) == 2 * len(ORIGINAL_SCENARIOS) and plan["kind"] == "chaos_mesh"  # không lẫn deploy lỗi
    by_id = {s.id: s for s in CHAOS_SCENARIOS}
    for c in cases:
        assert c["service"] == by_id[c["scenario"]].target and c["fault_type"] == by_id[c["scenario"]].fault_type
    assert all(a["scenario"] != b["scenario"] for a, b in zip(cases, cases[1:]))


def test_plan_never_overwrites(tmp_path):
    mod = _mod(tmp_path)
    assert mod.main(["plan", "--batch", "t"]) == 0
    assert mod.main(["plan", "--batch", "t", "--seed", "9"]) == 2


# ---------------- G3-04: chờ về nền ----------------
BASE = {"request_rate": {"frontend": 5.0, "paymentservice": 0.02}, "error_ratio": {"frontend": 0.0},
        "latency_p99_s": {"frontend": 0.075}, "cpu_cores": {"paymentservice": 0.01},
        "memory_bytes": {"paymentservice": 80 * 2**20}}


def _cur(**kw):
    return {k: dict(v) for k, v in BASE.items()} | kw


@pytest.mark.parametrize("change, bad", [
    ({}, False),
    ({"error_ratio": {"frontend": 0.009}}, False),
    ({"error_ratio": {"frontend": 0.02}}, True),
    ({"error_ratio": {"frontend": 0.0, "adservice": 0.5}}, True),  # không có nền vẫn không được lỗi
    ({"error_ratio": {}}, False),  # không có request
    ({"latency_p99_s": {"frontend": 0.17}}, False),
    ({"latency_p99_s": {"frontend": 0.5}}, True),
    ({"request_rate": {"frontend": 2.0, "paymentservice": 0.02}}, True),
    ({"request_rate": {"frontend": 5.0}}, False),  # payment quá ít traffic để xét
    ({"request_rate": {"paymentservice": 0.02}}, True),
    ({"cpu_cores": {"paymentservice": 0.05}}, False),
    ({"cpu_cores": {"paymentservice": 0.5}}, True),
    ({"memory_bytes": {"paymentservice": 20 * 2**20}}, False),  # thấp hơn nền (mới restart) không phải vấn đề
    ({"memory_bytes": {"paymentservice": 150 * 2**20}}, True),
    ({"memory_bytes": {}}, True),
])
def test_deviations(tmp_path, change, bad):
    assert bool(_mod(tmp_path).deviations(BASE, _cur(**change))) is bad


class _Env:
    """Đồng hồ giả + API giả. `signals` là hàm (số giây đã trôi) → tín hiệu."""

    def __init__(self, mod, monkeypatch, tmp_path, *, injected=None, signals=lambda s: _cur(), incidents=lambda s: []):
        self.t0 = self.t = datetime(2026, 11, 25, tzinfo=UTC)
        self.incidents, self.active, self.external = incidents, None, []
        (tmp_path / "t").mkdir()
        (tmp_path / "t" / "plan.yaml").write_text(yaml.safe_dump({"cases": [
            {"id": "c01", "scenario": "payment-memory-leak", "service": "paymentservice", "fault_type": "mem"},
            {"id": "c02", "scenario": "cart-pod-kill", "service": "cartservice", "fault_type": "pod_failure"}]}),
            encoding="utf-8")
        monkeypatch.setattr(mod, "now", lambda: self.t)
        monkeypatch.setattr(mod.time, "sleep", self._sleep)
        monkeypatch.setattr(mod, "read_signals", lambda median_min=None: signals((self.t - self.t0).total_seconds()))
        self.batch = mod.Batch("t")
        if injected:
            self.batch.event("injected", case=injected)

    def _sleep(self, s):
        self.t += timedelta(seconds=s)

    def get(self, path):
        if path == "/chaos":
            return {"active": self.active, "cooldown_until": None, "external": self.external}
        return self.incidents((self.t - self.t0).total_seconds())

    def kinds(self):
        return [json.loads(x)["event"] for x in self.batch.events.read_text(encoding="utf-8").splitlines()]


CPU_HIGH = {"paymentservice": 1.0}
OPEN = [{"id": "i", "status": "new"}]


@pytest.mark.parametrize("injected, minimum", [(None, 300), ("c02", 300), ("c01", 600)])
def test_settle_is_longer_after_mem_or_cpu(tmp_path, monkeypatch, injected, minimum):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, injected=injected)
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] and r["baseline"] == "ok" and r["min_settle_s"] == minimum
    assert r["settle_s"] == minimum + 30  # cần 2 lần đo liên tiếp


def test_waits_until_signals_return_to_baseline(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(
        memory_bytes={"paymentservice": (200 if s < 600 else 80) * 2**20}))
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["baseline"] == "ok" and r["settle_s"] == 630 and r["deviations"] == []


def test_baseline_timeout_is_recorded_but_not_dirty(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(cpu_cores=CPU_HIGH))
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] is True and r["baseline"] == "timeout" and "paymentservice.cpu_cores" in r["deviations"][0]
    assert r["settle_s"] == 300 + 900 and env.kinds() == ["baseline_timeout"]


def test_open_incident_still_dirty(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, incidents=lambda s: OPEN)
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] is False and r["baseline"] == "not_checked" and "dirty" in env.kinds()
    assert r["settle_s"] == 1800


def test_incident_opening_while_waiting_for_baseline_restarts_the_quiet_period(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(cpu_cores=CPU_HIGH if s < 700 else {"paymentservice": 0.01}),
               incidents=lambda s: OPEN if 400 <= s < 600 else [])
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] and r["baseline"] == "ok" and r["settle_s"] == 600 + 300 + 30


def test_incident_stuck_open_while_waiting_for_baseline_is_dirty(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(cpu_cores=CPU_HIGH),
               incidents=lambda s: OPEN if s >= 400 else [])
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] is False and r["settle_s"] == 1800


def test_incident_late_in_baseline_wait_does_not_exclude_the_case(tmp_path, monkeypatch):
    """Sẵn sàng muộn (t = 1700 s) rồi incident mở lúc đang chờ nền: phải được yên lại, không thành dirty."""
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(cpu_cores=CPU_HIGH),
               incidents=lambda s: OPEN if s < 1400 or 2400 <= s < 2700 else [])
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] is True and r["baseline"] == "timeout"
    assert r["settle_s"] == 2700 + 300 + 900


def test_flapping_incidents_still_end(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(cpu_cores=CPU_HIGH),
               incidents=lambda s: OPEN if s % 600 >= 400 else [])
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["settle_s"] <= 2 * 3600


def test_fractional_clock(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: _cur(cpu_cores=CPU_HIGH))
    monkeypatch.setattr(mod.time, "sleep", lambda s: env._sleep(s + 1.37))
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] and r["baseline"] == "timeout" and 1200 <= r["settle_s"] <= 1270


def test_signal_queries_map_pods_to_services(tmp_path):
    mod = _mod(tmp_path)
    for name in ("cpu_cores", "memory_bytes"):
        pattern = mod.SIGNALS[name].split('"pod", "')[1].split('"')[0]
        for pod, svc in (("paymentservice-5bfff7cddc-nd9js", "paymentservice"), ("redis-cart-7d8f9c6b5-x2x4z", "redis-cart")):
            assert mod.re.fullmatch(pattern, pod).group(1) == svc  # PromQL neo cả chuỗi
        assert mod.SIGNALS[name].count("(") == mod.SIGNALS[name].count(")")


def test_prometheus_down_is_unavailable_not_ok(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path, signals=lambda s: None)
    r = mod.wait_clean(env, env.batch, "cx", {"signals": BASE})
    assert r["clean"] and r["baseline"] == "unavailable" and r["settle_s"] == 360  # 3 lần lỗi là thôi
    assert mod.wait_clean(env, env.batch, "cx", None)["baseline"] == "unavailable"


def test_baseline_measured_once_and_reused_on_resume(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path)
    first = mod.load_baseline(env, env.batch)
    assert first["signals"] == BASE and first["suspect"] is False
    monkeypatch.setattr(mod, "read_signals", lambda m=None: pytest.fail("không được đo lại"))
    env.batch.event("injected", case="c01")
    assert mod.load_baseline(env, env.batch) == first
    (env.batch.dir / "baseline.json").unlink()
    assert mod.load_baseline(env, env.batch) is None  # đã tiêm: 30 phút qua dính chaos


def test_baseline_suspect_when_window_not_quiet(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    env = _Env(mod, monkeypatch, tmp_path)
    old = (env.t - timedelta(hours=2)).isoformat()
    recent = (env.t - timedelta(minutes=5)).isoformat()
    env.incidents = lambda s: [{"id": "old", "status": "resolved", "resolved_at": old},
                               {"id": "new", "status": "resolved", "resolved_at": recent}]
    base = mod.load_baseline(env, env.batch)
    assert base["suspect"] and base["incidents_in_window"] == ["new"]


def test_read_signals_drops_nan_and_rejects_missing_signal(tmp_path, monkeypatch):
    mod = _mod(tmp_path)
    rows = [{"metric": {"service": "a"}, "value": [0, "NaN"]}, {"metric": {"service": "b"}, "value": [0, "0.5"]}]
    queries = []
    monkeypatch.setattr(mod, "prom_query", lambda q: queries.append(q) or rows)
    assert mod.read_signals(30) == {k: {"b": 0.5} for k in mod.SIGNALS}
    assert all(q.startswith("quantile_over_time(0.5, (") and q.endswith(")[30m:30s])") for q in queries)
    monkeypatch.setattr(mod, "prom_query", lambda q: [])
    assert mod.read_signals() is None


def test_quiet_without_plan_survives_api_errors_and_writes_partial(tmp_path, monkeypatch):
    """G5-13: đợt chỉ quiet không cần plan.yaml; lỗi API tạm thời không dừng lượt; quiet.json ghi dần."""
    mod = _mod(tmp_path)
    t0 = datetime(2026, 12, 3, 15, tzinfo=UTC)
    clock = {"t": t0}
    monkeypatch.setattr(mod, "now", lambda: clock["t"])
    monkeypatch.setattr(mod.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + timedelta(seconds=s)))
    monkeypatch.setattr(mod, "backend_url", lambda: "http://x")
    monkeypatch.setattr(mod, "password_for", lambda u: "pw")
    monkeypatch.setattr(mod, "backend_pod", lambda: {"uid": "u1", "restarts": 0, "image": "img"})
    monkeypatch.setattr(mod, "host_sample", lambda: {"mem_available_mb": 2000, "load1": 0.3})
    partial = []

    class FakeApi:
        def __init__(self, *a):
            pass

        def login(self):
            pass

        def get(self, path):
            mins = (clock["t"] - t0).total_seconds() / 60
            q = tmp_path / "q1" / "quiet.json"
            if q.exists():
                partial.append(json.loads(q.read_text(encoding="utf-8"))["complete"])
            if path == "/chaos":
                if 9 <= mins < 10:
                    raise RuntimeError("GET /chaos thất bại liên tiếp")
                return {"active": None}
            if path.startswith("/incidents/"):
                return {"id": path.rsplit("/", 1)[1], "detail": True}
            old = {"id": "old", "opened_at": (t0 - timedelta(hours=1)).isoformat()}
            new = {"id": "fp1", "opened_at": (t0 + timedelta(minutes=30)).isoformat(), "services": ["frontend"]}
            return [new, old] if mins >= 31 else [old]

    monkeypatch.setattr(mod, "Api", FakeApi)
    assert mod.main(["quiet", "--batch", "q1", "--hours", "1"]) == 0
    out = json.loads((tmp_path / "q1" / "quiet.json").read_text(encoding="utf-8"))
    assert out["complete"] is True and False in partial
    assert [i["id"] for i in out["incidents"]] == ["fp1"] and out["incidents"][0]["detail"]
    assert len(out["gaps"]) == 1 and out["chaos_violations"] == [] and len(out["backends"]) == 1
    assert not (tmp_path / "q1" / "plan.yaml").exists()


def test_plan_deploy_kind_is_a_separate_batch(tmp_path):
    """G5-26.3: kịch bản deploy lỗi chạy thành đợt riêng, báo cáo tách khỏi 7 kịch bản gốc."""
    mod = _mod(tmp_path)
    assert mod.main(["plan", "--batch", "d", "--reps", "3", "--kind", "deploy"]) == 0
    plan = yaml.safe_load((tmp_path / "d" / "plan.yaml").read_text(encoding="utf-8"))
    assert plan["kind"] == "deploy"
    assert [c["scenario"] for c in plan["cases"]] == ["productcatalog-bad-deploy"] * 3
    assert {c["service"] for c in plan["cases"]} == {"productcatalogservice"}
