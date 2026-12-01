"""G4-02.4: harness so sánh investigator (eval/bench/compare.py) — chạy bằng LLM giả, không mạng.

Case RCAEval tổng hợp (tests/fixtures/rcaeval_case.py) và recording live dựng từ FakeDataSource; không dùng case thật.
"""

import asyncio
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import compare  # noqa: E402
import stats  # noqa: E402
from mock_llm import HeuristicLLM  # noqa: E402

from src.agents.diagnose import DiagnoseConfig, diagnose  # noqa: E402
from src.agents.investigator import make_llm_investigator  # noqa: E402
from src.datasources.recording import RecordingDataSource, save_recording  # noqa: E402
from tests.fixtures.fake_datasource import ROOT_CAUSE as FAKE_ROOT  # noqa: E402
from tests.fixtures.fake_datasource import FakeDataSource  # noqa: E402
from tests.fixtures.rcaeval_case import CASE_ID, make_case  # noqa: E402
from tests.fixtures.rcaeval_case import ROOT as CASE_ROOT  # noqa: E402

COLUMNS = ("ac@1", "ac@3", "ac@1_fault", "valid_outputs", "grounding_mean", "path_valid_rate", "uncertain_rate",
           "cost_usd", "elapsed_s", "iterations_median", "tool_calls")


def _split_env(tmp_path):
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "re2-ob.jsonl").write_text(json.dumps({"case_id": CASE_ID, "dataset": "re2-ob", "service": CASE_ROOT,
                                                      "fault": "cpu", "repetition": 1}) + "\n", encoding="utf-8")
    split = tmp_path / "rcaeval.json"
    split.write_text(json.dumps({"splits": {"dev": [CASE_ID], "test": [CASE_ID]}}), encoding="utf-8")
    out = tmp_path / "compare"
    return ["--splits", str(split), "--answers", str(answers), "--blind", str(tmp_path / "blind"), "--out", str(out)], out


def test_held_out_split_refused_before_unlock_date():
    assert compare.held_out_refusal("dev", confirm=False) is None
    assert "Từ chối" in compare.held_out_refusal("test", confirm=True, today=date(2026, 12, 3))
    assert "Từ chối" in compare.held_out_refusal("generalization", confirm=True, today=date(2026, 12, 9))
    assert "--confirm-test" in compare.held_out_refusal("test", confirm=False, today=date(2026, 12, 10))
    assert compare.held_out_refusal("test", confirm=True, today=date(2026, 12, 10)) is None


def test_main_refuses_test_split_now(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "TEST_UNLOCK", date(2999, 1, 1))
    args, out = _split_env(tmp_path)
    assert compare.main(["--split", "test", "--mock-llm", "--confirm-test", *args]) == 2 and not out.exists()


def test_main_requires_llm_or_mock(tmp_path, monkeypatch):
    monkeypatch.setattr(compare.agent, "default_config", lambda: DiagnoseConfig(model="mock"))
    args, out = _split_env(tmp_path)
    assert compare.main(["--split", "dev", *args]) == 3 and not out.exists()
    assert compare.main(["--split", "dev", "--investigators", "single,foo", "--mock-llm", *args]) == 2


def test_main_refuses_rag_run_without_knowledge_store(tmp_path, monkeypatch):
    """Bài học G4-10: RAG bật mà kho trống / DB không vào được → từ chối, không ra số "có RAG" giả."""
    monkeypatch.setattr(compare.agent, "default_config", lambda: DiagnoseConfig(model="gpt-6-luna"))
    seen: list[bool] = []

    def require(config):
        seen.append(config.use_rag)
        if config.use_rag:
            raise compare.baselines.SetupError("kho trống")

    monkeypatch.setattr(compare.agent, "require_knowledge", require)
    args, out = _split_env(tmp_path)
    assert compare.main(["--split", "dev", *args]) == 3 and not out.exists()
    assert seen == [True]


def test_no_rag_flag_turns_rag_off_for_every_investigator():
    on = compare.make_config("react", mock_llm=True)
    off = [compare.make_config(n, mock_llm=True, use_rag=False) for n in compare.INVESTIGATORS]
    assert on.use_rag and not any(c.use_rag for c in off)


def test_compare_dev_with_mock_llm_has_every_column(tmp_path, monkeypatch):
    monkeypatch.setattr(compare.agent, "flush", lambda: None)
    make_case(tmp_path)
    args, out = _split_env(tmp_path)
    assert compare.main(["--split", "dev", "--mock-llm", "--max-iterations", "3", *args]) == 0
    [run_dir] = list(out.iterdir())
    doc = json.loads((run_dir / "compare.json").read_text(encoding="utf-8"))
    assert list(doc["investigators"]) == ["single", "react"] and doc["mock_llm"] is True and doc["n"] == 1
    for name, s in doc["investigators"].items():
        assert all(k in s for k in COLUMNS), name
        assert s["valid_outputs"] == 1 and s["errors"] == 0
    single, react = doc["investigators"]["single"], doc["investigators"]["react"]
    assert single["tool_calls"]["total"] == 0 and react["tool_calls"]["total"] == 2  # mock: 1 vòng × 2 tool
    assert single["iterations_median"] == 1 and react["iterations_median"] == 2
    assert set(doc["pairs"]["react"]) == {"ac@1", "ac@1_fault"}
    assert doc["configs"]["react"]["investigator"] == "react" and doc["configs"]["react"]["max_iterations"] == 3
    assert doc["git"] and "rca_react.md" in doc["prompts_sha256"]
    md = (run_dir / "compare.md").read_text(encoding="utf-8")
    assert "LLM giả" in md and "| react |" in md and "Tiêu chí quyết định 03/12" in md
    preds = sorted(run_dir.glob("dev-agent-*.jsonl"))
    assert {p.name.split("-")[2] for p in preds if not p.name.endswith(".rca.jsonl")} == {"single", "react"}
    row = json.loads(next(p for p in preds if "react" in p.name and not p.name.endswith(".rca.jsonl"))
                     .read_text(encoding="utf-8"))
    assert row["investigator"] == "react" and row["tool_calls"] == 2


def _recording(tmp_path) -> Path:
    rec_dir = tmp_path / "rec"
    inner = FakeDataSource()
    rec = RecordingDataSource(inner)
    window = inner.window()
    # investigator thật + LLM giả để bước thu thập (log, trace) cũng được ghi vào recording như live
    rca = asyncio.run(diagnose(rec, incident_id="inc-1", mode="live", window=window, alerts=[],
                               config=DiagnoseConfig(model="mock-llm"),
                               investigator=make_llm_investigator(HeuristicLLM())))
    save_recording(rec_dir, incident_id="inc-1", window=window, alerts=[], recorder=rec, rca=rca)
    return rec_dir


def test_compare_on_live_recordings(tmp_path, monkeypatch):
    monkeypatch.setattr(compare.agent, "flush", lambda: None)
    rec_dir = _recording(tmp_path)
    labels = tmp_path / "labels.yaml"
    labels.write_text(f"incidents:\n  - incident_id: inc-1\n    service: {FAKE_ROOT}\n    fault_type: mem\n"
                      "  - incident_id: inc-không-có-file\n    service: x\n", encoding="utf-8")
    out = tmp_path / "out"
    rc = compare.main(["--recordings", str(rec_dir), "--labels", str(labels), "--mock-llm", "--out", str(out)])
    assert rc == 0
    doc = json.loads(next(out.glob("recordings-*/compare.json")).read_text(encoding="utf-8"))
    assert doc["n"] == 1 and doc["source"].startswith("recording")
    for s in doc["investigators"].values():
        assert s["ac@1"]["value"] == 1.0 and s["ac@1_fault"]["value"] == 1.0  # mock heuristic thấy OOM của root
    rows = [json.loads(line) for f in out.glob("recordings-*/recordings-agent-*[0-9].jsonl")
            for line in f.read_text(encoding="utf-8").splitlines()]
    assert {r["investigator"] for r in rows} == {"single", "react"}
    assert next(r for r in rows if r["investigator"] == "single")["replay_misses"] == 0  # cùng lời gọi như lúc ghi
    assert compare.main(["--recordings", str(rec_dir), "--mock-llm", "--out", str(out)]) == 2  # thiếu --labels


def test_pair_stats_and_fixed_seed():
    base = {"_hits": {"ac@1": [True] * 10 + [False] * 20, "ac@1_fault": None}}
    other = {"_hits": {"ac@1": [True] * 12 + [False] * 18, "ac@1_fault": None}}
    p = compare.pair_stats(base, other)
    assert p["ac@1_fault"] is None
    assert p["ac@1"]["diff"] == pytest.approx(2 / 30) and "không coi là khác" in p["ac@1"]["verdict"]
    assert p["ac@1"]["only_other"] == 2 and p["ac@1"]["only_base"] == 0
    a, b = base["_hits"]["ac@1"], other["_hits"]["ac@1"]
    assert stats.paired_bootstrap_diff_ci(a, b) == stats.paired_bootstrap_diff_ci(a, b)  # seed cố định
    lo, hi = stats.paired_bootstrap_diff_ci(a, b)
    assert lo <= 2 / 30 <= hi
    with pytest.raises(ValueError):
        stats.paired_bootstrap_diff_ci([True], [])


def test_decision_checks():
    s = {"ac@1": {"value": 0.5}, "ac@1_fault": {"value": 0.3}, "grounding_mean": 0.9,
         "cost_usd": {"median": 0.02}, "elapsed_s": {"p90": 30.0}}
    r = {"ac@1": {"value": 0.5}, "ac@1_fault": {"value": 0.4}, "grounding_mean": 0.8,
         "cost_usd": {"median": 0.12}, "elapsed_s": {"p90": None}}
    checks = dict(compare.decision_checks(s, r))
    assert checks["AC@1 service + fault type: react ≥ single"] is True
    assert checks["Grounding: react không kém single"] is False
    assert checks["Chi phí median react ≤ 0,10 USD"] is False and checks["Thời gian p90 react < 180 s"] is None
