"""G3-16: eval/bench/run_bench.py — ghi predictions đúng định dạng rcaeval-agent, không ghi đè, chặn tập Test."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import baselines  # noqa: E402
import run_bench  # noqa: E402

ANSWERS = [
    {"case_id": "re2-ob-0001", "dataset": "re2-ob", "service": "cartservice", "fault": "cpu", "repetition": 1},
    {"case_id": "re2-ob-0002", "dataset": "re2-ob", "service": "frontend", "fault": "delay", "repetition": 1},
    {"case_id": "re2-ob-0003", "dataset": "re2-ob", "service": "frontend", "fault": "mem", "repetition": 2},
]


@pytest.fixture
def env(tmp_path, monkeypatch):
    blind = tmp_path / "blind"
    for a in ANSWERS:
        case = blind / a["dataset"] / "cases" / a["case_id"]
        case.mkdir(parents=True)
        (case / "task.json").write_text(json.dumps({"case_id": a["case_id"], "dataset": "re2-ob",
                                                    "alert_time": 1705312345}))
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "re2-ob.jsonl").write_text("".join(json.dumps(a) + "\n" for a in ANSWERS))
    split_file = tmp_path / "rcaeval.json"
    split_file.write_text(json.dumps({"splits": {"train": [], "dev": ["re2-ob-0001", "re2-ob-0002"],
                                                 "test": ["re2-ob-0003"], "generalization": []}}))
    report = tmp_path / "report.md"
    report.write_text("# Report\n\nphần cũ giữ nguyên\n", encoding="utf-8")

    def fake(case: Path) -> list[str]:
        if case.name == "re2-ob-0002":
            raise RuntimeError("hỏng")
        return ["cartservice_cpu", "frontend"]

    monkeypatch.setitem(baselines.METHODS, "fake", fake)
    out = tmp_path / "pred"
    args = ["--split", "dev", "--method", "fake", "--splits", str(split_file), "--answers", str(answers),
            "--blind", str(blind), "--out", str(out), "--report", str(report)]
    return args, out, report


def test_test_split_requires_confirmation(env):
    args, out, _ = env
    args = [a if a != "dev" else "test" for a in args]
    assert run_bench.main(args) == 2
    assert not out.exists()


def _as_split(args, split):
    return [a if a != "dev" else split for a in args]


def test_generalization_also_requires_confirmation(env):
    args, out, _ = env
    assert run_bench.main(_as_split(args, "generalization")) == 2 and not out.exists()


def test_test_split_runs_once_then_refuses(env):
    args, out, _ = env
    args = [*_as_split(args, "test"), "--confirm-test"]
    assert run_bench.main(args) == 0
    assert run_bench.main(args) == 2  # chạy lần hai bị từ chối
    assert len(list(out.glob("test-fake-*.summary.json"))) == 1
    assert run_bench.main([*args, "--force-rerun"]) == 0


def test_held_out_rejects_limit(env):
    args, out, _ = env
    assert run_bench.main([*_as_split(args, "test"), "--confirm-test", "--limit", "1"]) == 2 and not out.exists()


def test_run_function_also_guards_held_out(env, tmp_path):
    with pytest.raises(PermissionError, match="giữ kín"):
        run_bench.run("test", "fake", answers={}, blind=tmp_path, out=tmp_path / "o")


def test_all_cases_failing_returns_4_and_keeps_report(env, monkeypatch):
    args, _, report = env
    before = report.read_text(encoding="utf-8")

    def broken(case):
        raise RuntimeError("API RCAEval đổi")

    monkeypatch.setitem(baselines.METHODS, "fake", broken)
    assert run_bench.main(args) == 4
    assert report.read_text(encoding="utf-8") == before


def test_writes_rcaeval_jsonl_and_summary(env):
    args, out, _ = env
    assert run_bench.main(args) == 0
    pred = next(out.glob("dev-fake-*.jsonl"))
    rows = [json.loads(line) for line in pred.read_text(encoding="utf-8").splitlines()]
    assert [r["case_id"] for r in rows] == ["re2-ob-0001", "re2-ob-0002"]
    assert all(isinstance(r["ranks"], list) and "wall_time_s" in r["usage"] for r in rows)
    assert rows[1]["ranks"] == [] and "hỏng" in rows[1]["error"]  # case lỗi: tính trượt, không dừng đợt
    s = json.loads(pred.with_suffix(".summary.json").read_text(encoding="utf-8"))
    assert s["n"] == 2 and s["errors"] == 1
    assert s["service"]["ac@1"] == 0.5 and s["indicator"]["ac@1"] == 0.5
    lo, hi = s["service"]["ac@1_ci95"]
    assert 0.0 <= lo <= 0.5 <= hi <= 1.0


def test_never_overwrites(env):
    args, out, _ = env
    run_bench.main(args)
    run_bench.main(args)
    assert len(list(out.glob("dev-fake-*.summary.json"))) == 2
    assert len([p for p in out.glob("dev-fake-*.jsonl")]) == 2


def test_report_section_replaced_in_place(env):
    args, _, report = env
    run_bench.main(args)
    run_bench.main(args)
    text = report.read_text(encoding="utf-8")
    assert text.startswith("# Report\n\nphần cũ giữ nguyên\n")
    assert text.count(run_bench.START) == 1 and text.count("| dev | fake |") == 1


def test_limit_run_writes_but_stays_out_of_report(env):
    args, out, report = env
    run_bench.main([*args, "--limit", "1"])
    pred = next(out.glob("dev-fake-*.jsonl"))
    assert len(pred.read_text(encoding="utf-8").splitlines()) == 1
    assert run_bench.START not in report.read_text(encoding="utf-8")
    assert "| dev | fake |" not in run_bench.render_table(out)


def test_limit_zero_rejected(env):
    args, _, _ = env
    with pytest.raises(ValueError):
        run_bench.main([*args, "--limit", "0"])


def test_setup_error_aborts_without_files(env, monkeypatch):
    args, out, report = env

    def broken(case):
        raise baselines.SetupError("thiếu gói")

    monkeypatch.setitem(baselines.METHODS, "fake", broken)
    assert run_bench.main(args) == 3
    assert not list(out.glob("*.jsonl")) and run_bench.START not in report.read_text(encoding="utf-8")


def test_broken_markers_raise(tmp_path):
    report = tmp_path / "r.md"
    report.write_text(f"a\n{run_bench.END}\nb\n{run_bench.START}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mốc"):
        run_bench.update_report(report, "x")


def test_unknown_case_in_split_fails(env, tmp_path):
    args, _, _ = env
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"splits": {"dev": ["re2-ob-9999"]}}))
    i = args.index("--splits")
    with pytest.raises(KeyError, match="re2-ob-9999"):
        run_bench.main([*args[:i + 1], str(bad), *args[i + 2:]])


def test_signal_indicator():
    assert baselines.signal_indicator("latency_p99_seconds") == "latency"
    assert baselines.signal_indicator("cpu_cores") == "cpu"
    assert baselines.signal_indicator("memory_bytes") == "mem"
    # ReplayDataSource (G3-15) giữ tên indicator gốc của RCAEval
    assert [baselines.signal_indicator(s) for s in ("cpu", "mem", "diskio", "socket")] == ["cpu", "mem", "diskio",
                                                                                          "socket"]
    assert baselines.signal_indicator("error_ratio") is None and baselines.signal_indicator("request_rate") is None


def _fake_rcaeval(monkeypatch, tmp_path, dataset="re1-ob"):
    """RCAEval giả (CI không có pandas / RCAEval): ghi lại tham số gọi."""
    case = tmp_path / "case"
    case.mkdir()
    (case / "task.json").write_text(json.dumps({"case_id": "x", "dataset": dataset, "alert_time": 1000}),
                                    encoding="utf-8")
    calls = {}

    def fake_baro(df, t, dataset=None):
        calls["baro"] = (df, t, dataset)
        return {"ranks": ["svc_cpu"]}

    def fake_mmbaro(data, t, dataset=None):
        calls["mmbaro"] = (sorted(data), t, dataset)
        return {"ranks": ["svc_cpu"]}

    monkeypatch.setattr(baselines, "_bench_deps", lambda: (None, fake_baro, fake_mmbaro))
    monkeypatch.setattr(baselines, "_load", lambda c, name, task: f"df:{name}")
    monkeypatch.setattr(baselines, "_read_metrics", lambda c, task: "df:metrics")
    return case, calls


def test_baro_rcaeval_passes_dataset(monkeypatch, tmp_path):
    case, calls = _fake_rcaeval(monkeypatch, tmp_path)
    assert baselines.METHODS["baro-rcaeval"](case) == ["svc_cpu"]
    assert calls["baro"] == ("df:metrics", 1000, "re1-ob")


def test_mmbaro_always_passes_every_source(monkeypatch, tmp_path):
    case, calls = _fake_rcaeval(monkeypatch, tmp_path)  # không có file logts / tracets: vẫn có đủ khóa
    baselines.METHODS["mmbaro"](case)
    assert calls["mmbaro"] == (["logts", "metric", "tracets_err", "tracets_lat"], 1000, "re1-ob")


@pytest.mark.parametrize(("sw", "expected"), [
    ({"start": 100, "end": 900}, (100.0, 900.0)),
    ({"before": 300, "after": 120}, (700.0, 1120.0)),
    (None, (400.0, 1600.0)),
    ({"unknown": 1}, (400.0, 1600.0)),
])
def test_standard_window(sw, expected):
    assert baselines.standard_window({"alert_time": 1000, "standard_window": sw}) == expected


def test_baro_ours_on_synthetic_replay_case(tmp_path):
    from tests.fixtures.rcaeval_case import ROOT as ROOT_CAUSE
    from tests.fixtures.rcaeval_case import make_case

    ranks = baselines.METHODS["baro"](make_case(tmp_path))
    assert ranks[0] == f"{ROOT_CAUSE}_cpu"  # case tổng hợp: lỗi cpu ở cartservice
    assert len(ranks) == len(set(ranks)) <= baselines.MAX_RANKS


def test_run_bench_baro_end_to_end(tmp_path):
    """Một split tổng hợp 1 case qua ReplayDataSource thật: ghi predictions + summary + bảng report."""
    from tests.fixtures.rcaeval_case import CASE_ID, make_case

    make_case(tmp_path)
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "re2-ob.jsonl").write_text(json.dumps({"case_id": CASE_ID, "dataset": "re2-ob",
                                                      "service": "cartservice", "fault": "cpu",
                                                      "repetition": 1}) + "\n", encoding="utf-8")
    split = tmp_path / "rcaeval.json"
    split.write_text(json.dumps({"splits": {"dev": [CASE_ID]}}), encoding="utf-8")
    report, out = tmp_path / "report.md", tmp_path / "pred"
    report.write_text("# Report\n", encoding="utf-8")
    rc = run_bench.main(["--split", "dev", "--method", "baro", "--splits", str(split), "--answers", str(answers),
                         "--blind", str(tmp_path / "blind"), "--out", str(out), "--report", str(report)])
    assert rc == 0
    summary = json.loads(next(out.glob("*.summary.json")).read_text(encoding="utf-8"))
    assert summary["n"] == 1 and summary["errors"] == 0
    assert summary["service"]["ac@1"] == 1.0 and summary["indicator"]["ac@1"] == 1.0
    assert "| dev | baro | 1 | 0 |" in report.read_text(encoding="utf-8")


def test_rcaeval_methods_need_bench_deps_only_when_called():
    # import baselines không cần pandas / RCAEval (CI chỉ cài requirements.txt)
    assert set(baselines.METHODS) >= {"baro", "baro-rcaeval", "mmbaro"}
