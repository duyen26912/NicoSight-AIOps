"""Track A (G3-16): chạy một phương thức trên một split RCAEval, ghi predictions + tóm tắt, cập nhật report.

    python eval/bench/run_bench.py --split train|dev --method baro|mmbaro|baro-rcaeval [--limit N]
    python eval/bench/run_bench.py --split dev --method agent [--budget-usd-total 15] [--allow-mock]
    python eval/bench/run_bench.py --split dev --method reference-agent [--budget-usd-total 15]   # G5-44, cần OPENAI_API_KEY
    python eval/bench/run_bench.py --split test ... --confirm-test        # Test chính: chỉ chạy 1 lần (~10/12)

Tập giữ kín (test, generalization): cần --confirm-test, không nhận --limit, và từ chối chạy lại khi đã có kết quả
của (split, method) trừ khi có --force-rerun. Mã thoát: 2 = bị chặn, 3 = thiếu môi trường (agent: thiếu LLM key → mock, trừ khi --allow-mock), 4 = mọi case lỗi,
5 = dừng vì trần chi phí (--budget-usd-total, mặc định 15 USD; không cập nhật report).

Ra (không bao giờ ghi đè):
- `eval/predictions/<split>-<method>-<UTC ts>.jsonl`: mỗi dòng {case_id, ranks, method, model, git, usage, error?}
  — đúng định dạng `rcaeval-agent evaluate --predictions` để đối chiếu.
- `…-<ts>.rca.jsonl` (chỉ method agent): mỗi case `{case_id, rca: RCAResult thô | null, error?}` — có `trace_url`.
- `…-<ts>.summary.json`: AC@1/3/5, Avg@5 hai mức, Avg@5 theo fault, CI 95% bootstrap, số case lỗi;
  `by_dataset` lặp lại các số đó cho từng bộ dữ liệu.
- Bảng trong `eval/results/report.md` giữa `<!-- bench:start -->` / `<!-- bench:end -->`, dựng lại từ bản tóm
  tắt mới nhất của mỗi (split, method); phần ngoài hai mốc không đổi.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import agent  # noqa: E402
import baselines  # noqa: E402
import metrics  # noqa: E402
import reference_agent  # noqa: E402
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
    while path.exists() or path.with_suffix(".summary.json").exists() or path.with_suffix(".rca.jsonl").exists():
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
    # Khớp đúng tên method: glob `test-agent-*` cũng bắt `test-agent-noA-*` (G6-21), nên lọc theo dấu thời gian.
    stem = re.compile(rf"{re.escape(split)}-{re.escape(method)}-\d{{8}}T\d{{6}}(-\d+)?\.summary\.json")
    done = sorted(f.name for f in out.glob(f"{split}-{method}-*.summary.json") if stem.fullmatch(f.name)) \
        if out.exists() else []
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


RESERVED_EXTRA = frozenset({"case_id", "method", "git", "ranks", "usage", "error"})


def run(split: str, method: str, *, answers: dict[str, dict], blind: Path, out: Path, limit: int | None = None,
        confirm: bool = False, force_rerun: bool = False, fn: baselines.Method | None = None, raw: bool = False,
        budget_usd_total: float | None = None, meta: dict | None = None, config=None) -> Path:
    """`raw=True`: ghi thêm `<stem>.rca.jsonl` (RCAResult thô mỗi case) và `summary["agent"]`. Trần chi phí kiểm
    TRƯỚC mỗi case: tổng ≥ trần mà còn case chưa chạy → dừng, `summary["stopped"] = "budget"`."""
    problem = held_out_problem(split, method, out, confirm=confirm, limit=limit, force_rerun=force_rerun)
    if problem:
        raise PermissionError(problem)
    if method in agent.METHODS and fn is None:  # chỗ duy nhất dựng method agent (cần split + config)
        config = config or agent.default_config(method)
        overrides = agent.SETTINGS.get(method)
        fn, raw = agent.make_method(split=split, config=config, settings=overrides), True
        meta = {**agent.run_meta(config, overrides), **(meta or {})}
    if method == reference_agent.NAME and fn is None:
        fn = reference_agent.make_method()
    fn = fn or baselines.METHODS[method]
    if limit is not None and limit < 1:
        raise ValueError("--limit phải ≥ 1")
    ids = sorted(answers)[:limit] if limit is not None else sorted(answers)
    answers = {c: answers[c] for c in ids}
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = _unique(out, f"{split}-{method}-{stamp}")
    side_path = path.with_suffix(".rca.jsonl")
    commit = git_hash()
    preds: dict[str, list[str]] = {}
    extras: dict[str, dict] = {}
    rcas: dict[str, dict | None] = {}
    failed: set[str] = set()
    cost_total, stopped = 0.0, None
    side = side_path.open("w", encoding="utf-8", newline="\n") if raw else None
    try:
        with path.open("w", encoding="utf-8", newline="\n") as f:
            for cid in ids:
                if budget_usd_total is not None and cost_total >= budget_usd_total:
                    print(f"DỪNG: tổng chi phí {cost_total:.4f} USD ≥ trần {budget_usd_total} USD, "
                          f"còn {len(ids) - len(preds)} case chưa chạy", file=sys.stderr)
                    stopped = "budget"
                    break
                t0 = time.monotonic()
                row = {"case_id": cid, "method": method, "model": method, "git": commit}
                rca, err = None, None
                try:
                    res = fn(splits.case_dir(answers[cid], blind))
                    if isinstance(res, baselines.CaseResult):
                        ranks = [str(r) for r in res.ranks]
                        row.update({k: v for k, v in res.extra.items() if k not in RESERVED_EXTRA})
                        cost_total += float(res.extra.get("cost_usd") or 0.0)
                        extras[cid] = res.extra
                        rca = res.raw
                    else:
                        ranks = [str(r) for r in res]
                except baselines.SetupError:
                    f.close()
                    if side:
                        side.close()
                    path.unlink()  # môi trường thiếu: không để lại file 0 điểm trông như kết quả thật
                    side_path.unlink(missing_ok=True)
                    raise
                except Exception as exc:  # một case lỗi không dừng cả đợt; tính là trượt
                    ranks = []
                    failed.add(cid)
                    err = row["error"] = f"{type(exc).__name__}: {exc}"[:500]
                row["ranks"] = ranks
                row["usage"] = {"wall_time_s": round(time.monotonic() - t0, 3)}
                preds[cid] = ranks
                rcas[cid] = rca
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                if side:
                    line = {"case_id": cid, "rca": rca} | ({"error": err} if err else {})
                    side.write(json.dumps(line, ensure_ascii=False) + "\n")
                print(f"[{len(preds)}/{len(ids)}] {cid}: {ranks[:3]}{'  LỖI ' + err if err else ''}")
    finally:
        if side and not side.closed:
            side.close()
    if method in agent.METHODS:
        agent.flush()
    if raw and stopped is None:
        meta = {**compare_with(out, split, preds, answers), **(meta or {})} if limit is None else meta
    summary = _summarize(preds, answers, failed)
    summary["by_dataset"] = {
        ds: _summarize(preds, {c: a for c, a in answers.items() if a["dataset"] == ds}, failed)
        for ds in sorted({a["dataset"] for a in answers.values()})}
    summary.update({"split": split, "method": method, "git": commit, "created": stamp,
                    "predictions": path.name, "limit": limit, "cost_usd_total": round(cost_total, 6),
                    "stopped": stopped})
    if raw:
        summary["agent"] = metrics.agent_quality([rcas.get(cid) for cid in ids])
    if method == reference_agent.NAME:
        summary["reference"] = reference_agent.quality([extras.get(cid) for cid in ids if cid in preds])
    summary.update(meta or {})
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


def latest_summaries(out: Path) -> dict[tuple[str, str], dict]:
    """Bản tóm tắt mới nhất của mỗi (split, method); bỏ lần chạy --limit hoặc bị dừng (không đủ split)."""
    latest: dict[tuple[str, str], tuple[tuple, dict]] = {}
    for f in out.glob("*.summary.json"):
        s = json.loads(f.read_text(encoding="utf-8"))
        if s.get("limit") is not None or s.get("stopped") or (s.get("config") or {}).get("model") == "mock":
            continue  # --limit, bị dừng, hoặc chạy thử bằng stub mock (--allow-mock): không phải số thật
        key, rank = (s["split"], s["method"]), (s["created"], f.stat().st_mtime_ns, f.name)
        if key not in latest or rank > latest[key][0]:
            latest[key] = (rank, s)
    return {k: v[1] for k, v in latest.items()}


def compare_with(out: Path, split: str, preds: dict[str, list[str]], answers: dict[str, dict],
                 against: tuple[str, ...] = ("baro", "baro-rcaeval", "mmbaro", reference_agent.NAME)) -> dict:
    """McNemar exact (AC@1 mức service) của `preds` so với lần chạy đủ split mới nhất của từng baseline, p Holm
    trên các baseline so được. Baseline thiếu, có tập case khác `answers` hoặc có case lỗi kỹ thuật (errors > 0:
    ranks rỗng làm baseline yếu giả) vào `vs_missing`; lý do ghi ở `vs_rejected`. Mỗi baseline so được ghi git của nó."""
    latest = latest_summaries(out)
    mine = metrics.hits(preds, answers, 1, level="service")
    pvals: dict[str, float] = {}
    detail: dict[str, dict] = {}
    missing: list[str] = []
    rejected: dict[str, str] = {}
    for name in against:
        s = latest.get((split, name))
        base = None
        if s and s.get("errors"):
            rejected[name] = f"baseline có {s['errors']} case lỗi kỹ thuật ({s['predictions']})"
        elif s:
            try:  # file baseline thiếu / hỏng không được làm mất cả đợt agent đã trả tiền
                rows = [json.loads(line) for line in (out / s["predictions"]).read_text(encoding="utf-8").splitlines()
                        if line.strip()]
                if {r["case_id"] for r in rows} == set(answers):
                    base = {r["case_id"]: r["ranks"] for r in rows}
            except (OSError, ValueError, KeyError, TypeError):
                base = None
        if base is None:
            missing.append(name)
            continue
        theirs = metrics.hits(base, answers, 1, level="service")
        pvals[name] = stats.mcnemar_exact(mine, theirs)
        detail[name] = {"p": pvals[name], "agent_only": sum(1 for x, y in zip(mine, theirs) if x and not y),
                        "baseline_only": sum(1 for x, y in zip(mine, theirs) if y and not x),
                        "baseline_predictions": s["predictions"], "baseline_git": s["git"]}
    for name, p_holm in stats.holm(pvals).items():
        detail[name]["p_holm"] = p_holm
    return {"vs": detail, "vs_missing": missing, "vs_rejected": rejected}


def invalid_output_warning(summary: dict) -> str | None:
    """Cảnh báo khi agent không có output hợp lệ nào dù `errors` = 0 (vd. LLM sập: mọi case timeout, ranks rỗng)."""
    a = summary.get("agent")
    if a and a["n"] and a["valid_outputs"] == 0:
        return (f"CẢNH BÁO: 0/{a['n']} output agent hợp lệ (timeout / lỗi / không có ranking): kiểm LLM key, mạng, "
                "Langfuse trước khi dùng số này.")
    return None


def _p_cell(vs: dict, name: str) -> str:
    v = vs.get(name)
    return "—" if not v else f"{v['p']:.3f} ({v['p_holm']:.3f})"


def render_agent_table(latest: dict[tuple[str, str], dict], order: dict[str, int]) -> list[str]:
    rows = [(k, s) for k, s in latest.items() if s.get("agent")]
    if not rows:
        return []
    lines = [
        "", "### Agent: chất lượng output", "",
        "Cột `hợp lệ` (có ranking, không timeout / lỗi) khác cột `covered` của bảng trên. p = McNemar exact AC@1 "
        "service so với baseline cùng split (trong ngoặc: Holm); `—` = chưa có lần chạy baseline đủ split hoặc baseline có "
        "case lỗi kỹ thuật (xem `vs_rejected` trong summary). Holm nhân theo số baseline so được (≤ 4).", "",
        "| Split | Phương thức | n | hợp lệ | uncertain | grounding | path hợp lệ | có citation | "
        "cost p50 / p90 / tổng (USD) | "
        "thời gian p50 / p90 (s) | p vs baro (Holm) | p vs baro-rcaeval (Holm) | p vs mmbaro (Holm) | "
        "p vs reference-agent (Holm) | git |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (split, method), s in sorted(rows, key=lambda kv: (order.get(kv[0][0], 9), kv[0][1])):
        a, vs = s["agent"], s.get("vs", {})
        c, t = a["cost_usd"], a["elapsed_s"]
        unc = a["n"] - (a.get("uncertain_reasons") or {}).get("none", 0)
        rag = a.get("rag")
        cite = f"{rag['with_citation']}/{rag['n']}" if rag else "—"
        lines.append(
            f"| {split} | {method} | {a['n']} | {a['valid_outputs']}/{a['n']} | {unc}/{a['n']} | "
            f"{_pct(a['grounding_mean'])} | "
            f"{_pct(a['path_valid_rate'])} | {cite} | {_pct(c['p50'])} / {_pct(c['p90'])} / {c['total']:.3f} | "
            f"{_pct(t['p50'])} / {_pct(t['p90'])} | {_p_cell(vs, 'baro')} | {_p_cell(vs, 'baro-rcaeval')} | {_p_cell(vs, 'mmbaro')} | "
            f"{_p_cell(vs, reference_agent.NAME)} | {s['git']} |")
    return lines


def render_reference_table(latest: dict[tuple[str, str], dict], order: dict[str, int]) -> list[str]:
    rows = [(k, s) for k, s in latest.items() if s.get("reference")]
    if not rows:
        return []
    lines = [
        "", "### Reference agent RCAEval: chi phí và cách dừng (G5-44)", "",
        f"`rcaeval-agent` 1.12.0 (ReAct, tối đa {reference_agent.MAX_STEPS} bước, trần {reference_agent.MAX_COST_USD} "
        "USD / case), cùng model và bảng giá `LLM_PRICE_*` với agent của nhóm. `submit` = agent tự nộp; khác = hết bước / "
        "trần chi phí.", "",
        "| Split | n | submit | bước p50 / p90 | tool call p50 | cost p50 / p90 / tổng (USD) | thời gian p50 / p90 (s) | git |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for (split, _), s in sorted(rows, key=lambda kv: order.get(kv[0][0], 9)):
        r = s["reference"]
        c, t, st = r["cost_usd"], r["elapsed_s"], r["steps"]
        lines.append(
            f"| {split} | {r['n']} | {r['submitted']}/{r['n']} | {_pct(st['p50'])} / {_pct(st['p90'])} | "
            f"{_pct(r['tool_calls']['p50'])} | {_pct(c['p50'])} / {_pct(c['p90'])} / {c['total']:.3f} | "
            f"{_pct(t['p50'])} / {_pct(t['p90'])} | {s['git']} |")
    return lines


def render_table(out: Path) -> str:
    """Bảng từ lần chạy đủ split mới nhất của mỗi (split, method), mỗi bộ dữ liệu một dòng (nhiều bộ thì thêm dòng
    gộp); lần chạy --limit hoặc bị dừng không vào bảng."""
    latest = latest_summaries(out)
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
    for (split, method), s in sorted(latest.items(), key=lambda kv: (order.get(kv[0][0], 9), kv[0][1])):
        parts = dict(s.get("by_dataset") or {})
        if len(parts) != 1:
            parts["gộp"] = s
        for name, part in parts.items():
            svc, ind = part["service"], part["indicator"]
            lines.append(
                f"| {split} | {method} | {name} | {part['n']} | {part['errors']} | {_ci(svc, 1)} | {_ci(svc, 3)} | "
                f"{_pct(svc and svc['avg@5'])} | {_ci(ind, 1)} | {_pct(ind and ind['avg@5'])} | {s['git']} |"
            )
    return "\n".join(lines + render_agent_table(latest, order) + render_reference_table(latest, order))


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
    ap.add_argument("--method", required=True, choices=sorted([*baselines.METHODS, *agent.METHODS, reference_agent.NAME]))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--splits", type=Path, default=splits.SPLITS)
    ap.add_argument("--answers", type=Path, default=splits.ANSWERS)
    ap.add_argument("--blind", type=Path, default=splits.BLIND)
    ap.add_argument("--out", type=Path, default=PREDICTIONS)
    ap.add_argument("--report", type=Path, default=REPORT)
    ap.add_argument("--confirm-test", action="store_true",
                    help="bắt buộc với tập giữ kín test / generalization (chỉ chạy 1 lần)")
    ap.add_argument("--budget-usd-total", type=float, default=15.0,
                    help="trần tổng chi phí (USD) cả đợt; chạm trần thì dừng, mã thoát 5, không cập nhật report")
    ap.add_argument("--allow-mock", action="store_true",
                    help="cho phép method agent chạy stub mock khi thiếu LLM key (chỉ để thử đường ống, số không dùng)")
    ap.add_argument("--force-rerun", action="store_true", help="chạy lại tập giữ kín đã chạy (ghi lý do vào JOURNAL)")
    args = ap.parse_args(argv)
    problem = held_out_problem(args.split, args.method, args.out, confirm=args.confirm_test, limit=args.limit,
                               force_rerun=args.force_rerun)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    config = None
    if args.method in agent.METHODS:
        config = agent.default_config(args.method)
        print(f"agent: model = {config.model}")
        if config.model == "mock" and not args.allow_mock:
            print("Thiếu OPENAI_API_KEY: agent sẽ chạy stub mock. Điền .env hoặc thêm --allow-mock "
                  "nếu chỉ thử đường ống.", file=sys.stderr)
            return 3
    if config is not None:
        try:
            agent.require_knowledge(config)
        except baselines.SetupError as exc:
            print(f"Không chạy được '{args.method}': {exc}", file=sys.stderr)
            return 3
    ids = splits.load_split(args.split, args.splits)
    answers = splits.load_answers(args.answers, ids)
    try:
        path = run(args.split, args.method, answers=answers, blind=args.blind, out=args.out, limit=args.limit,
                   confirm=args.confirm_test, force_rerun=args.force_rerun,
                   budget_usd_total=args.budget_usd_total, config=config)
    except baselines.SetupError as exc:
        print(f"Không chạy được '{args.method}': {exc}", file=sys.stderr)
        return 3
    summary = json.loads(path.with_suffix(".summary.json").read_text(encoding="utf-8"))
    if summary["stopped"]:
        print(f"Đợt chạy dừng vì {summary['stopped']}: {summary['covered']}/{summary['n']} case, "
              f"{summary['cost_usd_total']} USD. Không cập nhật report; số liệu chưa đủ split.", file=sys.stderr)
        return 5
    if summary["errors"]:
        print(f"CẢNH BÁO: {summary['errors']}/{summary['n']} case lỗi kỹ thuật (tính là trượt), xem cột `error` "
              f"trong {path.name}", file=sys.stderr)
    warning = invalid_output_warning(summary)
    if warning:
        print(warning, file=sys.stderr)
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
