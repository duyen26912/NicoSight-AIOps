"""G5-45: eval/bench/export_dashboard.py — chép đúng số từ summary mới nhất, nhãn split, vai trò, file đã commit khớp."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import export_dashboard  # noqa: E402

from src.models.evaluation import EvalSummary  # noqa: E402


def _level(ac1, ci=(0.1, 0.9)):
    return {"ac@1": ac1, "ac@3": ac1, "ac@5": ac1, "avg@5": ac1, "ac@1_ci95": list(ci), "ac@3_ci95": list(ci)}


def _summary(split, method, created, *, ac1=0.5, fault=0.3, limit=None, stopped=None, model=None, agent=False,
             vs=None):
    s = {"n": 30, "covered": 30, "service": _level(ac1), "indicator": _level(fault),
         "avg@5_by_fault": {"delay": 0.8, "cpu": 1.0}, "errors": 0,
         "by_dataset": {"re2-ob": {"n": 30, "covered": 30, "service": _level(ac1), "indicator": None, "errors": 0}},
         "split": split, "method": method, "git": "abc1234", "created": created,
         "predictions": f"{split}-{method}-{created}.jsonl", "limit": limit, "cost_usd_total": 0.0, "stopped": stopped,
         "config": {"model": model} if model else None}
    if agent:
        s["agent"] = {"n": 30, "valid_outputs": 29, "grounding_mean": 0.98, "path_valid_rate": 0.95,
                      "cost_usd": {"total": 0.03, "p50": 0.001, "p90": 0.002},
                      "elapsed_s": {"total": 400, "p50": 13.0, "p90": 16.0},
                      "uncertain_reasons": {"none": 27, "insufficient_sources": 3}}
        s["vs"] = vs or {}
        s["vs_missing"] = ["mmbaro"]
    return s


def _write(d: Path, s: dict, name: str | None = None):
    d.mkdir(exist_ok=True)
    (d / (name or f"{s['split']}-{s['method']}-{s['created']}.summary.json")).write_text(json.dumps(s))


def test_latest_full_run_per_split_method_and_labels(tmp_path):
    p = tmp_path / "pred"
    _write(p, _summary("dev", "baro", "20261123T000000", ac1=0.8))
    _write(p, _summary("dev", "baro", "20261124T000000", ac1=0.9))
    _write(p, _summary("dev", "baro", "20261125T000000", ac1=0.1, limit=3))  # --limit: bỏ
    _write(p, _summary("dev", "agent", "20261126T000000", ac1=0.1, model="mock", agent=True))  # mock: bỏ
    _write(p, _summary("dev", "agent", "20261125T000000", ac1=1.0, fault=0.73, model="gpt-6-luna", agent=True,
                       vs={"baro": {"p": 0.125, "p_holm": 0.25, "agent_only": 4, "baseline_only": 0,
                                    "baseline_predictions": "x.jsonl", "baseline_git": "278a9d1"}}))
    _write(p, _summary("test", "reference-agent", "20261210T000000", ac1=0.7))
    _write(p, _summary("train", "baro", "20261123T000000"))

    data = export_dashboard.build(p, None)
    EvalSummary.model_validate(data)
    runs = {(r["split"], r["method"]): r for r in data["runs"]}
    assert list(runs) == [("train", "baro"), ("dev", "agent"), ("dev", "baro"), ("test", "reference-agent")]
    assert runs[("dev", "baro")]["service"]["ac1"] == 0.9 and runs[("dev", "baro")]["role"] == "baseline"
    assert runs[("dev", "agent")]["role"] == "agent" and runs[("dev", "agent")]["split_kind"] == "development"
    assert runs[("test", "reference-agent")]["split_kind"] == "report"
    a = runs[("dev", "agent")]
    assert a["service"]["ac1"] == 1.0 and a["service_fault"]["ac1"] == 0.73
    assert a["service_fault"]["ac1_ci95"] == [0.1, 0.9]
    assert a["agent"]["uncertain_rate"] == 0.1 and a["agent"]["cost_usd_p50"] == 0.001
    assert a["vs"]["baro"] == {"p": 0.125, "p_holm": 0.25, "agent_only": 4, "baseline_only": 0,
                               "baseline_git": "278a9d1"}
    assert a["by_dataset"]["re2-ob"]["service_fault"] is None  # mức không chấm được giữ None
    assert list(a["avg5_by_fault"]) == ["cpu", "delay"]
    assert data["generated_at"] == "20261210T000000"
    assert data["baselines"][:4] == ["baro", "baro-rcaeval", "mmbaro", "reference-agent"]


def test_unknown_baseline_appended_and_empty_dir(tmp_path):
    p = tmp_path / "pred"
    _write(p, _summary("dev", "zzz", "20261123T000000"))
    data = export_dashboard.build(p, None)
    assert data["baselines"][-1] == "zzz"
    empty = export_dashboard.build(tmp_path / "khong-co", None)
    assert empty["runs"] == [] and empty["generated_at"] is None
    EvalSummary.model_validate(empty)


def _preds(d: Path, s: dict, ranks: dict[str, list[str]]):
    (d / s["predictions"]).write_text("".join(json.dumps({"case_id": c, "ranks": r}) + "\n" for c, r in ranks.items()))


def test_paired_mcnemar_both_levels_and_carry_over(tmp_path):
    p, ans = tmp_path / "pred", tmp_path / "answers"
    ans.mkdir()
    cases = [f"re2-ob-{i:04d}" for i in range(1, 11)]
    (ans / "re2-ob.jsonl").write_text("".join(
        json.dumps({"case_id": c, "dataset": "re2-ob", "service": "cartservice", "fault": "cpu"}) + "\n" for c in cases))
    ag = _summary("dev", "agent", "20261130T000000", model="gpt-6-luna", agent=True)
    ref = _summary("dev", "reference-agent", "20261205T000000")
    _write(p, ag)
    _write(p, ref)
    # agent: đúng service ở cả 10 case, đúng fault ở 8; reference: đúng service cả 10, đúng fault ở 2 case đầu.
    _preds(p, ag, {c: ["cartservice_cpu" if i < 8 else "cartservice_mem"] for i, c in enumerate(cases)})
    _preds(p, ref, {c: ["cartservice_cpu" if i < 2 else "cartservice_latency"] for i, c in enumerate(cases)})

    data = export_dashboard.build(p, ans)
    EvalSummary.model_validate(data)
    agent_run = next(r for r in data["runs"] if r["method"] == "agent")
    pr = agent_run["paired"]["reference-agent"]
    assert pr["baseline_predictions"] == ref["predictions"]
    assert pr["service"]["p"] == 1.0 and pr["service"]["agent_only"] == 0
    f = pr["service_fault"]
    assert (f["agent_correct"], f["baseline_correct"], f["agent_only"], f["baseline_only"]) == (8, 2, 6, 0)
    assert f["p"] == 2 * 0.5 ** 6 and f["p_holm"] == f["p"]
    assert next(r for r in data["runs"] if r["method"] == "reference-agent")["paired"] == {}

    # Không có đáp án (CI): giữ khối paired cũ cho đúng cặp file; baseline chạy lại thì bỏ cặp cũ.
    kept = export_dashboard.build(p, None, previous=data)
    assert kept["runs"] == data["runs"]
    ref2 = _summary("dev", "reference-agent", "20261206T000000")
    _write(p, ref2)
    dropped = export_dashboard.build(p, None, previous=data)
    assert next(r for r in dropped["runs"] if r["method"] == "agent")["paired"] == {}


def test_paired_skips_baseline_with_errors_or_other_cases(tmp_path):
    p, ans = tmp_path / "pred", tmp_path / "answers"
    ans.mkdir()
    (ans / "re2-ob.jsonl").write_text(json.dumps({"case_id": "c1", "dataset": "re2-ob", "service": "a", "fault": "cpu"}))
    ag = _summary("dev", "agent", "20261130T000000", model="gpt-6-luna", agent=True)
    bad = {**_summary("dev", "baro", "20261123T000000"), "errors": 1}
    other = _summary("dev", "mmbaro", "20261123T000000")
    for s, ranks in ((ag, {"c1": ["a_cpu"]}), (bad, {"c1": ["a"]}), (other, {"c2": ["a"]})):
        _write(p, s)
        _preds(p, s, ranks)
    assert next(r for r in export_dashboard.build(p, ans)["runs"] if r["method"] == "agent")["paired"] == {}


def test_hand_written_sections_marked_with_source():
    for section in (export_dashboard.LIVE, export_dashboard.SAFETY):
        assert section["source"] == "viết tay từ eval/results/report.md"
        assert section["split_kind"] == "report"  # đợt b2 / Track B trên bản freeze (09/12)


def test_check_flag(tmp_path):
    p, out = tmp_path / "pred", tmp_path / "dash.json"
    _write(p, _summary("dev", "baro", "20261123T000000"))
    args = ["--predictions", str(p), "--out", str(out)]
    assert export_dashboard.main([*args, "--check"]) == 1
    assert export_dashboard.main(args) == 0
    assert export_dashboard.main([*args, "--check"]) == 0


def test_committed_dashboard_json_matches_predictions():
    """eval/results/dashboard.json phải sinh lại từ eval/predictions: thêm lần chạy bench thì chạy lại export."""
    assert export_dashboard.main(["--check"]) == 0, "chạy: python eval/bench/export_dashboard.py"
    EvalSummary.model_validate(json.loads(export_dashboard.OUT.read_text(encoding="utf-8")))
