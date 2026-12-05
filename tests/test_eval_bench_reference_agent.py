"""G5-44: method `reference-agent` (reference agent RCAEval làm baseline) — chi phí, thư mục tạm, nối vào run_bench."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import baselines  # noqa: E402
import reference_agent  # noqa: E402
import run_bench  # noqa: E402

TASK = {"case_id": "re2-ob-0001", "dataset": "re2-ob", "alert_time": 1705697241,
        "standard_window": {"start": 1705696641, "end": 1705697841},
        "candidate_services": ["cartservice", "frontend"], "candidate_indicators": ["cartservice_cpu"],
        "files": {"metrics": "metrics.csv"}, "system": "Online Boutique"}


def _usage(prompt, out, cached=None):
    details = SimpleNamespace(cached_tokens=cached) if cached is not None else None
    return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=out,
                                                 prompt_tokens_details=details))


def test_cost_uses_backend_prices_with_cached_input():
    prices = (0.10, 0.01, 0.50)
    assert reference_agent.response_cost(_usage(1_000_000, 0), prices) == pytest.approx(0.10)
    assert reference_agent.response_cost(_usage(1_000_000, 1_000_000, cached=400_000), prices) == pytest.approx(
        0.6 * 0.10 + 0.4 * 0.01 + 0.50)
    assert reference_agent.response_cost(SimpleNamespace(usage=None), prices) == 0.0


def _case(tmp_path, task=TASK):
    case = tmp_path / "blind/re2-ob/cases" / task["case_id"]
    case.mkdir(parents=True)
    (case / "task.json").write_text(json.dumps(task))
    (case / "metrics.csv").write_text("time,cartservice_cpu\n1,0.1\n")
    return case


def test_view_maps_alert_time_to_inject_time_without_touching_the_export(tmp_path):
    case = _case(tmp_path)
    with reference_agent.rcaeval_view(case) as view:
        task = json.loads((view / "task.json").read_text())
        assert task["inject_time"] == task["alert_time"] == TASK["alert_time"]
        assert (view / "metrics.csv").is_symlink() and (view / "metrics.csv").read_text().startswith("time")
        tmp = view
    assert not tmp.exists()
    assert "inject_time" not in json.loads((case / "task.json").read_text())  # export mù không đổi


def test_view_rejects_task_without_alert_time(tmp_path):
    case = _case(tmp_path, {k: v for k, v in TASK.items() if k != "alert_time"})
    with pytest.raises(ValueError), reference_agent.rcaeval_view(case):
        pass


def test_quality_counts_submits_and_spreads():
    q = reference_agent.quality([
        {"stop_reason": "submit", "steps": 4, "tool_calls": 3, "cost_usd": 0.01, "elapsed_s": 10},
        {"stop_reason": "no_submit", "steps": 30, "tool_calls": 29, "cost_usd": 0.05, "elapsed_s": 90},
        None,
    ])
    assert q["n"] == 3 and q["submitted"] == 1
    assert q["stop_reasons"] == {"no_submit": 1, "submit": 1}
    assert q["cost_usd"]["total"] == pytest.approx(0.06) and q["steps"]["p90"] == 30


def test_missing_key_is_setup_error(monkeypatch):
    pytest.importorskip("RCAEval.agent.react")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(baselines.SetupError):
        reference_agent.make_method()


def _submit_completion(ranks):
    """LLM giả: lượt 1 gọi describe_case, lượt 2 nộp `ranks`."""
    turns = iter([("describe_case", {}), ("submit", {"ranks": ranks, "reasoning": "giả"})])

    def completion(**_):
        name, args = next(turns)
        call = SimpleNamespace(id=f"c-{name}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))
        msg = SimpleNamespace(content="", tool_calls=[call])
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=100,
                                                     prompt_tokens_details=None))
    return completion


def test_runs_real_rcaeval_loop_on_blind_case(tmp_path):
    pytest.importorskip("RCAEval.agent.react")
    case = _case(tmp_path)
    fn = reference_agent.make_method(completion=_submit_completion(["cartservice_cpu", "frontend"]),
                                     model="openai/test", trajectories=tmp_path / "traj")
    res = fn(case)
    assert res.ranks == ["cartservice_cpu", "frontend"]
    assert res.extra["stop_reason"] == "submit" and res.extra["steps"] == 2 and res.extra["tool_calls"] == 2
    assert res.extra["cost_usd"] > 0 and res.extra["model"] == "openai/test"
    lines = (tmp_path / "traj/re2-ob-0001.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["type"] == "meta" and json.loads(lines[-1])["type"] == "result"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    answers = [{"case_id": "re2-ob-0001", "dataset": "re2-ob", "service": "cartservice", "fault": "cpu",
                "repetition": 1},
               {"case_id": "re2-ob-0002", "dataset": "re2-ob", "service": "frontend", "fault": "delay",
                "repetition": 1}]
    for a in answers:
        _case(tmp_path, {**TASK, "case_id": a["case_id"]})
    (tmp_path / "answers").mkdir()
    (tmp_path / "answers/re2-ob.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers))
    split_file = tmp_path / "rcaeval.json"
    split_file.write_text(json.dumps({"splits": {"train": [], "dev": [a["case_id"] for a in answers], "test": [],
                                                 "generalization": []}}))
    report = tmp_path / "report.md"
    report.write_text("# Report\n", encoding="utf-8")

    def fake(case: Path) -> baselines.CaseResult:
        return baselines.CaseResult(ranks=["cartservice_cpu"], extra={
            "model": "openai/x", "stop_reason": "submit", "steps": 5, "tool_calls": 4, "elapsed_s": 12.0,
            "cost_usd": 0.02})

    monkeypatch.setattr(reference_agent, "make_method", lambda: fake)
    out = tmp_path / "pred"
    args = ["--split", "dev", "--method", "reference-agent", "--splits", str(split_file), "--answers",
            str(tmp_path / "answers"), "--blind", str(tmp_path / "blind"), "--out", str(out), "--report", str(report)]
    return args, out, report


def test_run_bench_scores_reference_agent_and_reports_it(bench):
    args, out, report = bench
    assert run_bench.main(args) == 0
    summary = json.loads(next(out.glob("dev-reference-agent-*.summary.json")).read_text())
    assert summary["service"]["ac@1"] == 0.5 and summary["cost_usd_total"] == pytest.approx(0.04)
    assert summary["reference"]["submitted"] == 2
    row = json.loads(next(out.glob("dev-reference-agent-*[0-9].jsonl")).read_text().splitlines()[0])
    assert row["model"] == "openai/x" and row["ranks"] == ["cartservice_cpu"]
    text = report.read_text()
    assert "| dev | reference-agent | re2-ob | 2 |" in text
    assert "Reference agent RCAEval: chi phí" in text


def test_agent_is_compared_against_reference_agent(bench):
    args, out, _ = bench
    assert run_bench.main(args) == 0
    answers = {"re2-ob-0001": {"service": "cartservice", "fault": "cpu", "dataset": "re2-ob"},
               "re2-ob-0002": {"service": "frontend", "fault": "delay", "dataset": "re2-ob"}}
    res = run_bench.compare_with(out, "dev", {"re2-ob-0001": ["cartservice"], "re2-ob-0002": ["frontend"]}, answers)
    assert res["vs"]["reference-agent"]["agent_only"] == 1
    assert "reference-agent" not in res["vs_missing"]
