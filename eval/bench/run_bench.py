"""Track A (G3-16): chạy một phương thức trên một split RCAEval, ghi predictions + tóm tắt, cập nhật report.

    python eval/bench/run_bench.py --split train|dev --method baro|mmbaro|baro-rcaeval [--limit N]
    python eval/bench/run_bench.py --split test ... --confirm-test        # Test chính: chỉ chạy 1 lần (~10/12)

Tập giữ kín (test, generalization): cần --confirm-test, không nhận --limit, và từ chối chạy lại khi đã có kết quả
của (split, method) trừ khi có --force-rerun. Mã thoát: 2 = bị chặn, 3 = thiếu môi trường, 4 = mọi case lỗi.

Ra (không bao giờ ghi đè):
- `eval/predictions/<split>-<method>-<UTC ts>.jsonl`: mỗi dòng {case_id, ranks, method, model, git, usage, error?}
  — đúng định dạng `rcaeval-agent evaluate --predictions` để đối chiếu.
- `…-<ts>.summary.json`: AC@1/3/5, Avg@5 hai mức, Avg@5 theo fault, CI 95% bootstrap, số case lỗi;
  `by_dataset` lặp lại các số đó cho từng bộ dữ liệu.
- Bảng trong `eval/results/report.md` giữa `<!-- bench:start -->` / `<!-- bench:end -->`, dựng lại từ bản tóm
  tắt mới nhất của mỗi (split, method); phần ngoài hai mốc không đổi.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import baselines  # noqa: E402
import metrics  # noqa: E402
import splits  # noqa: E402
import stats  # noqa: E402

PREDICTIONS = ROOT / "eval/predictions"
REPORT = ROOT / "eval/results/report.md"
START, END = "<!-- bench:start -->", "<!-- bench:end -->"


def git_hash() -> str:
    """Commit ngắn, thêm `-dirty` nếu cây có thay đổi (kể cả file chưa theo dõi). Không tính thứ bench tự ghi
    (`eval/predictions`, `eval/results`) và `data/`."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

    try:
        commit = git("rev-parse", "--short", "HEAD")
        dirty = git("status", "--porcelain", "--untracked-files=all", "--", ".", ":(exclude)eval/predictions",
                    ":(exclude)eval/results", ":(exclude)data")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{commit}-dirty" if dirty else commit


def _unique(out: Path, stem: str) -> Path:
    path, i = out / f"{stem}.jsonl", 2
    while path.exists() or path.with_suffix(".summary.json").exists():
        path, i = out / f"{stem}-{i}.jsonl", i + 1
    return path


HELD_OUT = ("test", "generalization")  # tập giữ kín: chỉ chạy một lần, không chạy thử


def held_out_problem(split: str, method: str, out: Path, *, confirm: bool, limit: int | None,
                     force_rerun: bool = False) -> str | None:
    """Lý do từ chối chạy tập giữ kín; None = được chạy. Tập dev / train luôn được chạy."""
    if split not in HELD_OUT:
        return None
    if not confirm:
        return (f"Tập {split} giữ kín, chỉ chạy 1 lần sau khi freeze agent (~10/12). "
                "Thêm --confirm-test nếu đúng là lúc đó.")
    if limit is not None:
        return f"Không chạy thử --limit trên tập giữ kín {split}."
    done = [f.name for f in out.glob(f"{split}-{method}-*.summary.json")] if out.exists() else []
    if done and not force_rerun:
        return (f"{split} / {method} đã chạy ({done[0]}): tập giữ kín chỉ chạy 1 lần. Dùng --force-rerun và ghi "
                "lý do vào JOURNAL nếu lần trước hỏng vì lỗi môi trường.")
    return None


def _summarize(preds: dict[str, list[str]], answers: dict[str, dict], failed: set[str]) -> dict:
    """metrics.summary + số case lỗi + CI bootstrap của AC@1 / AC@3."""
    out = metrics.summary(preds, answers)
    out["errors"] = len(failed & set(answers))
    for level in ("service", "indicator"):
        if out[level]:
            for k in (1, 3):
                out[level][f"ac@{k}_ci95"] = stats.bootstrap_ci(metrics.hits(preds, answers, k, level=level))
    return out


def run(split: str, method: str, *, answers: dict[str, dict], blind: Path, out: Path, limit: int | None = None,
        confirm: bool = False, force_rerun: bool = False) -> Path:
    problem = held_out_problem(split, method, out, confirm=confirm, limit=limit, force_rerun=force_rerun)
    if problem:
        raise PermissionError(problem)
    fn = baselines.METHODS[method]
    if limit is not None and limit < 1:
        raise ValueError("--limit phải ≥ 1")
    ids = sorted(answers)[:limit] if limit is not None else sorted(answers)
    answers = {c: answers[c] for c in ids}
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = _unique(out, f"{split}-{method}-{stamp}")
    commit = git_hash()
    preds: dict[str, list[str]] = {}
    failed: set[str] = set()
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for cid in ids:
            t0 = time.monotonic()
            row = {"case_id": cid, "method": method, "model": method, "git": commit}
            try:
                ranks = [str(r) for r in fn(splits.case_dir(answers[cid], blind))]
            except baselines.SetupError:
                f.close()
                path.unlink()  # môi trường thiếu: không để lại file 0 điểm trông như kết quả thật
                raise
            except Exception as exc:  # một case lỗi không dừng cả đợt; tính là trượt
                ranks = []
                failed.add(cid)
                row["error"] = f"{type(exc).__name__}: {exc}"[:500]
            row["ranks"] = ranks
            row["usage"] = {"wall_time_s": round(time.monotonic() - t0, 3)}
            preds[cid] = ranks
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"[{len(preds)}/{len(ids)}] {cid}: {ranks[:3]}{'  LỖI ' + row['error'] if 'error' in row else ''}")
    summary = _summarize(preds, answers, failed)
    summary["by_dataset"] = {
        ds: _summarize(preds, {c: a for c, a in answers.items() if a["dataset"] == ds}, failed)
        for ds in sorted({a["dataset"] for a in answers.values()})}
    summary.update({"split": split, "method": method, "git": commit, "created": stamp,
                    "predictions": path.name, "limit": limit})
    path.with_suffix(".summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                 encoding="utf-8", newline="\n")
    return path


def _pct(x) -> str:
    return "—" if x is None else f"{x:.3f}"


def _ci(level: dict | None, k: int) -> str:
    if not level:
        return "—"
    lo, hi = level.get(f"ac@{k}_ci95", (None, None))
    return f"{level[f'ac@{k}']:.3f}" + (f" [{lo:.2f}, {hi:.2f}]" if lo is not None else "")


def render_table(out: Path) -> str:
    """Bảng từ lần chạy đủ split mới nhất của mỗi (split, method), mỗi bộ dữ liệu một dòng (nhiều bộ thì thêm dòng
    gộp); lần chạy thử --limit không vào bảng."""
    latest: dict[tuple[str, str], tuple[tuple, dict]] = {}
    for f in out.glob("*.summary.json"):
        s = json.loads(f.read_text(encoding="utf-8"))
        if s.get("limit") is not None:
            continue
        key, rank = (s["split"], s["method"]), (s["created"], f.stat().st_mtime_ns, f.name)
        if key not in latest or rank > latest[key][0]:
            latest[key] = (rank, s)
    order = {n: i for i, n in enumerate(splits.SPLIT_NAMES)}
    lines = [
        "## Benchmark RCAEval (số Train / Dev là số phát triển, chưa phải số Test)",
        "",
        "Sinh bởi `eval/bench/run_bench.py`. AC@k kèm CI 95% bootstrap. Mốc t_A = alert_time (= inject_time).",
        "Chấm theo `benchmark/scoring.py` của RCAEval 1.12.0. Dòng `test` chỉ xuất hiện sau lần chạy Test chính "
        "duy nhất (~10/12).",
        "Tham số baseline: mặc định, chưa fit (fit Train / chọn Dev dời W3, cần Hiếu đồng ý).",
        "`baro` = bản của nhóm, chỉ giữ 1 indicator mỗi service nên thiệt ở mức service+fault; `baro-rcaeval` = BARO của "
        "RCAEval 1.12.0, dữ liệu chuẩn bị theo `main.py`; `mmbaro` trên RE1 (không có log, trace) = chỉ metrics.",
        "Cột `lỗi` > 0: case lỗi kỹ thuật tính là trượt — xem file predictions trước khi dùng số.",
        "",
        "| Split | Phương thức | Bộ | n | lỗi | AC@1 service | AC@3 service | Avg@5 service | AC@1 service+fault | "
        "Avg@5 service+fault | git |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (split, method), (_, s) in sorted(latest.items(), key=lambda kv: (order.get(kv[0][0], 9), kv[0][1])):
        parts = dict(s.get("by_dataset") or {})
        if len(parts) != 1:
            parts["gộp"] = s
        for name, part in parts.items():
            svc, ind = part["service"], part["indicator"]
            lines.append(
                f"| {split} | {method} | {name} | {part['n']} | {part['errors']} | {_ci(svc, 1)} | {_ci(svc, 3)} | "
                f"{_pct(svc and svc['avg@5'])} | {_ci(ind, 1)} | {_pct(ind and ind['avg@5'])} | {s['git']} |"
            )
    return "\n".join(lines)


def update_report(report: Path, table: str) -> None:
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    block = f"{START}\n{table}\n{END}"
    n_start, n_end = text.count(START), text.count(END)
    if n_start == n_end == 0:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    elif n_start == n_end == 1 and text.index(START) < text.index(END):
        i, j = text.index(START), text.index(END) + len(END)
        text = text[:i] + block + text[j:]
    else:
        raise ValueError(f"{report}: mốc {START} / {END} hỏng (cần đúng một cặp, START trước END); sửa tay rồi chạy lại")
    report.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", required=True, choices=splits.SPLIT_NAMES)
    ap.add_argument("--method", required=True, choices=sorted(baselines.METHODS))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--splits", type=Path, default=splits.SPLITS)
    ap.add_argument("--answers", type=Path, default=splits.ANSWERS)
    ap.add_argument("--blind", type=Path, default=splits.BLIND)
    ap.add_argument("--out", type=Path, default=PREDICTIONS)
    ap.add_argument("--report", type=Path, default=REPORT)
    ap.add_argument("--confirm-test", action="store_true",
                    help="bắt buộc với tập giữ kín test / generalization (chỉ chạy 1 lần)")
    ap.add_argument("--force-rerun", action="store_true", help="chạy lại tập giữ kín đã chạy (ghi lý do vào JOURNAL)")
    args = ap.parse_args(argv)
    problem = held_out_problem(args.split, args.method, args.out, confirm=args.confirm_test, limit=args.limit,
                               force_rerun=args.force_rerun)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    ids = splits.load_split(args.split, args.splits)
    answers = splits.load_answers(args.answers, ids)
    try:
        path = run(args.split, args.method, answers=answers, blind=args.blind, out=args.out, limit=args.limit,
                   confirm=args.confirm_test, force_rerun=args.force_rerun)
    except baselines.SetupError as exc:
        print(f"Không chạy được '{args.method}': {exc}", file=sys.stderr)
        return 3
    summary = json.loads(path.with_suffix(".summary.json").read_text(encoding="utf-8"))
    if summary["errors"]:
        print(f"CẢNH BÁO: {summary['errors']}/{summary['n']} case lỗi kỹ thuật (tính là trượt), xem cột `error` "
              f"trong {path.name}", file=sys.stderr)
    if summary["errors"] == summary["n"]:
        print("Mọi case đều lỗi: không cập nhật report (kiểm môi trường / API RCAEval).", file=sys.stderr)
        return 4
    if args.limit is None:
        update_report(args.report, render_table(args.out))
    print(json.dumps({k: summary[k] for k in ("n", "errors", "service", "indicator")}, ensure_ascii=False, indent=2))
    print(f"predictions: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
