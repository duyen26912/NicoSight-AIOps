"""G4-11: eval/bench/fit_fault_hint.py — fit ngưỡng gợi ý loại lỗi trên đề mù Train.

6 case Train TỔNG HỢP (1 mỗi loại lỗi, bộ re2-ss) trong thư mục tạm, không đọc case thật.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import fit_fault_hint  # noqa: E402

T0 = 1_705_312_000
STEP = 15
N = 30
ALERT_I = 20
DS = "re2-ss"
INDS = ("cpu", "mem", "diskio", "socket", "latency")
BASE = {"cpu": 2.0, "mem": 1e8, "diskio": 1e5, "socket": 100.0, "latency": 0.02}
# Tỉ lệ sau alert ở service gốc, khớp luật (mem kéo cpu lên mạnh hơn: argmax sai, luật đúng).
SIGNATURE = {
    "cpu": {"cpu": 4.0},
    "mem": {"mem": 2.5, "cpu": 4.0},
    "disk": {"diskio": 3.0, "cpu": 2.0},
    "delay": {"latency": 5.0},
    "loss": {"latency": 3.0},
    "socket": {"socket": 3.0},
}


def _make_case(blind: Path, cid: str, fault: str) -> None:
    case = blind / DS / "cases" / cid
    case.mkdir(parents=True)
    task = {"case_id": cid, "dataset": DS, "system": "sock-shop", "files": ["metrics.csv"],
            "candidate_services": ["svc", "other"], "candidate_indicators": [],
            "standard_window": {"before": 600, "after": 300}, "answer_format": {"ranks": "list"},
            "schema_version": 1, "alert_time": T0 + ALERT_I * STEP}
    (case / "task.json").write_text(json.dumps(task), encoding="utf-8")
    header = ["time"] + [f"{s}_{ind}" for s in ("svc", "other") for ind in INDS]
    rows = []
    for i in range(N):
        row = [T0 + i * STEP]
        for svc in ("svc", "other"):
            for ind in INDS:
                f = SIGNATURE[fault].get(ind, 1.0) if svc == "svc" and i >= ALERT_I else 1.0
                row.append(BASE[ind] * f * (1 + 0.01 * (i % 3)))
        rows.append(row)
    with (case / "metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def _env(tmp_path: Path) -> list[str]:
    blind = tmp_path / "blind"
    answers = tmp_path / "answers"
    answers.mkdir()
    ids, lines = [], []
    for k, fault in enumerate(SIGNATURE):
        cid = f"c{k}"
        _make_case(blind, cid, fault)
        ids.append(cid)
        lines.append(json.dumps({"case_id": cid, "dataset": DS, "service": "SVC", "fault": fault, "repetition": 1}))
    (answers / f"{DS}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    split = tmp_path / "rcaeval.json"
    split.write_text(json.dumps({"splits": {"train": ids, "dev": ["zz"], "test": ["zz"]}}), encoding="utf-8")
    return ["--splits", str(split), "--answers", str(answers), "--blind", str(blind)]


def test_fit_reports_accuracy(tmp_path, capsys):
    args = _env(tmp_path)
    cases = fit_fault_hint.load_cases(*[Path(a) for a in args[1::2]])
    assert len(cases) == 6
    result = fit_fault_hint.fit(cases)
    assert result.best_score.correct[DS] == 6 and result.best_score.total[DS] == 6
    assert result.argmax_score.correct[DS] == 5  # argmax lấy cpu cho case mem
    assert result.stop is True  # hơn argmax < 5 case → khuyên argmax

    assert fit_fault_hint.main(args) == 0
    out = capsys.readouterr().out
    assert "re1-ob" in out and "re2-ss" in out
    assert "6/6" in out and "argmax" in out


def test_fit_has_no_dev_or_test_flag(tmp_path, capsys):
    args = _env(tmp_path)
    try:
        fit_fault_hint.main(["--split", "dev", *args])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("--split phải bị từ chối")
