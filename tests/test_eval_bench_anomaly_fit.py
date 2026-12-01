"""G4-01: eval/bench/anomaly_fit.py — đo FP / phát hiện của detector trên một case, chọn tham số, chặn tập giữ kín."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import anomaly_fit  # noqa: E402

from src.datasources.base import MetricSeries, Sample  # noqa: E402
from src.evidence.anomaly import AnomalyParams  # noqa: E402

T0 = datetime(2025, 1, 15, 10, 0, tzinfo=UTC)
STEP = 30
INJECT = T0 + timedelta(seconds=STEP * 40)  # 40 bucket (20 phút) trước inject, inject trùng đầu bucket
OFFLINE = dict(baseline_minutes=24 * 60)


def _series(service: str, values: list[float], signal: str = "latency_p99_seconds") -> MetricSeries:
    return MetricSeries(service, signal, [Sample(T0 + timedelta(seconds=STEP * i), v) for i, v in enumerate(values)])


def _base(n: int = 60) -> list[float]:
    return [0.10 if i % 2 else 0.11 for i in range(n)]  # 60 bucket = 20 phút trước + 10 phút sau inject


def _spike_before(values: list[float]) -> list[float]:
    values = list(values)
    values[20] = values[21] = 1.0  # 2 bucket liền, trước inject
    return values


def _step_after(values: list[float]) -> list[float]:
    return [v if i < 40 else 1.0 for i, v in enumerate(values)]


def test_evaluate_case_counts_fp_before_inject():
    series = [_series("svc-a", _spike_before(_base())), _series("svc-b", _base())]
    r = anomaly_fit.evaluate_case(series, INJECT, AnomalyParams(consecutive=2, **OFFLINE))
    assert r.fp_alarms == 1
    assert r.detected is False and r.latency_s is None
    # điểm đánh giá trước inject: bucket 11..39 (≥ 10 điểm baseline, báo xong trước inject) = 29 × 30 s
    assert r.normal_hours == pytest.approx(29 * STEP / 3600)


@pytest.mark.parametrize("k", [2, 3])
def test_evaluate_case_detects_after_inject(k):
    series = [_series("svc-a", _step_after(_base())), _series("svc-b", _base())]
    r = anomaly_fit.evaluate_case(series, INJECT, AnomalyParams(consecutive=k, **OFFLINE), root_service="svc-a")
    assert r.fp_alarms == 0
    assert r.detected is True
    assert abs(r.latency_s - STEP * k) <= STEP
    assert r.alarmed_services == ["svc-a"]
    assert r.root_alarmed is True
    other = anomaly_fit.evaluate_case(series, INJECT, AnomalyParams(consecutive=k, **OFFLINE), root_service="svc-b")
    assert other.detected is True and other.root_alarmed is False


def test_evaluate_case_service_alarmed_before_inject_not_counted():
    series = [_series("svc-a", _step_after(_spike_before(_base()))), _series("svc-b", _base())]
    r = anomaly_fit.evaluate_case(series, INJECT, AnomalyParams(consecutive=2, **OFFLINE), root_service="svc-a")
    assert r.fp_alarms == 1
    assert r.detected is False
    assert r.latency_s is None
    assert r.root_alarmed is False


def test_evaluate_case_ignores_alarm_after_horizon():
    values = [v if i < 55 else 1.0 for i, v in enumerate(_base(70))]  # đổi bậc ở inject + 7,5 phút
    r = anomaly_fit.evaluate_case([_series("svc-a", values)], INJECT, AnomalyParams(**OFFLINE))
    assert r.detected is False and r.fp_alarms == 0


def test_evaluate_case_resamples_1s_series():
    """Chuỗi 1 s / mẫu (như metrics RCAEval) được gom 30 s trước khi trượt detect."""
    n = 60 * STEP
    values = [(0.10 if (i // STEP) % 2 else 0.11) if i < 40 * STEP else 1.0 for i in range(n)]
    s = MetricSeries("svc-a", "latency_p99_seconds", [Sample(T0 + timedelta(seconds=i), v) for i, v in enumerate(values)])
    r = anomaly_fit.evaluate_case([s], INJECT, AnomalyParams(**OFFLINE), root_service="svc-a")
    assert r.detected is True and abs(r.latency_s - 2 * STEP) <= STEP


def test_evaluate_case_freezes_baseline_while_firing():
    """Lệch bậc kéo dài trước inject (rồi lệch thêm) = 1 báo động: như live, baseline đóng băng ở `first_seen` khi
    đang firing, không nuốt dần các bucket bất thường rồi hết firing / firing lại (mỗi lần là thêm 1 FP)."""
    values = [0.10 if i % 2 else 0.11 for i in range(12)] + [1.0] * 22 + [2.0] * 6 + _base(20)
    r = anomaly_fit.evaluate_case([_series("svc-a", values)], INJECT, AnomalyParams(consecutive=2, **OFFLINE))
    assert r.fp_alarms == 1


@pytest.mark.parametrize("split", ["test", "generalization"])
def test_cli_refuses_test_split(split):
    with pytest.raises(SystemExit) as exc:
        anomaly_fit.main(["--split", split])
    assert exc.value.code == 2


def _agg(z, k, fp, det, lat):
    return {"params": {"z_threshold": z, "consecutive": k}, "fp_per_hour": fp, "detection_rate": det,
            "latency_median_s": lat}


def test_rank_train_puts_fp_ok_first_then_detection_then_latency():
    rows = [_agg(3, 2, 0.5, 1.0, 30), _agg(4, 2, 0.1, 0.6, 90), _agg(5, 2, 0.0, 0.6, 60), _agg(6, 3, 0.0, 0.4, 30)]
    ranked = anomaly_fit.rank_train(rows)
    assert [(r["params"]["z_threshold"]) for r in ranked] == [5, 4, 6, 3]
    assert anomaly_fit.top_configs(ranked) == [
        {"z_threshold": 5, "consecutive": 2}, {"z_threshold": 4, "consecutive": 2}, {"z_threshold": 6, "consecutive": 3}]


def test_rank_train_without_fp_ok_prefers_lowest_fp():
    ranked = anomaly_fit.rank_train([_agg(3, 2, 0.9, 1.0, 30), _agg(6, 2, 0.3, 0.2, 30), _agg(5, 2, 0.5, 0.5, 30)])
    assert [r["params"]["z_threshold"] for r in ranked] == [6, 5, 3]


def test_select_dev_highest_detection_ties_lower_fp_then_higher_z():
    rows = [_agg(3, 2, 0.1, 0.8, 30), _agg(4, 2, 0.05, 0.8, 30), _agg(5, 2, 0.05, 0.8, 60), _agg(6, 2, 0.0, 0.5, 30)]
    choice = anomaly_fit.select_dev(rows)
    assert choice["params"] == {"z_threshold": 5, "consecutive": 2}
    assert choice["risk"] is None


def test_select_dev_without_fp_ok_picks_lowest_fp_with_risk():
    choice = anomaly_fit.select_dev([_agg(3, 2, 0.9, 1.0, 30), _agg(6, 2, 0.3, 0.2, 30)])
    assert choice["params"] == {"z_threshold": 6, "consecutive": 2}
    assert choice["risk"]


def test_aggregate_fp_per_hour_detection_and_latency():
    cr = anomaly_fit.CaseResult
    results = [cr(1, 0.5, True, 30.0, ["a"], True), cr(0, 0.5, False, None, [], False),
               cr(1, 1.0, True, 90.0, ["b"], False)]
    agg = anomaly_fit.aggregate(results)
    assert agg["n"] == 3
    assert agg["fp_per_hour"] == pytest.approx(1.0)
    assert agg["detection_rate"] == pytest.approx(2 / 3)
    assert agg["latency_median_s"] == pytest.approx(60.0)
    assert agg["root_alarm_rate"] == pytest.approx(1 / 3)


def test_update_report_replaces_block_and_keeps_outside(tmp_path):
    report = tmp_path / "report.md"
    before, after = "# R\n\n<!-- bench:start -->\nx\n<!-- bench:end -->\n\n", "\n\n---\nđuôi giữ nguyên\n"
    report.write_text(before + f"{anomaly_fit.START}\ncũ\n{anomaly_fit.END}" + after, encoding="utf-8", newline="\n")
    anomaly_fit.update_report(report, "bảng mới")
    text = report.read_text(encoding="utf-8")
    assert text == before + f"{anomaly_fit.START}\nbảng mới\n{anomaly_fit.END}" + after


def test_update_report_appends_block_when_missing(tmp_path):
    report = tmp_path / "report.md"
    report.write_text("# R\nphần cũ\n", encoding="utf-8", newline="\n")
    anomaly_fit.update_report(report, "bảng")
    assert report.read_text(encoding="utf-8") == f"# R\nphần cũ\n\n{anomaly_fit.START}\nbảng\n{anomaly_fit.END}\n"


def test_render_table_states_offline_fp_is_reference_only():
    result = {"split": "train", "git": "abc", "created": "20261201T000000", "limit": None,
              "configs": [{**_agg(4, 2, 0.1, 0.8, 60), "n": 2, "normal_hours": 1.0, "root_alarm_rate": 0.5,
                           "by_dataset": {}, "by_signal": {}}],
              "top3": [{"z_threshold": 4, "consecutive": 2}]}
    table = anomaly_fit.render_table({"train": result})
    assert "FP offline chỉ để tham khảo" in table and "CP5b" in table
    assert "| train | 4 | 2 | 0 |" in table  # cấu hình cũ không có rel_floor → 0


def test_grid_is_z_by_k_by_rel_floor():
    g = anomaly_fit.grid()
    assert len(g) == 36
    assert {c["z_threshold"] for c in g} == {4.0, 6.0, 8.0, 10.0}
    assert {c["consecutive"] for c in g} == {2, 3, 4}
    assert {c["rel_floor"] for c in g} == {0.0, 0.1, 0.2}
    assert len({(c["z_threshold"], c["consecutive"], c["rel_floor"]) for c in g}) == 36


def test_params_threads_rel_floor():
    p = anomaly_fit._params({"z_threshold": 6, "consecutive": 3, "rel_floor": 0.2})
    assert p == AnomalyParams(z_threshold=6.0, consecutive=3, rel_floor=0.2, **OFFLINE)
    assert anomaly_fit._params({"z_threshold": 6, "consecutive": 3}).rel_floor == 0.0  # cấu hình cũ


def test_load_configs_rel_floor_round_trip_and_old_default(tmp_path):
    new = tmp_path / "train.json"
    new.write_text(json.dumps({"top3": [{"z_threshold": 8, "consecutive": 2, "rel_floor": 0.1}]}), encoding="utf-8")
    assert anomaly_fit.load_configs(new) == [{"z_threshold": 8.0, "consecutive": 2, "rel_floor": 0.1}]
    old = tmp_path / "old.json"
    old.write_text(json.dumps([{"z_threshold": 4, "consecutive": 2}]), encoding="utf-8")
    assert anomaly_fit.load_configs(old) == [{"z_threshold": 4.0, "consecutive": 2, "rel_floor": 0.0}]


def _aggr(z, k, r, fp, det, lat):
    row = _agg(z, k, fp, det, lat)
    row["params"]["rel_floor"] = r
    return row


def test_rank_and_select_tie_break_prefers_larger_rel_floor_last():
    rows = [_aggr(6, 2, 0.0, 0.0, 0.5, 30), _aggr(6, 2, 0.2, 0.0, 0.5, 30), _aggr(6, 2, 0.1, 0.0, 0.5, 30)]
    assert [r["params"]["rel_floor"] for r in anomaly_fit.rank_train(rows)] == [0.2, 0.1, 0.0]
    assert anomaly_fit.select_dev(rows)["params"]["rel_floor"] == 0.2
    bad = [_aggr(6, 2, 0.0, 1.0, 0.5, 30), _aggr(6, 2, 0.2, 1.0, 0.5, 30)]
    assert anomaly_fit.select_dev(bad)["params"]["rel_floor"] == 0.2
    # rel_floor chỉ phá hòa: z cao hơn vẫn thắng trước
    rows = [_aggr(8, 2, 0.0, 0.0, 0.5, 30), _aggr(6, 2, 0.2, 0.0, 0.5, 30)]
    assert anomaly_fit.rank_train(rows)[0]["params"]["z_threshold"] == 8
    assert anomaly_fit.select_dev(rows)["params"]["z_threshold"] == 8


def test_render_table_shows_rel_floor_in_rows_top3_and_selected():
    cfg = {**_aggr(8, 3, 0.2, 0.1, 0.8, 60), "n": 2, "normal_hours": 1.0, "root_alarm_rate": 0.5,
           "by_dataset": {}, "by_signal": {}}
    train = {"git": "abc", "configs": [cfg], "top3": [{"z_threshold": 8, "consecutive": 3, "rel_floor": 0.2}]}
    dev = {"git": "abc", "configs": [cfg],
           "selected": {"params": {"z_threshold": 8, "consecutive": 3, "rel_floor": 0.2}, "risk": None}}
    table = anomaly_fit.render_table({"train": train, "dev": dev})
    assert "| train | 8 | 3 | 0.2 |" in table and "| dev | 8 | 3 | 0.2 |" in table
    assert "z = 8, k = 3, rel_floor = 0.2" in table
    assert "Chọn trên Dev: z = 8, k = 3, rel_floor = 0.2" in table


def _write_case(blind: Path, case_id: str, inject_s: int) -> None:
    case = blind / "re1-ob" / "cases" / case_id
    case.mkdir(parents=True)
    (case / "task.json").write_text(json.dumps({"case_id": case_id, "dataset": "re1-ob", "alert_time": inject_s}))
    rows = ["time,carts_latency-90,orders_latency-90,carts_cpu"]
    for i in range(-20 * 60, 10 * 60):
        bucket = (i // STEP) % 2
        carts = 1.0 if i >= 0 else 0.10 + 0.01 * bucket
        rows.append(f"{inject_s + i},{carts},{0.20 + 0.01 * bucket},5")
    (case / "metrics.csv").write_text("\n".join(rows) + "\n")


def test_cli_train_then_dev_end_to_end(tmp_path, capsys):
    blind, answers = tmp_path / "blind", tmp_path / "answers"
    inject_s = int(INJECT.timestamp())
    ids = ["re1-ob-0001", "re1-ob-0002"]
    for cid in ids:
        _write_case(blind, cid, inject_s)
    answers.mkdir()
    (answers / "re1-ob.jsonl").write_text("".join(
        json.dumps({"case_id": c, "dataset": "re1-ob", "service": "carts", "fault": "delay", "repetition": 1}) + "\n"
        for c in ids))
    split_file = tmp_path / "rcaeval.json"
    split_file.write_text(json.dumps({"splits": {"train": [ids[0]], "dev": [ids[1]], "test": [], "generalization": []}}))
    out, report = tmp_path / "res", tmp_path / "report.md"
    report.write_text("# R\n", encoding="utf-8")
    common = ["--splits", str(split_file), "--answers", str(answers), "--blind", str(blind), "--out", str(out),
              "--report", str(report)]

    assert anomaly_fit.main(["--split", "train", *common]) == 0
    (train_file,) = out.glob("anomaly-fit-train-*.json")
    train = json.loads(train_file.read_text(encoding="utf-8"))
    assert len(train["configs"]) == 36 and len(train["top3"]) == 3
    assert all("rel_floor" in c for c in train["top3"])
    assert train["probe"]["re1-ob-0001"]["signals"] == ["latency_p99_seconds"]
    assert train["probe"]["re1-ob-0001"]["pre_inject_minutes"] == pytest.approx(20.0, abs=0.1)
    assert all(c["detection_rate"] == 1.0 for c in train["configs"])
    printed = capsys.readouterr().out
    assert "trước inject" in printed and "latency" in printed and "rel_floor = 0.2" in printed

    assert anomaly_fit.main(["--split", "dev", *common, "--configs", str(train_file)]) == 0
    (dev_file,) = out.glob("anomaly-fit-dev-*.json")
    dev = json.loads(dev_file.read_text(encoding="utf-8"))
    assert len(dev["configs"]) == 3 and dev["selected"]["params"] in train["top3"]
    assert [c["params"] for c in dev["configs"]] == train["top3"]  # rel_floor đi qua --configs
    text = report.read_text(encoding="utf-8")
    assert text.startswith("# R\n") and anomaly_fit.START in text and "| dev |" in text

    # không ghi đè: chạy lại cùng giây vẫn ra file mới
    assert anomaly_fit.main(["--split", "train", "--limit", "1", *common]) == 0
    assert len(list(out.glob("anomaly-fit-train-*.json"))) == 2


def test_run_counts_alarm_in_last_bucket_before_horizon(tmp_path):
    """Bucket 30 s cuối kết thúc ≤ inject + horizon vẫn được tính: nạp dư một bước sau horizon để `resample` không bỏ
    nó vì cụt. Ở đây bucket trace 20 s (metrics 20 s / mẫu), bucket 30 s neo ở đầu cửa sổ (inject − 1239 s): bucket
    [inject + 261, inject + 291) chỉ đủ dữ liệu khi nạp quá inject + 5 phút."""
    blind, inject_s = tmp_path / "blind", int(INJECT.timestamp())
    case = blind / "re2-ob" / "cases" / "re2-ob-0001"
    case.mkdir(parents=True)
    (case / "task.json").write_text(json.dumps({"case_id": "re2-ob-0001", "dataset": "re2-ob", "alert_time": inject_s}))
    start = inject_s - 1239
    (case / "metrics.csv").write_text("time,carts_latency-90\n" + "".join(
        f"{t},0.1\n" for t in range(start, inject_s + 600, 20)))
    (case / "traces.csv").write_text("time,traceID,spanID,serviceName,statusCode\n" + "".join(
        f"{t},t{t},s{t},carts,{500 if t >= inject_s + 261 else 200}\n" for t in range(start, inject_s + 600, 5)))
    answers = {"re2-ob-0001": {"case_id": "re2-ob-0001", "dataset": "re2-ob", "service": "carts"}}
    path = anomaly_fit.run("train", [{"z_threshold": 4.0, "consecutive": 1}], answers=answers, blind=blind,
                           out=tmp_path / "res")
    res = json.loads(path.read_text(encoding="utf-8"))
    assert res["errors"] == {}
    case_r = res["configs"][0]["cases"]["re2-ob-0001"]
    assert case_r["detected"] is True and case_r["latency_s"] == pytest.approx(291)


def test_cli_all_cases_error_exits_nonzero_without_top3_or_report(tmp_path, capsys):
    """Mọi case lỗi: không có top3, không thay khối report, Dev sau đó không dùng kết quả rỗng này."""
    blind, answers = tmp_path / "blind", tmp_path / "answers"  # blind rỗng: mọi case lỗi khi nạp
    ids = ["re1-ob-0001", "re1-ob-0002"]
    answers.mkdir()
    (answers / "re1-ob.jsonl").write_text("".join(
        json.dumps({"case_id": c, "dataset": "re1-ob", "service": "carts", "fault": "delay", "repetition": 1}) + "\n"
        for c in ids))
    split_file = tmp_path / "rcaeval.json"
    split_file.write_text(json.dumps({"splits": {"train": [ids[0]], "dev": [ids[1]], "test": [], "generalization": []}}))
    out, report = tmp_path / "res", tmp_path / "report.md"
    report.write_text("# R\n", encoding="utf-8")
    common = ["--splits", str(split_file), "--answers", str(answers), "--blind", str(blind), "--out", str(out),
              "--report", str(report)]

    assert anomaly_fit.main(["--split", "train", *common]) != 0
    assert "không case nào chạy được" in capsys.readouterr().err
    assert report.read_text(encoding="utf-8") == "# R\n"
    for f in out.glob("anomaly-fit-train-*.json"):
        assert "top3" not in json.loads(f.read_text(encoding="utf-8"))
    assert "train" not in anomaly_fit.latest_results(out)
    with pytest.raises(SystemExit) as exc:
        anomaly_fit.main(["--split", "dev", *common])
    assert exc.value.code == 2
