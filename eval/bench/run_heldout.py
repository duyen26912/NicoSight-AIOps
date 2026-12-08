"""Chạy cả lượt tập giữ kín (G6-21, dùng cho G6-20): Test chính + Generalization Test, tuần tự, một lần.

    /abs/path/.venv/bin/python eval/bench/run_heldout.py --dry-run          # in kế hoạch, không chạy
    read -rs OPENAI_API_KEY && export OPENAI_API_KEY                     # key không ghi xuống đĩa
    /abs/path/.venv/bin/python eval/bench/run_heldout.py [--norag-splits test] [--budget agent=3]

Mỗi split, theo thứ tự (`plan`):
  baseline (`baro`, `baro-rcaeval`, `mmbaro`) → `reference-agent` → `agent` → `agent-single`
  → `agent-noA` (chỉ Generalization) → `agent-norag` (split trong `--norag-splits`, mặc định chỉ Test).
Baseline chạy trước vì McNemar của agent so với lần chạy baseline mới nhất cùng split (`run_bench.compare_with`).

Mỗi bước = một process `run_bench.py --confirm-test --budget-usd-total <trần>` bằng CHÍNH interpreter đang chạy
script này (gọi venv bằng đường dẫn tuyệt đối: symlink `.venv` trong cây làm `git_hash()` ghi `-dirty`).
Bước nào trả mã khác 0 (bị chặn, thiếu môi trường, mọi case lỗi, chạm trần) thì DỪNG cả lượt: không chạy tiếp trên
môi trường hỏng. Chạy lại sau khi sửa môi trường: `--skip-done` bỏ qua các bước đã có kết quả.

Nhật ký `eval/results/heldout/<ts>.json` (ghi lại sau mỗi bước): SHA, tag, cây sạch hay không, python, biến môi
trường liên quan (key / mật khẩu chỉ ghi "set"), lệnh, giờ bắt đầu / kết thúc, mã thoát, file predictions từng bước.
Output đầy đủ của từng bước ở `<ts>/<split>-<method>.log` cạnh đó.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval/bench"))

import run_bench  # noqa: E402

SPLITS = ("test", "generalization")
BASELINES = ("baro", "baro-rcaeval", "mmbaro")
# Trần chi phí mặc định mỗi bước (USD). Baseline thống kê không gọi LLM; hard cap 1 USD / incident vẫn áp riêng.
# Không đặt 0: run_bench kiểm "tổng ≥ trần" trước case đầu nên trần 0 dừng ngay.
DEFAULT_BUDGET = {"baro": 1.0, "baro-rcaeval": 1.0, "mmbaro": 1.0, "reference-agent": 3.0, "agent": 3.0, "agent-single": 3.0, "agent-noA": 3.0, "agent-norag": 3.0}
LOG_DIR = ROOT / "eval/results/heldout"

# Biến môi trường ảnh hưởng kết quả: ghi vào nhật ký. Tên khớp SECRET chỉ ghi "set" / không ghi.
ENV_PREFIXES = ("DIAGNOSE_", "RAG_", "LLM_", "MODEL_", "LANGFUSE_", "APP_", "OPENAI_", "DATABASE_", "RCAEVAL_")
SECRET = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|DATABASE_URL", re.I)
# Process khác đang đo (bench, quiet, compare): không chạy chồng (G6-20 C.4).
BUSY = re.compile(r"run_bench|run_heldout|quiet|compare\.py")


def plan(splits: tuple[str, ...] = SPLITS, norag_splits: tuple[str, ...] = ("test",)) -> list[tuple[str, str]]:
    steps = []
    for split in splits:
        methods = [*BASELINES, "reference-agent", "agent", "agent-single"]
        if split == "generalization":
            methods.append("agent-noA")
        if split in norag_splits:
            methods.append("agent-norag")
        steps += [(split, m) for m in methods]
    return steps


def env_snapshot(env: dict[str, str]) -> dict[str, str]:
    return {k: ("set" if SECRET.search(k) else v) for k, v in sorted(env.items())
            if k.startswith(ENV_PREFIXES) and v != ""}


def git_info() -> dict:
    def git(*args: str) -> str:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""

    return {"sha": git("rev-parse", "HEAD"), "tag": git("describe", "--tags", "--exact-match", "HEAD") or None,
            "describe": git("describe", "--tags", "--always", "--dirty"), "git_hash": run_bench.git_hash()}


def other_runs() -> list[str]:
    """Process khác khớp BUSY (đọc /proc, không cần pgrep), trừ chính script này và process cha."""
    me = {os.getpid(), os.getppid()}
    found = []
    for d in Path("/proc").glob("[0-9]*"):
        try:
            argv = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            continue
        if argv and int(d.name) not in me and BUSY.search(argv):
            found.append(f"{d.name} {argv}")
    return found


def command(python: str, split: str, method: str, budget: float, extra: list[str]) -> list[str]:
    return [python, "eval/bench/run_bench.py", "--split", split, "--method", method, "--confirm-test",
            "--budget-usd-total", str(budget), *extra]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _budgets(items: list[str]) -> dict[str, float]:
    out = dict(DEFAULT_BUDGET)
    for item in items:
        method, _, val = item.partition("=")
        if method not in out or not val:
            raise SystemExit(f"--budget {item!r}: cần <method>=<USD>, method ∈ {sorted(out)}")
        out[method] = float(val)
    return out


def run_step(cmd: list[str], log_path: Path, env: dict[str, str]) -> int:
    """Chạy một bước, ghi output vào `log_path` và in ra màn hình."""
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            log.write(line)
        return proc.wait()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--splits", nargs="+", choices=SPLITS, default=list(SPLITS))
    ap.add_argument("--norag-splits", nargs="*", choices=SPLITS, default=["test"],
                    help="split chạy thêm ablation agent-norag (mặc định chỉ test; trống = không chạy)")
    ap.add_argument("--budget", action="append", default=[], metavar="METHOD=USD",
                    help=f"trần chi phí từng bước, mặc định {DEFAULT_BUDGET}")
    ap.add_argument("--out", type=Path, default=run_bench.PREDICTIONS, help="thư mục predictions (như run_bench)")
    ap.add_argument("--log-dir", type=Path, default=LOG_DIR)
    ap.add_argument("--skip-done", action="store_true", help="bỏ qua bước (split, method) đã có kết quả (chạy tiếp)")
    ap.add_argument("--allow-dirty", action="store_true", help="cho chạy khi cây có thay đổi chưa commit")
    ap.add_argument("--dry-run", action="store_true", help="chỉ in kế hoạch và kiểm tra trước khi chạy")
    args = ap.parse_args(argv)

    budgets = _budgets(args.budget)
    python = sys.executable
    steps = plan(tuple(args.splits), tuple(args.norag_splits))
    done = [s for s in steps if run_bench.held_out_problem(*s, args.out, confirm=True, limit=None)]
    info = git_info()
    env = dict(os.environ)

    problems = []
    if done and not args.skip_done:
        problems.append(f"đã có kết quả: {', '.join(f'{s}/{m}' for s, m in done)} (dùng --skip-done để chạy tiếp)")
    if not info["sha"] and not args.allow_dirty:
        problems.append("không đọc được git (SHA): lượt chính thức phải ghi được commit")
    elif info["git_hash"].endswith("-dirty") and not args.allow_dirty:
        problems.append("cây git có thay đổi chưa commit (git_hash -dirty): commit trước khi chạy tập giữ kín")
    if not args.dry_run and not env.get("OPENAI_API_KEY"):
        problems.append("thiếu OPENAI_API_KEY (agent / reference-agent sẽ không chạy)")
    busy = other_runs()
    if busy:
        problems.append("có lượt đo khác đang chạy:\n  " + "\n  ".join(busy))

    todo = [s for s in steps if s not in done]
    print(f"git {info['describe']} (tag {info['tag'] or '—'}), python {python}")
    for split, method in steps:
        mark = "bỏ qua (đã chạy)" if (split, method) in done else ""
        print(f"  {split:15} {method:15} trần {budgets[method]:.2f} USD {mark}")
    if not info["tag"]:
        print("LƯU Ý: HEAD không đúng tag release nào", file=sys.stderr)
    if problems:
        for p in problems:
            print(f"KHÔNG CHẠY: {p}", file=sys.stderr)
        return 2
    if args.dry_run:
        return 0

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    args.log_dir.mkdir(parents=True, exist_ok=True)
    step_dir = args.log_dir / stamp
    step_dir.mkdir()
    journal_path = args.log_dir / f"{stamp}.json"
    journal = {"started": _now(), "finished": None, "status": "running", "git": info, "python": python,
               "argv": [python, *sys.argv], "env": env_snapshot(env), "budgets": budgets, "steps": []}

    def save() -> None:
        journal_path.write_text(json.dumps(journal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for split, method in steps:
        if (split, method) in done:
            journal["steps"].append({"split": split, "method": method, "skipped": "done"})
            continue
        cmd = command(python, split, method, budgets[method], ["--out", str(args.out)])
        log_path = step_dir / f"{split}-{method}.log"
        step = {"split": split, "method": method, "cmd": cmd, "started": _now(), "log": str(log_path)}
        journal["steps"].append(step)
        save()
        print(f"\n=== [{len(journal['steps'])}/{len(steps)}] {split} / {method} — {step['started']}", flush=True)
        t0 = time.monotonic()
        rc = run_step(cmd, log_path, env)
        step.update({"finished": _now(), "elapsed_s": round(time.monotonic() - t0, 1), "rc": rc})
        latest = run_bench.latest_summaries(args.out).get((split, method)) if rc == 0 else None
        if latest:
            step.update({"predictions": latest["predictions"], "git": latest["git"],
                         "cost_usd_total": latest.get("cost_usd_total")})
        save()
        if rc != 0:
            journal.update({"status": f"stopped: {split}/{method} rc={rc}", "finished": _now()})
            save()
            print(f"DỪNG cả lượt: {split} / {method} trả mã {rc}. Nhật ký: {journal_path}", file=sys.stderr)
            return rc
    journal.update({"status": "ok", "finished": _now()})
    save()
    print(f"\nXong {len(todo)} bước. Nhật ký: {journal_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
