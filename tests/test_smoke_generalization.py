"""G6-19: scripts/smoke_generalization.py — chạy được trên case mẫu, không in ranking, không đọc đáp án."""

import importlib.util
from pathlib import Path

from tests.fixtures.rcaeval_case import make_case

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smoke_generalization", ROOT / "scripts/smoke_generalization.py")
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def test_dataset_from_case_id():
    assert smoke.dataset_of("re2-tt-0001") == "re2-tt" and smoke.dataset_of("re3-ob-0030") == "re3-ob"


def test_run_case_reports_structure_only(tmp_path):
    case = make_case(tmp_path, task_extra={"dataset": "re2-tt"})
    row = smoke.run_case(case)
    assert row["ok"] and row["valid"] and row["app_profile"] == "train-ticket"
    assert row["suspects"] >= 1 and sum(row["tool_calls"].values()) == row["suspects"] * len(smoke.SERVICE_TOOLS)
    # không có trường nào mang ranking / root cause
    assert not {"ranks", "ranking", "root_cause"} & set(row)
    s = smoke.summarize([row])["re2-tt"]
    assert s["n"] == 1 and s["exceptions"] == 0 and s["valid"] == 1
