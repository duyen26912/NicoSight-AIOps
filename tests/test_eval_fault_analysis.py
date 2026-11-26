"""G4-11: eval/bench/fault_analysis.py — phân tích case sai loại lỗi (dựng lại evidence như agent bench, không LLM).

Case đề mù TỔNG HỢP trong thư mục tạm, không đọc case thật.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import fault_analysis  # noqa: E402

T0 = 1_705_312_000
STEP = 15
N = 30
ALERT_I = 20  # 20 điểm nền (≥ MIN_NORMAL) trước alert_time
CASE = "x"


def _make_case(tmp_path: Path) -> Path:
    """`tmp/blind/re2-ob/cases/x/`: svc (CPU tăng ×5 từ alert_time) gọi chung hệ với other (bình thường)."""
    case = tmp_path / "blind" / "re2-ob" / "cases" / CASE
    case.mkdir(parents=True)
    task = {"case_id": CASE, "dataset": "re2-ob", "system": "online-boutique", "files": ["metrics.csv"],
            "candidate_services": ["svc", "other"], "candidate_indicators": ["svc_cpu", "other_cpu"],
            "standard_window": {"before": 600, "after": 300}, "answer_format": {"ranks": "list"},
            "schema_version": 1, "alert_time": T0 + ALERT_I * STEP}
    (case / "task.json").write_text(json.dumps(task), encoding="utf-8")
    header = ["time", "svc_cpu", "svc_mem", "svc_latency", "other_cpu", "other_mem", "other_latency"]
    rows = []
    for i in range(N):
        jitter = 0.01 * (i % 3)
        cpu = (5.0 if i >= ALERT_I else 1.0) + jitter
        rows.append([T0 + i * STEP, cpu, 1e8 + 1000 * (i % 5), 0.01 + 0.001 * (i % 2),
                     1.0 + jitter, 2e8 + 1000 * (i % 5), 0.02 + 0.001 * (i % 2)])
    with (case / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return case


def test_analyze_case_reports_missing_cpu(tmp_path):
    case = _make_case(tmp_path)
    row = fault_analysis.analyze_case(case, {"case_id": CASE, "service": "svc", "fault": "cpu"}, ["svc_mem"])
    assert row["case_id"] == CASE and row["fault"] == "cpu" and row["target_indicator"] == "cpu"
    assert row["predicted_fault"] == "mem"
    assert row["root_in_top5"] is True
    assert row["baro_best_signal"] == "cpu"
    assert row["root_devs"]["cpu"] > 10
    # Lỗi hiện tại (Task 2 sửa): replay gọi tín hiệu là `cpu`, collect chỉ biết `cpu_cores` → evidence thiếu CPU.
    assert "memory_bytes" in row["ledger_signals"] and "cpu" not in row["ledger_signals"]


def test_delay_fault_targets_latency_indicator(tmp_path, capsys):
    # Agent ghi delay / loss thành `<svc>_latency` (metrics.indicator_for), nên "đúng fault" so với indicator đích.
    case = _make_case(tmp_path)
    answer = {"case_id": CASE, "dataset": "re2-ob", "service": "SVC", "fault": "delay"}
    row = fault_analysis.analyze_case(case, answer, ["svc_latency", "other_cpu"])
    assert row["predicted_fault"] == "latency" and row["target_indicator"] == "latency"
    assert row["root_in_top5"] is True  # so tên đã chuẩn hóa (chữ thường, bỏ -db) như chấm AC@k
    assert row["baro_best_signal"] == "cpu" and "memory_bytes" in row["ledger_signals"] and row["root_devs"]["cpu"] > 10
    cells = [c.strip() for c in fault_analysis._row(row).strip("|").split("|")]
    assert cells[:5] == [CASE, "delay", "latency", "latency", "có"]


def test_predicted_fault_parsing():
    assert fault_analysis.predicted_fault([]) is None
    assert fault_analysis.predicted_fault(["svc"]) is None
    assert fault_analysis.predicted_fault(["svc_cpu", "other_mem"]) == "cpu"
    assert fault_analysis.predicted_fault(["svc_latency_p99"]) == "latency_p99"


def _env(tmp_path: Path) -> list[str]:
    _make_case(tmp_path)
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "re2-ob.jsonl").write_text(json.dumps({"case_id": CASE, "dataset": "re2-ob", "service": "svc",
                                                      "fault": "cpu", "repetition": 1}) + "\n", encoding="utf-8")
    split = tmp_path / "rcaeval.json"
    split.write_text(json.dumps({"splits": {"dev": [CASE], "test": [CASE]}}), encoding="utf-8")
    pred = tmp_path / "pred.jsonl"
    pred.write_text(json.dumps({"case_id": CASE, "ranks": ["svc_mem", "other_cpu"]}) + "\n", encoding="utf-8")
    return ["--pred", str(pred), "--splits", str(split), "--answers", str(answers), "--blind",
            str(tmp_path / "blind")]


def test_cli_prints_markdown_table(tmp_path, capsys):
    assert fault_analysis.main(["--split", "dev", *_env(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "| case_id | fault | indicator đích | predicted_fault | đúng fault |" in out
    line = next(ln for ln in out.splitlines() if ln.startswith(f"| {CASE} |"))
    cells = [c.strip() for c in line.strip("|").split("|")]
    assert cells[:7] == [CASE, "cpu", "cpu", "mem", "không", "có", "cpu"]
    assert cells[8].startswith("cpu=")


def test_cli_refuses_test_split(tmp_path, capsys):
    assert fault_analysis.main(["--split", "test", *_env(tmp_path)]) == 2
    assert "test" in capsys.readouterr().err
