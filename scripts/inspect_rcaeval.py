"""Kiểm cấu trúc RCAEval sau khi tải (G3-11). Chạy trước make_splits.py.

    python scripts/inspect_rcaeval.py [--staging data/rcaeval/_staging]

In số case từng bộ, khóa của answers.jsonl, header các file telemetry ở một case RE2-OB, khoảng giá trị
cột latency, và kiểm lưới RE2 (5 service × 6 lỗi × 3 lần lặp, rủi ro PRD §10.3). Exit 1 nếu lưới RE2-OB
hoặc số case lệch PRD: khi đó dừng, báo nhóm sửa PRD trước khi commit file chia tập.

`normalize_answer` là adapter DUY NHẤT cho định dạng answers.jsonl của `rcaeval-agent export` (docs
RCAEval chưa mô tả định dạng này); blind_export.py và make_splits.py dùng lại.
Chỉ dùng stdlib.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

EXPECTED_CASES = {"re1-ob": 125, "re2-ob": 90, "re2-ss": 90, "re2-tt": 90, "re3-ob": 30}
RE2_FAULTS = ("cpu", "mem", "disk", "delay", "loss", "socket")
RE2_SERVICES = 5
RE2_REPS = (1, 2, 3)

_SERVICE_KEYS = ("root_cause_service", "service", "root_cause")
_FAULT_KEYS = ("fault", "fault_type")
_REP_KEYS = ("repetition", "rep", "instance")
_PATH_KEYS = ("source", "source_dir", "original", "original_case", "path", "case")
# <service>_<fault>/<rep> ở cuối đường dẫn gốc, vd. data/RE2/RE2-OB/checkoutservice_cpu/1
_PATH_RE = re.compile(r"([A-Za-z0-9-]+)_([A-Za-z0-9]+)[/\\](\d+)[/\\]?$")


def _first(row: dict, keys: tuple[str, ...]):
    for k in keys:
        if row.get(k) not in (None, ""):
            return row[k]
    return None


def normalize_answer(row: dict) -> dict:
    """Một dòng answers.jsonl → {case_id, dataset, service, fault, repetition}. Không nhận ra → KeyError."""
    case_id = row.get("case_id")
    service, fault, rep = _first(row, _SERVICE_KEYS), _first(row, _FAULT_KEYS), _first(row, _REP_KEYS)
    if service is None or fault is None or rep is None:
        for k in _PATH_KEYS:
            m = _PATH_RE.search(str(row.get(k) or ""))
            if m:
                service, fault, rep = service or m[1], fault or m[2], rep or m[3]
                break
    if not case_id or service is None or fault is None or rep is None:
        raise KeyError(f"không nhận ra định dạng answers.jsonl; các khóa có: {sorted(row)}")
    dataset = row.get("dataset") or re.sub(r"-\d+$", "", case_id)
    service, fault = str(service), str(fault).lower()
    if service.lower().endswith(f"_{fault}"):  # vd. root_cause = "cartservice_cpu"
        service = service[: -len(fault) - 1]
    return {"case_id": case_id, "dataset": str(dataset).lower(), "service": service, "fault": fault,
            "repetition": int(rep)}


def check_re2_grid(rows: list[dict]) -> list[str]:
    """Kiểm một bộ RE2 có đúng 5 service × 6 lỗi × 3 lần lặp (90 case). Trả danh sách vấn đề, rỗng = đúng."""
    problems: list[str] = []
    services = sorted({r["service"] for r in rows})
    if len(services) != RE2_SERVICES:
        problems.append(f"có {len(services)} service, cần {RE2_SERVICES}: {services}")
    faults = sorted({r["fault"] for r in rows})
    if set(faults) != set(RE2_FAULTS):
        problems.append(f"fault {faults}, cần {sorted(RE2_FAULTS)}")
    seen = Counter((r["service"], r["fault"], int(r["repetition"])) for r in rows)
    for s in services:
        for f in RE2_FAULTS:
            for rep in RE2_REPS:
                if seen[(s, f, rep)] == 0:
                    problems.append(f"thiếu ({s}, {f}, lần {rep})")
    for key, n in seen.items():
        if n > 1:
            problems.append(f"trùng {key} × {n}")
        if key[2] not in RE2_REPS:
            problems.append(f"lần lặp ngoài dự kiến: {key}")
    if len(rows) != len(RE2_FAULTS) * RE2_SERVICES * len(RE2_REPS):
        problems.append(f"có {len(rows)} case, cần 90")
    return problems


def load_answers(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _header(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as f:
        return next(csv.reader(f), [])


def _latency_summary(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols = [c for c in reader.fieldnames or [] if "latency" in c]
        vals: list[float] = []
        for row in reader:
            for c in cols:
                try:
                    vals.append(float(row[c]))
                except (TypeError, ValueError):
                    pass
    if not vals:
        return "không có cột latency"
    return f"{len(cols)} cột, min={min(vals):.4g} median={statistics.median(vals):.4g} max={max(vals):.4g}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--staging", type=Path, default=Path("data/rcaeval/_staging"))
    args = ap.parse_args(argv)
    ok = True
    for ds, expected in EXPECTED_CASES.items():
        ans_path = args.staging / f"{ds}.answers.jsonl"
        cases_dir = args.staging / ds / "cases"
        n_cases = len([p for p in cases_dir.iterdir() if p.is_dir()]) if cases_dir.is_dir() else 0
        flag = "OK" if n_cases == expected else "LỆCH"
        ok &= n_cases == expected
        print(f"[{flag}] {ds}: {n_cases} case (cần {expected})")
        if not ans_path.exists():
            print(f"  thiếu {ans_path}")
            ok = False
            continue
        raw = load_answers(ans_path)
        if raw:
            print(f"  khóa answers.jsonl: {sorted(raw[0])}")
        try:
            rows = [normalize_answer(r) for r in raw]
        except KeyError as e:
            print(f"  {e}  → sửa normalize_answer()")
            ok = False
            continue
        print(f"  fault: {dict(Counter(r['fault'] for r in rows))}")
        ordered = [(r["service"], r["fault"], r["repetition"]) for r in sorted(rows, key=lambda r: r["case_id"])]
        if len(ordered) > 3 and ordered == sorted(ordered):
            print("  CẢNH BÁO: id case tăng theo (service, fault, lần lặp) → thứ tự id lộ đáp án, cần xáo id")
            ok = False
        if ds.startswith("re2-"):
            problems = check_re2_grid(rows)
            print(f"  lưới RE2: {'đúng 5×6×3' if not problems else problems}")
            ok &= ds != "re2-ob" or not problems
        if ds == "re2-ob" and n_cases:
            case = sorted(p for p in cases_dir.iterdir() if p.is_dir())[0]
            print(f"  ví dụ case {case.name}: {sorted(p.name for p in case.iterdir())}")
            for name in ("metrics.csv", "logs.csv", "traces.csv", "tracets_err.csv"):
                p = case / name
                if p.exists():
                    h = _header(p)
                    print(f"  {name}: {len(h)} cột, đầu: {h[:12]}")
            task = case / "task.json"
            if task.exists():
                print(f"  task.json khóa: {sorted(json.loads(task.read_text(encoding='utf-8')))}")
            if (case / "metrics.csv").exists():
                print(f"  latency: {_latency_summary(case / 'metrics.csv')}")
    print("KẾT QUẢ:", "đúng PRD" if ok else "LỆCH PRD — dừng, báo nhóm trước khi chạy make_splits.py")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
