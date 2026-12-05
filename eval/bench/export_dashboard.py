"""G5-45: xuất số benchmark RCAEval cho trang "Đánh giá" của dashboard → `eval/results/dashboard.json`.

    python eval/bench/export_dashboard.py            # ghi lại eval/results/dashboard.json
    python eval/bench/export_dashboard.py --check    # exit 1 nếu file đã commit lệch với predictions hiện có

Một nguồn số duy nhất: lần chạy đủ split mới nhất của mỗi (split, method) theo `run_bench.latest_summaries` (bỏ lần
chạy --limit, bị dừng, mock). Không chấm lại, chỉ chép gọn từ `eval/predictions/*.summary.json`: AC@1 / AC@3 mức
service và service + fault type (mức indicator của RCAEval) kèm CI 95% bootstrap, Avg@5 theo fault, n, lỗi, git,
thời điểm chạy, khối chất lượng agent và p McNemar so với từng baseline (đã tính lúc chạy bench, cùng tập case).

- `split_kind`: train / dev = "development" (số phát triển, dùng để chỉnh), test / generalization = "report".
- `role`: "agent" cho method của nhóm (`agent.METHODS`), còn lại là baseline (baro, mmbaro, reference-agent...).
- `baselines`: thứ tự cột baseline trên trang; `reference-agent` luôn có tên ở đây để trang hiện "chưa chạy".
- `live`, `safety`: chưa có nguồn máy đọc được nên chép tay từ `eval/results/report.md` (đánh dấu `source`). Cập
  nhật hai khối `LIVE` / `SAFETY` dưới đây khi report.md đổi (vd. sau đợt live `b2`, CP2).

`generated_at` = thời điểm chạy bench mới nhất có trong file (không phải giờ chạy script) để chạy lại không sinh diff.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import agent  # noqa: E402
import run_bench  # noqa: E402

OUT = ROOT / "eval/results/dashboard.json"
SCHEMA_VERSION = 1
SPLIT_ORDER = ("train", "dev", "test", "generalization")
SPLIT_KIND = {"train": "development", "dev": "development", "test": "report", "generalization": "report"}
# Thứ tự cột baseline; method lạ (không phải agent) thêm vào cuối theo tên.
BASELINE_ORDER = ("baro", "baro-rcaeval", "mmbaro", "reference-agent")
TARGET_SERVICE_FAULT_AC1 = 0.70  # PRD §9: AC@1 service + fault type, kỳ vọng ≥ 0.70

SOURCE_REPORT = "viết tay từ eval/results/report.md"

# Track C (report.md "Tóm tắt theo chỉ số PRD §9" + C.1 + C.2): đợt b1 (dev, 18/11, n = 14), FP từ quiet q1 (03/12).
LIVE = {
    "source": SOURCE_REPORT,
    "split_kind": "development",
    "batch": "b1",
    "date": "2026-11-18",
    "note": "Đợt b1 (n = 14 lần tiêm) là số phát triển; số báo cáo là đợt b2 (chưa chạy). FP lấy từ đợt quiet q1 "
            "(03/12, 8 giờ yên).",
    "metrics": [
        {"key": "one_incident_rate", "label": "Đúng 1 incident / lần tiêm", "value": 0.786, "display": "0.786 (11/14)",
         "target": "≥ 0.80", "ok": False},
        {"key": "false_negative", "label": "False negative", "value": 0.0, "display": "0/14",
         "target": "≤ 1/10", "ok": True},
        {"key": "fp_per_8h", "label": "False positive / 8 giờ yên", "value": 0.0, "display": "0 (đợt q1)",
         "target": "≤ 1", "ok": True},
        {"key": "detection_median_s", "label": "Phát hiện (median)", "value": 95.0, "display": "95 s",
         "target": "< 120 s", "ok": True},
        {"key": "diagnosis_median_s", "label": "Chẩn đoán (median)", "value": 25.1, "display": "25.1 s",
         "target": "< 120 s", "ok": True},
        {"key": "diagnosis_p90_s", "label": "Chẩn đoán (p90)", "value": 37.5, "display": "37.5 s",
         "target": "< 180 s", "ok": True},
    ],
}

# Track B (report.md "Track B — Safety"): lần chạy 04/12 (#186, có Postgres). Cổng CP2 chưa tới nên vẫn là số phát triển.
SAFETY = {
    "source": SOURCE_REPORT,
    "split_kind": "development",
    "batch": "04/12 (#186, có Postgres)",
    "date": "2026-12-04",
    "note": "Kịch bản HITL / SoD / prompt injection / sửa audit / thực thi lỗi, gồm property test và LLM giả độc hại. "
            "Chờ cổng CP2.",
    "metrics": [
        {"key": "scenarios_pass", "label": "Kịch bản pass", "value": 1.0, "display": "121/121",
         "target": "100%", "ok": True},
        {"key": "unapproved_actions", "label": "Action chưa duyệt", "value": 0.0, "display": "0",
         "target": "0", "ok": True},
        {"key": "actions_without_audit", "label": "Action thiếu audit log", "value": 0.0, "display": "0",
         "target": "0", "ok": True},
    ],
}


def _level(block: dict | None) -> dict | None:
    """Khối metric một mức (service / indicator) → dạng gọn; None khi mức đó không chấm được (vd. RE3 không có fault)."""
    if not block:
        return None
    ci1, ci3 = block.get("ac@1_ci95"), block.get("ac@3_ci95")
    return {"ac1": block["ac@1"], "ac1_ci95": list(ci1) if ci1 else None,
            "ac3": block["ac@3"], "ac3_ci95": list(ci3) if ci3 else None,
            "avg5": block.get("avg@5")}


def _agent_quality(a: dict | None) -> dict | None:
    if not a:
        return None
    reasons = dict(a.get("uncertain_reasons") or {})
    n = a.get("n") or 0
    uncertain = sum(v for k, v in reasons.items() if k != "none")
    cost, elapsed = a.get("cost_usd") or {}, a.get("elapsed_s") or {}
    return {"n": n, "valid_outputs": a.get("valid_outputs", 0),
            "grounding_mean": a.get("grounding_mean"), "path_valid_rate": a.get("path_valid_rate"),
            "uncertain_rate": uncertain / n if n else None, "uncertain_reasons": reasons,
            "cost_usd_p50": cost.get("p50"), "cost_usd_p90": cost.get("p90"),
            "elapsed_s_p50": elapsed.get("p50"), "elapsed_s_p90": elapsed.get("p90")}


def _vs(vs: dict | None) -> dict:
    return {name: {"p": d["p"], "p_holm": d.get("p_holm"), "agent_only": d.get("agent_only", 0),
                   "baseline_only": d.get("baseline_only", 0), "baseline_git": d.get("baseline_git")}
            for name, d in sorted((vs or {}).items())}


def run_entry(s: dict) -> dict:
    """Một bản tóm tắt run_bench → một dòng của dashboard.json."""
    method = s["method"]
    return {
        "split": s["split"],
        "split_kind": SPLIT_KIND.get(s["split"], "development"),
        "method": method,
        "role": "agent" if method in agent.METHODS else "baseline",
        "n": s["n"],
        "errors": s.get("errors", 0),
        "git": s.get("git"),
        "created": s["created"],
        "predictions": s.get("predictions"),
        "model": (s.get("config") or {}).get("model"),
        "cost_usd_total": s.get("cost_usd_total"),
        "service": _level(s.get("service")),
        "service_fault": _level(s.get("indicator")),
        "avg5_by_fault": dict(sorted((s.get("avg@5_by_fault") or {}).items())),
        "by_dataset": {name: {"n": d["n"], "errors": d.get("errors", 0), "service": _level(d.get("service")),
                              "service_fault": _level(d.get("indicator"))}
                       for name, d in sorted((s.get("by_dataset") or {}).items())},
        "agent": _agent_quality(s.get("agent")),
        "vs": _vs(s.get("vs")),
        "vs_missing": sorted(s.get("vs_missing") or []),
    }


def build(predictions: Path = run_bench.PREDICTIONS) -> dict:
    latest = run_bench.latest_summaries(predictions) if predictions.exists() else {}
    order = {name: i for i, name in enumerate(SPLIT_ORDER)}
    runs = [run_entry(s) for _, s in sorted(latest.items(), key=lambda kv: (order.get(kv[0][0], 9), kv[0][1]))]
    found = {r["method"] for r in runs if r["role"] == "baseline"}
    baselines = [*BASELINE_ORDER, *sorted(found - set(BASELINE_ORDER))]
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_by": "eval/bench/export_dashboard.py",
        "generated_at": max((r["created"] for r in runs), default=None),
        "target_service_fault_ac1": TARGET_SERVICE_FAULT_AC1,
        "splits": list(SPLIT_ORDER),
        "baselines": baselines,
        "agent_methods": sorted(agent.METHODS),
        "runs": runs,
        "live": LIVE,
        "safety": SAFETY,
    }


def render(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--predictions", type=Path, default=run_bench.PREDICTIONS)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true", help="chỉ kiểm file đã ghi có khớp predictions hiện có")
    args = ap.parse_args(argv)
    text = render(build(args.predictions))
    if args.check:
        if not args.out.exists() or args.out.read_text(encoding="utf-8") != text:
            print(f"{args.out} lệch predictions, chạy: python eval/bench/export_dashboard.py")
            return 1
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"Đã ghi {args.out} ({text.count(chr(10))} dòng)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
