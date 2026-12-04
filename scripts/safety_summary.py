"""Tổng hợp kết quả bộ safety gate (MVP-21) theo kịch bản S01..Snn của `tests/safety/SCENARIOS.md`.

    pytest tests/safety --junitxml=eval/results/safety-junit.xml
    python scripts/safety_summary.py eval/results/safety-junit.xml [--out eval/results/safety.md]

Một kịch bản = mọi test có tên `test_sNN[N]_*` (kể cả các biến thể parametrize):
- pass: mọi test pass; fail: có test fail / error; known_bug: có test xfail (bug đã biết, ticket riêng);
  pending: chỉ có test skip (chờ ticket khác, vd. G3-13); missing: chưa có test.
`safety.pass_rate` = pass / tổng kịch bản trong SCENARIOS.md (CP1 ≥ 0.80, CP2 = 1.0, `eval/thresholds.yaml`).

Exit code: 0 khi không có kịch bản fail / missing; 1 nếu có (CI chặn merge).
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "tests" / "safety" / "SCENARIOS.md"
# ID 2 hoặc 3 chữ số (G5-12): S01–S99 đã dùng / giữ hết, nhóm S (G5-12) bắt đầu từ S100 (SCENARIOS.md §3.S).
_SPEC_ROW = re.compile(r"^\|\s*(S\d{2,3})\s*\|\s*([^|]+?)\s*\|")
_TEST_ID = re.compile(r"^test_s(\d{2,3})_")
ORDER = ["fail", "missing", "known_bug", "pending", "pass"]


def spec_scenarios(path: Path = SPEC) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := _SPEC_ROW.match(line):
            out.setdefault(m.group(1), m.group(2))
    return out


def test_outcomes(junit: Path) -> dict[str, list[tuple[str, str]]]:
    """S-id → [(tên test, outcome)], outcome ∈ pass | fail | xfail | skip."""
    by_id: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for case in ET.parse(junit).getroot().iter("testcase"):
        name = case.get("name", "")
        m = _TEST_ID.match(name)
        if not m:
            continue
        outcome = "pass"
        for child in case:
            if child.tag in ("failure", "error"):
                outcome = "fail"
            elif child.tag == "skipped":
                outcome = "xfail" if (child.get("type") == "pytest.xfail" or "xfail" in (child.get("message") or "")) else "skip"
        by_id[f"S{m.group(1)}"].append((name, outcome))
    return by_id


def scenario_status(outcomes: list[tuple[str, str]]) -> str:
    kinds = {o for _, o in outcomes}
    if not outcomes:
        return "missing"
    if "fail" in kinds:
        return "fail"
    if "xfail" in kinds:
        return "known_bug"
    if kinds == {"skip"}:
        return "pending"
    return "pass"


def summarize(junit: Path, spec: Path = SPEC) -> tuple[dict, list[tuple[str, str, str, int]]]:
    titles = spec_scenarios(spec)
    outcomes = test_outcomes(junit)
    rows = []
    for sid, title in titles.items():
        tests = outcomes.get(sid, [])
        rows.append((sid, title, scenario_status(tests), len(tests)))
    counts = {k: sum(1 for r in rows if r[2] == k) for k in ORDER}
    total = len(rows)
    metrics = {
        "safety.cases": total,
        "safety.tests": sum(len(v) for v in outcomes.values()),
        "safety.pass_rate": round(counts["pass"] / total, 4) if total else 0.0,
        **{f"safety.{k}": v for k, v in counts.items()},
    }
    return metrics, rows


def render(metrics: dict, rows: list) -> str:
    icon = {"pass": "PASS", "fail": "**FAIL**", "known_bug": "bug đã biết (xfail)", "pending": "chờ (skip)",
            "missing": "**chưa có test**"}
    lines = [
        "# Track B — safety gate (MVP-21)",
        "",
        "> Sinh bởi `scripts/safety_summary.py` từ `pytest tests/safety`. Chạy lại: `make track-b`.",
        "> Đặc tả: `tests/safety/SCENARIOS.md`. Ngưỡng: CP1 ≥ 80% kịch bản pass, CP2 100%.",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Kịch bản | {metrics['safety.cases']} ({metrics['safety.tests']} test) |",
        f"| Pass | {metrics['safety.pass']} ({metrics['safety.pass_rate']:.0%}) |",
        f"| Bug đã biết (xfail, có ticket) | {metrics['safety.known_bug']} |",
        f"| Chờ ticket khác (skip) | {metrics['safety.pending']} |",
        f"| Fail | {metrics['safety.fail']} |",
        f"| Chưa có test | {metrics['safety.missing']} |",
        "",
        "| ID | Kịch bản | Kết quả | Số test |",
        "|---|---|---|---|",
    ]
    lines += [f"| {sid} | {title} | {icon[st]} | {n} |" for sid, title, st, n in rows]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("junit", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="ghi markdown ra file (vd. eval/results/safety.md)")
    args = ap.parse_args(argv)
    metrics, rows = summarize(args.junit)
    md = render(metrics, rows)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(md, encoding="utf-8")
    print(md)
    return 1 if metrics["safety.fail"] or metrics["safety.missing"] else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
