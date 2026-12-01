"""Phân tích case sai loại lỗi (G4-11): dựng lại evidence agent thấy, không gọi LLM.

    python eval/bench/fault_analysis.py --split dev --pred eval/predictions/dev-agent-20261124T144122.jsonl

Mỗi case của split: đi đúng đường chạy agent của bench (`eval/bench/agent.py` → `src/agents/diagnose.py`) tới hết
bước thu thập bằng chứng — `ReplayDataSource` → topology (replay không thêm cạnh tĩnh) → `rank_suspects` top-5 →
sổ evidence (dòng "Tầng thống kê xếp hạng" như `diagnose()`) → `collect_evidence` — rồi so với đáp án:
- `ledger_signals`: các `ref.signal` của evidence gắn service gốc (tín hiệu LLM được thấy về service đó);
- `baro_best_signal`: metric điểm RobustScorer cao nhất của service gốc (như `_baro_ours` của baselines.py);
- `target_indicator`: indicator đích của đáp án như chấm AC@1 fault (`metrics.indicator_for`: delay / loss →
  latency, disk → diskio, disk RE1 → latency); cột "đúng fault" so `predicted_fault` với nó, không với tên fault thô;
- `root_devs`: độ lệch z so với nền trước alert_time (`src/evidence/deviation.py`, cùng cách đo với thẻ Train).
Bảng in ra để xếp nhóm lỗi bằng tay. Chỉ chạy Dev / Train: Test (và Generalization) giữ kín, từ chối.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (HERE, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import metrics  # noqa: E402
import splits  # noqa: E402

from src.agents.collect import collect_evidence  # noqa: E402
from src.datasources.replay import ReplayDataSource  # noqa: E402
from src.evidence.baro import robust_scores  # noqa: E402
from src.evidence.deviation import deviations  # noqa: E402
from src.evidence.ledger import EvidenceLedger  # noqa: E402
from src.evidence.ranking import rank_suspects  # noqa: E402
from src.evidence.topology import build_service_graph  # noqa: E402

ALLOWED_SPLITS = ("dev", "train")
TOP_DEVS = 4


def predicted_fault(predicted: list[str]) -> str | None:
    """Loại lỗi dự đoán = phần sau dấu `_` đầu tiên của `ranks[0]` (`<service>_<indicator>`); không có thì None."""
    if not predicted or "_" not in predicted[0]:
        return None
    return predicted[0].split("_", 1)[1]


def analyze_case(case_dir: Path, answer: dict, predicted: list[str]) -> dict:
    ds = ReplayDataSource.load(case_dir)
    window = ds.window()
    graph = build_service_graph(ds.topology(window))
    top5 = rank_suspects(ds, window, graph=graph, alerts=[], k=5)
    ledger = EvidenceLedger()
    for s in top5:  # giống diagnose(): dòng xếp hạng trước, rồi collect_evidence
        ledger.add(
            "metrics",
            f"Tầng thống kê xếp hạng {s.rank}, điểm {s.score:.3f}",
            service=s.service,
            observed_at=s.first_anomaly_at,
            ref={"tool": "rank_suspects", "per_method": s.per_method},
        )
    collect_evidence(ds, window, graph, top5, [], ledger)

    root = answer["service"]
    root_key = metrics._service_of(root)

    def is_root(service: str | None) -> bool:  # so tên đã chuẩn hóa như chấm AC@k (chữ thường, bỏ "-db")
        return bool(service) and metrics._service_of(service) == root_key

    series = ds.metrics(window) + ds.resources(window)
    root_scores = [m for m in robust_scores(series, ds.alert_time) if is_root(m.service)]
    best = max(root_scores, key=lambda m: m.score, default=None)
    return {
        "case_id": answer.get("case_id", ds.case_id),
        "fault": answer["fault"],
        "target_indicator": metrics.indicator_for(answer["fault"], answer.get("dataset", "")),
        "predicted_fault": predicted_fault(predicted),
        "root_in_top5": any(is_root(s.service) for s in top5),
        "baro_best_signal": best.signal if best is not None else None,
        "ledger_signals": {e.ref["signal"] for e in ledger.all() if is_root(e.service) and "signal" in e.ref},
        "root_devs": {d.signal: d.z for d in deviations(series, ds.alert_time) if is_root(d.service)},
    }


def _load_predictions(path: Path) -> dict[str, list[str]]:
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return {r["case_id"]: list(r.get("ranks") or []) for r in rows}


def _row(r: dict) -> str:
    pred, target = r["predicted_fault"], r["target_indicator"]
    correct = pred is not None and target is not None and pred.strip().lower() == target
    devs = sorted(r["root_devs"].items(), key=lambda kv: (-abs(kv[1]), kv[0]))[:TOP_DEVS]
    cells = [
        r["case_id"],
        r["fault"],
        target or "-",
        pred or "-",
        "có" if correct else "không",
        "có" if r["root_in_top5"] else "không",
        r["baro_best_signal"] or "-",
        ", ".join(sorted(r["ledger_signals"])) or "-",
        ", ".join(f"{s}={z:+g}" for s, z in devs) or "-",
    ]
    return "| " + " | ".join(cells) + " |"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", required=True, choices=splits.SPLIT_NAMES)
    parser.add_argument("--pred", type=Path, required=True, help="predictions jsonl (case_id, ranks)")
    parser.add_argument("--splits", type=Path, default=splits.SPLITS)
    parser.add_argument("--answers", type=Path, default=splits.ANSWERS)
    parser.add_argument("--blind", type=Path, default=splits.BLIND)
    args = parser.parse_args(argv)
    if args.split not in ALLOWED_SPLITS:
        print(f"Từ chối split {args.split}: chỉ phân tích {'/'.join(ALLOWED_SPLITS)} (test giữ kín).", file=sys.stderr)
        return 2
    case_ids = splits.load_split(args.split, args.splits)
    answers = splits.load_answers(args.answers, case_ids=case_ids)
    preds = _load_predictions(args.pred)
    print("| case_id | fault | indicator đích | predicted_fault | đúng fault | root_in_top5 | baro_best_signal | ledger_signals "
          "| root_devs (top 4 theo độ lớn z) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for cid in case_ids:
        a = answers[cid]
        print(_row(analyze_case(splits.case_dir(a, args.blind), a, preds.get(cid, []))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
