"""MVP-20: sinh kế hoạch tiêm (nhãn) đúng và không ghi đè nhãn đã chốt."""

import importlib.util
from pathlib import Path

import yaml

from src.models.chaos import CHAOS_SCENARIOS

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
    assert len(cases) == 2 * len(CHAOS_SCENARIOS)
    by_id = {s.id: s for s in CHAOS_SCENARIOS}
    for c in cases:
        assert c["service"] == by_id[c["scenario"]].target and c["fault_type"] == by_id[c["scenario"]].fault_type
    assert all(a["scenario"] != b["scenario"] for a, b in zip(cases, cases[1:]))


def test_plan_never_overwrites(tmp_path):
    mod = _mod(tmp_path)
    assert mod.main(["plan", "--batch", "t"]) == 0
    assert mod.main(["plan", "--batch", "t", "--seed", "9"]) == 2
