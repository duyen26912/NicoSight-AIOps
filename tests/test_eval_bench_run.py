"""G3-16: eval/bench/run_bench.py — ghi predictions đúng định dạng rcaeval-agent, không ghi đè, chặn tập Test."""

import json
import subprocess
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


def test_table_splits_by_dataset(env, tmp_path):
    """Split nhiều bộ: mỗi bộ một dòng, thêm một dòng gộp; lỗi đếm theo bộ."""
    args, out, report = env
    (tmp_path / "blind/re1-ob/cases/re1-ob-0001").mkdir(parents=True)
    (tmp_path / "answers/re1-ob.jsonl").write_text(json.dumps(
        {"case_id": "re1-ob-0001", "dataset": "re1-ob", "service": "cartservice", "fault": "cpu", "repetition": 1}))
    (tmp_path / "rcaeval.json").write_text(json.dumps({"splits": {
        "dev": ["re1-ob-0001", "re2-ob-0001", "re2-ob-0002"]}}))
    assert run_bench.main(args) == 0
    s = json.loads(next(out.glob("*.summary.json")).read_text(encoding="utf-8"))
    assert {d: (v["n"], v["errors"], v["service"]["ac@1"]) for d, v in s["by_dataset"].items()} == {
        "re1-ob": (1, 0, 1.0), "re2-ob": (2, 1, 0.5)}
    assert len(s["by_dataset"]["re2-ob"]["service"]["ac@1_ci95"]) == 2
    text = report.read_text(encoding="utf-8")
    assert "| dev | fake | re1-ob | 1 | 0 | 1.000" in text and "| dev | fake | re2-ob | 2 | 1 | 0.500" in text
    assert "| dev | fake | gộp | 3 | 1 | 0.667" in text


def test_git_hash_marks_dirty_tree(tmp_path, monkeypatch):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null",
                        "-c", "commit.gpgsign=false", *a],
                       cwd=tmp_path, check=True, capture_output=True)
    git("init")
    (tmp_path / "eval/results").mkdir(parents=True)
    (tmp_path / "a.py").write_text("1")
    (tmp_path / "eval/results/report.md").write_text("x")
    git("add", ".")
    git("commit", "-m", "x")
    monkeypatch.setattr(run_bench, "ROOT", tmp_path)
    clean = run_bench.git_hash()
    assert clean != "unknown" and not clean.endswith("-dirty")
    (tmp_path / "eval/results/report.md").write_text("y")  # sản phẩm của bench: không tính
    assert run_bench.git_hash() == clean
    (tmp_path / "eval/bench").mkdir()
    (tmp_path / "eval/bench/new.py").write_text("3")  # code chưa theo dõi cũng tính
    assert run_bench.git_hash() == f"{clean}-dirty"
    (tmp_path / "eval/bench/new.py").unlink()
    (tmp_path / "a.py").write_text("2")
    assert run_bench.git_hash() == f"{clean}-dirty"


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
        return {"ranks": ["svc_cpu", *(f"s{i}_cpu" for i in range(30))]}

    def fake_mmbaro(data, t, dataset=None):
        calls["mmbaro"] = (sorted(data), t, dataset)
        return {"ranks": ["svc_cpu", *(f"s{i}_cpu" for i in range(30))]}

    monkeypatch.setattr(baselines, "_bench_deps", lambda: (fake_baro, fake_mmbaro))
    monkeypatch.setattr(baselines, "_read_logts", lambda c, t: "df:logts")
    monkeypatch.setattr(baselines, "_read_tracets", lambda c, name, t: f"df:{name}")
    monkeypatch.setattr(baselines, "_read_metrics", lambda c, t: "df:metrics")
    return case, calls


def test_baro_rcaeval_passes_dataset(monkeypatch, tmp_path):
    case, calls = _fake_rcaeval(monkeypatch, tmp_path)
    ranks = baselines.METHODS["baro-rcaeval"](case)
    assert ranks[0] == "svc_cpu" and len(ranks) == 31  # ranks là metric thô: cắt 10 làm hụt service ở AC@3 / Avg@5
    assert calls["baro"] == ("df:metrics", 1000, "re1-ob")


def test_mmbaro_always_passes_every_source(monkeypatch, tmp_path):
    case, calls = _fake_rcaeval(monkeypatch, tmp_path)  # không có file logts / tracets: vẫn có đủ khóa
    assert len(baselines.METHODS["mmbaro"](case)) == 31
    assert calls["mmbaro"] == (["logts", "metric", "tracets_err", "tracets_lat"], 1000, "re1-ob")


def _metrics_csv(case: Path, before: int, after: int, *, dup_time: bool = False) -> int:
    """metrics.csv tổng hợp: alert ở t=10_000, 1 s / dòng. `a_mem` chỉ có số ở dòng đầu file (nằm ngoài cửa sổ), sau
    đó trống; `b_cpu` trống ở dòng đầu file và là inf ở dòng alert."""
    alert = 10_000
    lines = ["time,a_cpu,a_mem,a_latency-50,a_latency-90,b_cpu" + (",time" if dup_time else "")]
    for k, sec in enumerate(range(alert - before, alert + after)):
        row = [sec, k % 7, 5.0 if k == 0 else "", 1, 2 + k % 3, {0: "", before: "inf"}.get(k, 3)]
        lines.append(",".join(map(str, row + ([sec + 86_400] if dup_time else []))))
    (case / "metrics.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return alert


def test_read_metrics_matches_rcaeval_main(tmp_path):
    """main.py 1.12.0: bỏ latency-50, inf → NaN, ffill + fillna(0) trên CẢ file rồi mới lấy 600 DÒNG mỗi bên."""
    pytest.importorskip("pandas")
    alert = _metrics_csv(tmp_path, 900, 700)
    df = baselines._read_metrics(tmp_path, alert)
    assert list(df.columns) == ["time", "a_cpu", "a_mem", "a_latency", "b_cpu"]
    assert list(df["time"]) == list(range(alert - 600, alert + 600)) and list(df.index) == list(range(1200))
    assert (df["a_mem"] == 5.0).all()  # ffill từ dòng đầu file, ngoài cửa sổ
    assert df["b_cpu"].iloc[600] == 3  # inf → NaN → ffill


def test_read_metrics_fills_leading_blank_with_zero(tmp_path):
    pytest.importorskip("pandas")
    alert = _metrics_csv(tmp_path, 10, 10)
    df = baselines._read_metrics(tmp_path, alert)
    assert len(df) == 20 and df["b_cpu"].iloc[0] == 0


def test_read_metrics_counts_rows_not_seconds(tmp_path):
    """tail / head đếm dòng: file thưa (2 s / dòng) vẫn lấy 600 dòng mỗi bên, rộng hơn ±600 s."""
    pytest.importorskip("pandas")
    lines = ["time,a_cpu"] + [f"{s},{s % 5}" for s in range(8_000, 12_000, 2)]
    (tmp_path / "metrics.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    df = baselines._read_metrics(tmp_path, 10_000)
    assert len(df) == 1200 and df["time"].iloc[0] == 10_000 - 1200


def test_read_metrics_drops_repeated_time(tmp_path):
    pytest.importorskip("pandas")
    alert = _metrics_csv(tmp_path, 5, 5, dup_time=True)
    df = baselines._read_metrics(tmp_path, alert)
    assert "time.1" not in df.columns and list(df["time"]) == list(range(alert - 5, alert + 5))


def test_logts_and_tracets_take_40_rows_each_side_unfilled(tmp_path):
    """main.py: logts / tracets lấy args.length*4//2 = 40 dòng mỗi bên, không ffill (RCAEval tự ffill trace)."""
    pytest.importorskip("pandas")
    text = "time,svc_1\n" + "".join(f"{s},{'' if s == 9_990 else s % 4}\n" for s in range(9_000, 11_000, 15))
    for name in ("logts", "tracets_err"):
        (tmp_path / f"{name}.csv").write_text(text, encoding="utf-8")
    for df in (baselines._read_logts(tmp_path, 10_000), baselines._read_tracets(tmp_path, "tracets_err", 10_000)):
        assert len(df) == 80 and (df["time"] < 10_000).sum() == 40
        assert df.loc[df["time"] == 9_990, "svc_1"].isna().all()


def test_missing_logts_gets_two_row_time_frame(tmp_path):
    """Bộ không có log (RE1-OB): mmnsigma gọi drop_constant(logts) = df.loc[:, (df != df.iloc[0]).any()] — bảng
    rỗng làm df.iloc[0] báo IndexError (lỗi thật 22/11). Bảng 2 dòng chỉ có `time` chạy được và không cho tín hiệu."""
    pytest.importorskip("pandas")
    df = baselines._read_logts(tmp_path, 1000)
    assert list(df.columns) == ["time"] and list(df["time"]) == [999, 1000]
    kept = df.loc[:, (df != df.iloc[0]).any()]  # đúng biểu thức của RCAEval drop_constant
    assert list(kept.columns) == ["time"]
    assert len(baselines._read_tracets(tmp_path, "tracets_err", 1000)) == 0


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
    assert "| dev | baro | re2-ob | 1 | 0 |" in report.read_text(encoding="utf-8")


def test_rcaeval_methods_need_bench_deps_only_when_called():
    # import baselines không cần pandas / RCAEval (CI chỉ cài requirements.txt)
    assert set(baselines.METHODS) >= {"baro", "baro-rcaeval", "mmbaro"}


# ---- G3-17: CaseResult, file phụ .rca.jsonl, trần chi phí ----
def _case_result_method(cost=0.01):
    def fn(case):
        rca = {"ranking": ["cartservice"], "uncertain_reason": None, "cost_usd": cost, "elapsed_s": 1.0,
               "propagation_path": ["cartservice"], "runs": [], "evidence": []}
        return baselines.CaseResult(ranks=["cartservice_cpu"], extra={"cost_usd": cost, "valid": True, "model": "m-x",
                                                                       "case_id": "HACK"}, raw=rca)
    return fn


def test_case_result_extra_and_sidecar(env, tmp_path):
    args, out, _ = env
    answers = {a["case_id"]: a for a in ANSWERS[:2]}
    path = run_bench.run("dev", "fakeagent", answers=answers, blind=tmp_path / "blind", out=out,
                         fn=_case_result_method(), raw=True)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["case_id"] == "re2-ob-0001" and rows[0]["model"] == "m-x" and rows[0]["valid"] is True
    side = [json.loads(line) for line in path.with_suffix(".rca.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [s["case_id"] for s in side] == ["re2-ob-0001", "re2-ob-0002"] and side[0]["rca"]["ranking"]
    s = json.loads(path.with_suffix(".summary.json").read_text(encoding="utf-8"))
    assert s["agent"]["valid_outputs"] == 2 and s["cost_usd_total"] == 0.02 and s["stopped"] is None


def test_budget_stops_run_and_stays_out_of_report(env, monkeypatch):
    args, out, report = env
    monkeypatch.setitem(baselines.METHODS, "fake", _case_result_method(cost=10.0))
    assert run_bench.main([*args, "--budget-usd-total", "5"]) == 5
    s = json.loads(next(out.glob("dev-fake-*.summary.json")).read_text(encoding="utf-8"))
    assert s["stopped"] == "budget" and s["covered"] == 1
    assert "| dev | fake |" not in report.read_text(encoding="utf-8")


def test_budget_reached_on_last_case_is_complete(env, monkeypatch):
    args, out, report = env
    monkeypatch.setitem(baselines.METHODS, "fake", _case_result_method(cost=10.0))
    assert run_bench.main([*args, "--budget-usd-total", "15"]) == 0
    s = json.loads(next(out.glob("dev-fake-*.summary.json")).read_text(encoding="utf-8"))
    assert s["stopped"] is None and "| dev | fake |" in report.read_text(encoding="utf-8")


def test_setup_error_removes_sidecar_too(env, tmp_path):
    def setup_fail(case):
        raise baselines.SetupError("thiếu deps")
    answers = {a["case_id"]: a for a in ANSWERS[:2]}
    out = tmp_path / "o"
    with pytest.raises(baselines.SetupError):
        run_bench.run("dev", "fakeagent", answers=answers, blind=tmp_path / "blind", out=out, fn=setup_fail, raw=True)
    assert not list(out.glob("*.jsonl"))


def test_unique_considers_sidecar(tmp_path):
    (tmp_path / "dev-agent-T.rca.jsonl").write_text("")
    assert run_bench._unique(tmp_path, "dev-agent-T").name == "dev-agent-T-2.jsonl"


def test_plain_list_methods_unchanged(env):
    args, out, _ = env
    assert run_bench.main(args) == 0
    assert not list(out.glob("*.rca.jsonl"))
    assert "agent" not in json.loads(next(out.glob("*.summary.json")).read_text(encoding="utf-8"))


# ---- G3-17: McNemar so baseline + bảng chất lượng agent ----
def _write_run(out, split, method, preds, created, **extra):
    stem = f"{split}-{method}-{created}"
    (out / f"{stem}.jsonl").write_text("".join(json.dumps({"case_id": c, "ranks": r}) + "\n" for c, r in preds.items()))
    (out / f"{stem}.summary.json").write_text(json.dumps({
        "split": split, "method": method, "created": created, "predictions": f"{stem}.jsonl", "limit": None,
        "n": len(preds), "errors": 0, "git": "x", "service": None, "indicator": None, **extra}))


ANS6 = {f"c{i}": {"case_id": f"c{i}", "dataset": "re2-ob", "service": "a", "fault": "cpu"} for i in range(6)}


def test_compare_with_baselines_mcnemar_holm(tmp_path):
    out = tmp_path
    agent_p = {c: ["a"] for c in ANS6}
    _write_run(out, "dev", "baro", {c: ["b"] for c in ANS6}, "20261125T000000")
    _write_run(out, "dev", "mmbaro", {c: ["a"] for c in ANS6}, "20261125T000000")
    _write_run(out, "dev", "baro-rcaeval", {c: ["b"] for c in list(ANS6)[:3]} | {c: ["a"] for c in list(ANS6)[3:]},
               "20261125T000000", git="abc123")
    r = run_bench.compare_with(out, "dev", agent_p, ANS6)
    assert r["vs"]["baro"]["agent_only"] == 6 and r["vs"]["baro"]["p"] == pytest.approx(0.03125)
    assert r["vs"]["mmbaro"]["p"] == 1.0
    assert r["vs"]["baro"]["p_holm"] == pytest.approx(0.09375) and r["vs_missing"] == ["reference-agent"]  # 0.03125 × 3 (Holm, 3 baseline so được)
    assert r["vs"]["baro-rcaeval"]["p"] == pytest.approx(0.25) and r["vs"]["baro-rcaeval"]["baseline_git"] == "abc123"


def test_compare_ignores_limit_runs_and_reports_missing(tmp_path):
    _write_run(tmp_path, "dev", "baro", {"c0": ["a"]}, "20261125T000000", limit=1)
    r = run_bench.compare_with(tmp_path, "dev", {c: ["a"] for c in ANS6}, ANS6)
    assert r["vs"] == {} and r["vs_missing"] == ["baro", "baro-rcaeval", "mmbaro", "reference-agent"]


def test_compare_rejects_baseline_with_other_case_set(tmp_path):
    _write_run(tmp_path, "dev", "baro", {"c0": ["a"], "zz": ["a"]}, "20261125T000000")
    r = run_bench.compare_with(tmp_path, "dev", {c: ["a"] for c in ANS6}, ANS6, against=("baro",))
    assert r["vs"] == {} and r["vs_missing"] == ["baro"]


def test_invalid_output_warning_when_no_valid_agent_output():
    assert "0/30" in run_bench.invalid_output_warning({"agent": {"n": 30, "valid_outputs": 0}})
    assert run_bench.invalid_output_warning({"agent": {"n": 30, "valid_outputs": 1}}) is None
    assert run_bench.invalid_output_warning({}) is None  # baseline: không có khối agent


def test_rca_jsonl_is_gitignored():
    text = (Path(__file__).resolve().parents[1] / ".gitignore").read_text(encoding="utf-8")
    assert "eval/predictions/*.rca.jsonl" in text


def test_compare_rejects_baseline_with_technical_errors(tmp_path):
    """Case lỗi → ranks rỗng → baseline yếu giả → p nhỏ giả cho agent: không so, ghi lý do."""
    _write_run(tmp_path, "dev", "baro", {c: [] for c in ANS6}, "20261125T000000", errors=2)
    r = run_bench.compare_with(tmp_path, "dev", {c: ["a"] for c in ANS6}, ANS6, against=("baro",))
    assert r["vs"] == {} and r["vs_missing"] == ["baro"] and "2 case lỗi" in r["vs_rejected"]["baro"]


def test_report_has_agent_quality_table(tmp_path):
    _write_run(tmp_path, "dev", "agent", {}, "20261125T000000",
               agent={"n": 30, "valid_outputs": 27, "grounding_mean": 0.9, "path_valid_rate": 0.8,
                      "cost_usd": {"total": 0.03, "p50": 0.001, "p90": 0.002},
                      "elapsed_s": {"total": 600, "p50": 18.0, "p90": 40.0}},
               vs={"baro": {"p": 0.01, "p_holm": 0.02}, "baro-rcaeval": {"p": 0.5, "p_holm": 0.5}}, vs_missing=["mmbaro"])
    table = run_bench.render_table(tmp_path)
    assert "### Agent: chất lượng output" in table and "27/30" in table and "0.020" in table
    assert "p vs baro-rcaeval (Holm)" in table and "0.500 (0.500)" in table


def test_compare_survives_missing_baseline_predictions_file(tmp_path):
    _write_run(tmp_path, "dev", "baro", {c: ["b"] for c in ANS6}, "20261125T000000")
    (tmp_path / "dev-baro-20261125T000000.jsonl").unlink()
    r = run_bench.compare_with(tmp_path, "dev", {c: ["a"] for c in ANS6}, ANS6, against=("baro",))
    assert r["vs"] == {} and r["vs_missing"] == ["baro"]


def test_mock_agent_summary_stays_out_of_report(tmp_path):
    _write_run(tmp_path, "dev", "agent", {}, "20261125T000000", config={"model": "mock"},
               agent={"n": 1, "valid_outputs": 0, "grounding_mean": None, "path_valid_rate": None,
                      "cost_usd": {"total": 0, "p50": 0, "p90": 0}, "elapsed_s": {"total": 0, "p50": 0, "p90": 0}})
    assert "| dev | agent |" not in run_bench.render_table(tmp_path)
