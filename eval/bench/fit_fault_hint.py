"""Fit ngưỡng gợi ý loại lỗi thống kê (G4-11) trên đề mù Train — chỉ Train, không có chế độ Dev / Test.

    python eval/bench/fit_fault_hint.py

Mỗi case Train: `ReplayDataSource` → `ds.metrics(w) + ds.resources(w)` (w = `ds.window()`) → `group_strengths` của
service GỐC (đáp án, so tên đã chuẩn hóa như chấm AC@k) tại `ds.alert_time` — đúng hàm agent dùng lúc chạy
(`src/evidence/fault_hint.py`), không đọc thẻ cards.jsonl. Độ mạnh mỗi case tính một lần rồi chấm lưới
mem_over_cpu ∈ {0.1, 0.3, 0.5} × disk_min ∈ {0.4, 0.7, 1.1} × socket_min ∈ {0.4, 0.7, 1.1} (27) + `argmax`.

Điểm = độ chính xác mức indicator: `metrics.indicator_for(gợi ý) == metrics.indicator_for(fault)` (gợi ý None →
sai). Chọn theo RE2-SS (cùng schema có diskio / socket với Dev RE2-OB); RE1-OB chỉ báo để kiểm. Hòa → ngưỡng
lớn hơn (disk_min + socket_min, rồi mem_over_cpu): ít luật bắn hơn. Mốc dừng: cấu hình tốt nhất không hơn
`argmax` trên RE2-SS ít nhất `STOP_MARGIN` case → khuyên dùng argmax.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (HERE, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import metrics  # noqa: E402
import splits  # noqa: E402

from src.datasources.replay import ReplayDataSource  # noqa: E402
from src.evidence.fault_hint import DEFAULT, HINT_V2, HintParams, fault_hint, group_strengths, shape_features  # noqa: E402

SPLIT = "train"
SELECT_ON = "re2-ss"
REPORT_DATASETS = ("re1-ob", "re2-ss")
STOP_MARGIN = 5
GRID = [HintParams(mem_over_cpu=m, disk_min=d, socket_min=s)
        for m in (0.1, 0.3, 0.5) for d in (0.4, 0.7, 1.1) for s in (0.4, 0.7, 1.1)]
ARGMAX = HintParams(mem_over_cpu=0.0, disk_min=0.0, socket_min=0.0, argmax=True)


@dataclass(frozen=True)
class Case:
    dataset: str
    fault: str
    strengths: dict[str, float]
    shape: dict[str, float] = field(default_factory=dict)  # `shape_features` của service gốc (luật bổ sung 06/12)


@dataclass
class Score:
    correct: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    total: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    by_fault: dict[tuple[str, str], list[int]] = field(default_factory=lambda: defaultdict(lambda: [0, 0]))


@dataclass
class FitResult:
    best: HintParams
    best_score: Score
    argmax_score: Score
    default_score: Score  # DEFAULT đang dùng (gồm luật latency trội, ngoài lưới)
    v2_score: Score  # HINT_V2 (luật bổ sung 06/12, không bật)
    stop: bool  # True → không hơn argmax đủ `STOP_MARGIN` case trên RE2-SS: khuyên argmax


def root_strengths(case_dir: Path, answer: dict) -> dict[str, float]:
    """Độ mạnh nhóm của service gốc tại alert_time (gộp max nếu nhiều service cùng tên chuẩn hóa, vd. carts / carts-db)."""
    ds = ReplayDataSource.load(case_dir)
    w = ds.window()
    root = metrics._service_of(answer["service"])
    series = [ms for ms in ds.metrics(w) + ds.resources(w) if metrics._service_of(ms.service) == root]
    # Gộp theo tên chuẩn hóa (x / x-db) bằng max: hơi khác lúc chạy (agent so đúng tên service của nghi phạm).
    merged: dict[str, float] = {}
    for groups in group_strengths(series, ds.alert_time).values():
        for g, v in groups.items():
            merged[g] = max(merged.get(g, 0.0), v)
    return merged


def root_shape(case_dir: Path, answer: dict) -> dict[str, float]:
    """`shape_features` của service gốc tại alert_time; nhiều service cùng tên chuẩn hóa → lấy max từng khóa."""
    ds = ReplayDataSource.load(case_dir)
    root = metrics._service_of(answer["service"])
    series = [ms for ms in ds.metrics(ds.window()) + ds.resources(ds.window()) if metrics._service_of(ms.service) == root]
    merged: dict[str, float] = {}
    for feats in shape_features(series, ds.alert_time).values():
        for k, v in feats.items():
            merged[k] = max(merged.get(k, v), v)
    return merged


def load_cases(splits_path: Path = splits.SPLITS, answers_dir: Path = splits.ANSWERS,
               blind: Path = splits.BLIND) -> list[Case]:
    case_ids = splits.load_split(SPLIT, splits_path)
    answers = splits.load_answers(answers_dir, case_ids=case_ids)
    return [Case(a["dataset"], a["fault"], root_strengths(splits.case_dir(a, blind), a),
                 root_shape(splits.case_dir(a, blind), a))
            for a in (answers[c] for c in case_ids)]


def evaluate(cases: list[Case], params: HintParams) -> Score:
    score = Score()
    for c in cases:
        hint, _ = fault_hint(c.strengths, params, c.shape)
        target = metrics.indicator_for(c.fault, c.dataset)
        ok = hint is not None and target is not None and metrics.indicator_for(hint, c.dataset) == target
        score.total[c.dataset] += 1
        score.correct[c.dataset] += ok
        cell = score.by_fault[(c.dataset, c.fault)]
        cell[0] += ok
        cell[1] += 1
    return score


def fit(cases: list[Case]) -> FitResult:
    scored = [(p, evaluate(cases, p)) for p in GRID]
    best, best_score = max(scored, key=lambda ps: (ps[1].correct[SELECT_ON], ps[0].disk_min + ps[0].socket_min,
                                                   ps[0].mem_over_cpu, ps[0].disk_min))  # disk_min cuối: phân xử (0.4, 1.1) / (1.1, 0.4) cùng tổng
    argmax_score = evaluate(cases, ARGMAX)
    stop = best_score.correct[SELECT_ON] - argmax_score.correct[SELECT_ON] < STOP_MARGIN
    return FitResult(best, best_score, argmax_score, evaluate(cases, DEFAULT), evaluate(cases, HINT_V2), stop)


def _acc(score: Score, ds: str) -> str:
    n = score.total.get(ds, 0)
    return f"{score.correct.get(ds, 0)}/{n} ({score.correct.get(ds, 0) / n:.3f})" if n else "0/0 (-)"


def render(result: FitResult) -> str:
    b = result.best
    lines = [
        f"## Fit gợi ý loại lỗi trên {SPLIT} (chọn theo {SELECT_ON}, mức indicator)",
        "",
        f"Cấu hình tốt nhất: mem_over_cpu={b.mem_over_cpu}, disk_min={b.disk_min}, socket_min={b.socket_min}",
        "",
        "| cấu hình | " + " | ".join(REPORT_DATASETS) + " |",
        "|---|" + "---|" * len(REPORT_DATASETS),
        "| tốt nhất | " + " | ".join(_acc(result.best_score, d) for d in REPORT_DATASETS) + " |",
        "| argmax | " + " | ".join(_acc(result.argmax_score, d) for d in REPORT_DATASETS) + " |",
        "| DEFAULT (đang dùng) | " + " | ".join(_acc(result.default_score, d) for d in REPORT_DATASETS) + " |",
        "| HINT_V2 (không bật) | " + " | ".join(_acc(result.v2_score, d) for d in REPORT_DATASETS) + " |",
        "",
        f"Theo loại lỗi trên {SELECT_ON}:",
        "",
        "| fault | tốt nhất | argmax | DEFAULT | HINT_V2 |",
        "|---|---|---|---|---|",
    ]
    faults = sorted({f for (d, f) in result.best_score.by_fault if d == SELECT_ON})
    for f in faults:
        bc, bn = result.best_score.by_fault[(SELECT_ON, f)]
        ac, an = result.argmax_score.by_fault[(SELECT_ON, f)]
        dc, dn = result.default_score.by_fault[(SELECT_ON, f)]
        vc, vn = result.v2_score.by_fault[(SELECT_ON, f)]
        lines.append(f"| {f} | {bc}/{bn} | {ac}/{an} | {dc}/{dn} | {vc}/{vn} |")
    margin = result.best_score.correct[SELECT_ON] - result.argmax_score.correct[SELECT_ON]
    lines.append("")
    if result.stop:
        lines.append(f"Mốc dừng: BẮN — tốt nhất chỉ hơn argmax {margin} case trên {SELECT_ON} (< {STOP_MARGIN}): "
                     "khuyên DEFAULT = HintParams(argmax=True).")
    else:
        lines.append(f"Mốc dừng: không bắn — tốt nhất hơn argmax {margin} case trên {SELECT_ON} (≥ {STOP_MARGIN}): "
                     "dùng cấu hình tốt nhất làm DEFAULT.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--splits", type=Path, default=splits.SPLITS)
    parser.add_argument("--answers", type=Path, default=splits.ANSWERS)
    parser.add_argument("--blind", type=Path, default=splits.BLIND)
    args = parser.parse_args(argv)  # không có --split: chỉ Train, Dev / Test không bao giờ được chấm ở đây
    print(render(fit(load_cases(args.splits, args.answers, args.blind))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
