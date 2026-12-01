"""Harness so sánh investigator (G4-02.4): chạy `single` và `react` trên CÙNG tập case → bảng số cho quyết định 03/12.

    python eval/bench/compare.py --split dev --investigators single,react
    python eval/bench/compare.py --split dev --investigators single,react --mock-llm --limit 3   # thử đường ống
    python eval/bench/compare.py --recordings eval/live/recordings/<đợt> --labels nhãn.yaml [--mock-llm]

Dùng lại máy chấm sẵn có (`metrics.py`, `stats.py`, `run_bench.run`), không có bộ chấm mới. Mỗi investigator chạy như
method `agent-<tên>` của run_bench (cùng thứ tự case `sorted(case_id)`, cùng trần chi phí), file predictions / rca /
summary của từng bản và bảng so sánh ghi vào `eval/results/compare/<split>-<UTC ts>/` (không đụng
`eval/predictions/` hay bảng của report.md).

Cột: AC@1, AC@3 (mức service), AC@1 service + fault type (mức indicator của RCAEval), CI 95% bootstrap, output hợp
lệ, grounding, path hợp lệ, % uncertain, chi phí median / max, thời gian median / p90, số vòng LLM median, số tool
call (median / tổng / bị từ chối). So cặp với investigator đầu danh sách: McNemar exact trên AC@1 và AC@1 + fault
type, CI bootstrap ghép cặp của chênh lệch. Với ~30 case, chênh < ~12 điểm % không coi là hơn.

Chặn ở code: `--split test` / `generalization` bị từ chối trước 10/12/2026 (luật Test chạy 1 lần sau freeze), sau
mốc đó vẫn cần `--confirm-test`. `--mock-llm`: LLM giả xác định (`mock_llm.py`), số KHÔNG dùng cho quyết định.

Mã thoát: 0 ok, 2 bị chặn, 3 thiếu môi trường (không có LLM key mà không `--mock-llm`), 5 dừng vì trần chi phí.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import statistics
import sys
from datetime import UTC, date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent  # noqa: E402
import baselines  # noqa: E402
import metrics  # noqa: E402
import run_bench  # noqa: E402
import splits  # noqa: E402
import stats  # noqa: E402

RESULTS = ROOT / "eval/results/compare"
TEST_UNLOCK = date(2026, 12, 10)  # Test chính chạy 1 lần sau freeze agent (09/12)
INVESTIGATORS = ("single", "react")
MIN_DIFF = 0.12  # với ~30 case, chênh dưới ngưỡng này không coi là hơn (PRD §9)
LIVE_DATASET = "live"


# ---------------- chặn tập giữ kín ----------------
def held_out_refusal(split: str, *, confirm: bool, today: date | None = None) -> str | None:
    if split not in run_bench.HELD_OUT:
        return None
    today = today or datetime.now(UTC).date()
    if today < TEST_UNLOCK:
        return (f"Từ chối --split {split}: tập giữ kín chỉ chạy 1 lần sau khi freeze agent (từ {TEST_UNLOCK:%d/%m/%Y}). "
                "So sánh investigator chỉ làm trên dev.")
    if not confirm:
        return f"Tập {split} giữ kín: thêm --confirm-test nếu đúng là lần chạy chính thức."
    return None


# ---------------- cấu hình / investigator ----------------
def make_config(investigator: str, *, mock_llm: bool, max_iterations: int | None = None,
                tool_protocol: str | None = None, use_rag: bool = True):
    from src.agents.diagnose import DiagnoseConfig

    base = DiagnoseConfig(model="mock-llm") if mock_llm else agent.default_config()
    overrides: dict = {"investigator": investigator}
    if not use_rag:
        overrides["use_rag"] = False
    if max_iterations is not None:
        overrides["max_iterations"] = max_iterations
    if tool_protocol is not None:
        overrides["tool_protocol"] = tool_protocol
    return dataclasses.replace(base, **overrides)


def mock_investigator(investigator: str):
    from mock_llm import HeuristicLLM

    from src.agents.investigator import make_llm_investigator
    from src.agents.react_investigator import make_react_investigator

    llm = HeuristicLLM()
    return make_react_investigator(llm) if investigator == "react" else make_llm_investigator(llm)


# ---------------- recording live (thử harness trước khi có Dev) ----------------
def load_recording_answers(rec_dir: Path, labels: Path) -> dict[str, dict]:
    """Nhãn `{incident_id: {service, fault_type}}` (như eval/live/regress.py) hoặc `{incidents: [{incident_id, ...}]}`.
    Chỉ giữ incident có cả nhãn lẫn file recording."""
    import yaml

    doc = yaml.safe_load(labels.read_text(encoding="utf-8")) or {}
    items = doc.get("incidents") if isinstance(doc.get("incidents"), list) else [
        {"incident_id": k, **v} for k, v in doc.items() if isinstance(v, dict)]
    out = {}
    for it in items or []:
        cid = str(it.get("incident_id") or "")
        if cid and it.get("service") and (rec_dir / f"{cid}.json.gz").exists():
            out[cid] = {"case_id": cid, "dataset": LIVE_DATASET, "service": it["service"],
                        "fault": it.get("fault_type") or it.get("fault") or "unknown"}
    return out


def recording_method(rec_dir: Path, config):
    """Method cho run_bench.run: `case.name` là incident_id, đọc `<rec_dir>/<id>.json.gz` (diagnose mode live)."""

    def method(case: Path) -> baselines.CaseResult:
        import asyncio

        from src.agents.diagnose import diagnose
        from src.datasources.recording import RecordedDataSource

        ds = RecordedDataSource.load(rec_dir / f"{case.name}.json.gz")
        trace: list[dict] = []
        rca = asyncio.run(diagnose(ds, incident_id=ds.incident_id, mode="live", window=ds.window(), alerts=ds.alerts,
                                   config=config, investigator=agent._counting(agent._investigator(config), trace)))
        raw = rca.model_dump(mode="json")
        extra = agent.run_extra(rca, raw, trace, config) | {"replay_misses": len(ds.misses)}
        return baselines.CaseResult(ranks=metrics.agent_ranks(raw, LIVE_DATASET), extra=extra, raw=raw)

    return method


# ---------------- số liệu ----------------
def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _hits(preds: dict[str, list[str]], answers: dict[str, dict], k: int, level: str) -> list[bool] | None:
    try:
        return metrics.hits(preds, answers, k, level=level)
    except ValueError:  # không case nào chấm được ở mức này (vd. chỉ có RE3 / nhãn không có indicator)
        return None


def _rate(h: list[bool] | None) -> dict | None:
    if h is None:
        return None
    lo, hi = stats.bootstrap_ci(h)
    return {"value": sum(h) / len(h), "ci95": [lo, hi], "n": len(h)}


def _median(xs: list[float]) -> float | None:
    return statistics.median(xs) if xs else None


def investigator_stats(pred_path: Path, answers: dict[str, dict]) -> dict:
    rows = _read_jsonl(pred_path)
    side = {r["case_id"]: r.get("rca") for r in _read_jsonl(pred_path.with_suffix(".rca.jsonl"))}
    preds = {r["case_id"]: r["ranks"] for r in rows}
    answers = {c: a for c, a in answers.items() if c in preds}
    rcas = [side.get(c) for c in sorted(answers)]
    present = [r for r in rcas if r]
    quality = metrics.agent_quality(rcas)
    costs = [float(r.get("cost_usd") or 0.0) for r in present]
    times = [float(r.get("elapsed_s") or 0.0) for r in present]
    hit = {"ac@1": _hits(preds, answers, 1, "service"), "ac@3": _hits(preds, answers, 3, "service"),
           "ac@1_fault": _hits(preds, answers, 1, "indicator")}
    return {
        "n": len(answers),
        "errors": sum(1 for r in rows if r.get("error")),
        **{k: _rate(h) for k, h in hit.items()},
        "valid_outputs": quality["valid_outputs"],
        "grounding_mean": quality["grounding_mean"],
        "path_valid_rate": quality["path_valid_rate"],
        "uncertain_rate": (sum(1 for r in present if r.get("confidence") == "uncertain") / len(present)
                           if present else None),
        "uncertain_reasons": quality["uncertain_reasons"],
        "cost_usd": {"median": _median(costs), "max": max(costs) if costs else None, "total": round(sum(costs), 6)},
        "elapsed_s": {"median": _median(times), "p90": metrics.percentile(times, 0.9)},
        "iterations_median": _median([float(r.get("iterations") or 0) for r in rows]),
        "tool_calls": {"median": _median([float(r.get("tool_calls") or 0) for r in rows]),
                       "total": sum(int(r.get("tool_calls") or 0) for r in rows),
                       "refused_or_failed": sum(int(r.get("tool_errors") or 0) for r in rows)},
        "predictions": pred_path.name,
        "_hits": hit,
    }


def pair_stats(base: dict, other: dict) -> dict:
    """McNemar exact + CI bootstrap ghép cặp của chênh lệch (other − base) trên AC@1 và AC@1 + fault type."""
    out = {}
    for key in ("ac@1", "ac@1_fault"):
        a, b = base["_hits"][key], other["_hits"][key]
        if a is None or b is None or len(a) != len(b):
            out[key] = None
            continue
        diff = (sum(b) - sum(a)) / len(a)
        p = stats.mcnemar_exact(a, b)
        lo, hi = stats.paired_bootstrap_diff_ci(a, b)
        if abs(diff) < MIN_DIFF:
            verdict = f"không coi là khác (chênh < {MIN_DIFF:.0%} với n = {len(a)})"
        elif p < 0.05:
            verdict = "hơn" if diff > 0 else "kém"
        else:
            verdict = "chênh lớn nhưng chưa có ý nghĩa thống kê (p ≥ 0.05)"
        out[key] = {"diff": diff, "ci95": [lo, hi], "p_mcnemar": p,
                    "only_other": sum(1 for x, y in zip(a, b) if y and not x),
                    "only_base": sum(1 for x, y in zip(a, b) if x and not y), "verdict": verdict}
    return out


def decision_checks(single: dict, react: dict) -> list[tuple[str, bool | None]]:
    """Tiêu chí quyết định 03/12 (ticket G4-02), tính sẵn để đọc nhanh; người quyết vẫn đọc cả bảng."""

    def val(s: dict, k: str):
        return (s.get(k) or {}).get("value")

    def ge(x, y):
        return None if x is None or y is None else x >= y

    cost, p90 = react["cost_usd"]["median"], react["elapsed_s"]["p90"]
    return [
        ("AC@1 service + fault type: react ≥ single", ge(val(react, "ac@1_fault"), val(single, "ac@1_fault"))),
        ("AC@1 service: react ≥ single", ge(val(react, "ac@1"), val(single, "ac@1"))),
        ("Grounding: react không kém single", ge(react["grounding_mean"], single["grounding_mean"])),
        ("Chi phí median react ≤ 0,10 USD", None if cost is None else cost <= 0.10),
        ("Thời gian p90 react < 180 s", None if p90 is None else p90 < 180),
    ]


# ---------------- markdown ----------------
def _f(x, pct: bool = False) -> str:
    if x is None:
        return "—"
    return f"{x:.1%}" if pct else f"{x:.3f}"


def _ci(r: dict | None) -> str:
    return "—" if not r else f"{r['value']:.3f} [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}]"


def render_markdown(doc: dict) -> str:
    names = list(doc["investigators"])
    lines = [
        f"# So sánh investigator — {doc['source']} ({doc['created']})",
        "",
        f"Sinh bởi `eval/bench/compare.py`. git `{doc['git']}`, n = {doc['n']} case (thứ tự `sorted(case_id)`), "
        f"bootstrap seed 0, 10 000 lần.",
    ]
    if doc.get("mock_llm"):
        lines += ["", "> **LLM giả (`--mock-llm`)**: chỉ kiểm đường ống, số KHÔNG dùng cho quyết định 03/12."]
    lines += [
        "",
        "| Investigator | n | lỗi | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | % uncertain | "
        "cost median / max (USD) | thời gian median / p90 (s) | số vòng median | tool call median / tổng / từ chối |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name in names:
        s = doc["investigators"][name]
        c, t, tc = s["cost_usd"], s["elapsed_s"], s["tool_calls"]
        lines.append(
            f"| {name} | {s['n']} | {s['errors']} | {s['valid_outputs']}/{s['n']} | {_ci(s['ac@1'])} | {_ci(s['ac@3'])} | "
            f"{_ci(s['ac@1_fault'])} | {_f(s['grounding_mean'])} | {_f(s['path_valid_rate'])} | "
            f"{_f(s['uncertain_rate'], pct=True)} | {_f(c['median'])} / {_f(c['max'])} | "
            f"{_f(t['median'])} / {_f(t['p90'])} | {_f(s['iterations_median'])} | "
            f"{_f(tc['median'])} / {tc['total']} / {tc['refused_or_failed']} |")
    for other, pair in doc["pairs"].items():
        lines += ["", f"## {other} so với {names[0]} (ghép cặp)", "",
                  "| Chỉ số | chênh | CI 95% | p McNemar | chỉ đúng ở " + other + f" | chỉ đúng ở {names[0]} | kết luận |",
                  "|---|---|---|---|---|---|---|"]
        for key, label in (("ac@1", "AC@1 service"), ("ac@1_fault", "AC@1 service + fault type")):
            p = pair.get(key)
            if not p:
                lines.append(f"| {label} | — | — | — | — | — | không chấm được |")
                continue
            lines.append(f"| {label} | {p['diff']:+.3f} | [{p['ci95'][0]:+.2f}, {p['ci95'][1]:+.2f}] | "
                         f"{p['p_mcnemar']:.3f} | {p['only_other']} | {p['only_base']} | {p['verdict']} |")
    if doc.get("decision"):
        lines += ["", "## Tiêu chí quyết định 03/12 (tự tính)", ""]
        mark = {True: "đạt", False: "KHÔNG đạt", None: "chưa có số"}
        lines += [f"- {label}: **{mark[ok]}**" for label, ok in doc["decision"]]
    lines += ["", "## Cấu hình", "", "```json", json.dumps(doc["configs"], ensure_ascii=False, indent=2), "```", ""]
    return "\n".join(lines)


# ---------------- chạy ----------------
def compare(*, investigators: list[str], answers: dict[str, dict], out: Path, split: str, source: str,
            method_for, configs: dict, blind: Path, limit: int | None = None, budget_usd_total: float | None = None,
            confirm: bool = False, mock_llm: bool = False) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    results, remaining, stopped = {}, budget_usd_total, None
    for name in investigators:
        path = run_bench.run(split, f"agent-{name}", answers=answers, blind=blind, out=out, limit=limit,
                             confirm=confirm, fn=method_for(name), raw=True, budget_usd_total=remaining,
                             meta=agent.run_meta(configs[name]))
        summary = json.loads(path.with_suffix(".summary.json").read_text(encoding="utf-8"))
        ids = sorted(answers)[:limit] if limit is not None else sorted(answers)
        results[name] = investigator_stats(path, {c: answers[c] for c in ids})
        if remaining is not None:
            remaining = max(0.0, remaining - summary["cost_usd_total"])
        if summary.get("stopped"):
            stopped = f"{name}: {summary['stopped']}"
            break
    agent.flush()
    base = investigators[0]
    doc = {
        "source": source,
        "split": split,
        "created": datetime.now(UTC).strftime("%Y%m%dT%H%M%S"),
        "git": run_bench.git_hash(),
        "n": len(sorted(answers)[:limit] if limit is not None else answers),
        "limit": limit,
        "mock_llm": mock_llm,
        "stopped": stopped,
        "investigators": results,
        "pairs": {n: pair_stats(results[base], results[n]) for n in results if n != base},
        "decision": (decision_checks(results["single"], results["react"])
                     if {"single", "react"} <= set(results) else None),
        "configs": {n: dataclasses.asdict(configs[n]) for n in investigators},
        "prompts_sha256": agent.run_meta(configs[base])["prompts_sha256"],
    }
    clean = json.loads(json.dumps(doc, default=str))
    for s in clean["investigators"].values():
        s.pop("_hits", None)
    (out / "compare.json").write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                                      newline="\n")
    (out / "compare.md").write_text(render_markdown(doc), encoding="utf-8", newline="\n")
    return doc


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows (cp1252) không in được tiếng Việt
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--split", choices=splits.SPLIT_NAMES)
    src.add_argument("--recordings", type=Path, help="thư mục *.json.gz recording live (cần --labels)")
    ap.add_argument("--labels", type=Path, help="nhãn incident cho --recordings")
    ap.add_argument("--investigators", default=",".join(INVESTIGATORS),
                    help="danh sách cách nhau bởi dấu phẩy; bản đầu là mốc so cặp (mặc định single,react)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--mock-llm", action="store_true", help="LLM giả xác định: chỉ kiểm đường ống, số không dùng")
    ap.add_argument("--max-iterations", type=int, help="ghi đè DiagnoseConfig.max_iterations cho mọi bản")
    ap.add_argument("--tool-protocol", choices=("json", "native"))
    ap.add_argument("--no-rag", action="store_true", help="tắt RAG cho mọi bản (ablation, như method agent-norag)")
    ap.add_argument("--budget-usd-total", type=float, default=15.0, help="trần tổng chi phí của mọi bản cộng lại")
    ap.add_argument("--splits", type=Path, default=splits.SPLITS)
    ap.add_argument("--answers", type=Path, default=splits.ANSWERS)
    ap.add_argument("--blind", type=Path, default=splits.BLIND)
    ap.add_argument("--out", type=Path, default=RESULTS)
    ap.add_argument("--confirm-test", action="store_true")
    args = ap.parse_args(argv)

    names = [n.strip() for n in args.investigators.split(",") if n.strip()]
    if not names or len(set(names)) != len(names) or set(names) - set(INVESTIGATORS):
        print(f"--investigators phải là các tên khác nhau trong {INVESTIGATORS}", file=sys.stderr)
        return 2
    if args.split:
        problem = held_out_refusal(args.split, confirm=args.confirm_test)
        if problem:
            print(problem, file=sys.stderr)
            return 2
    configs = {n: make_config(n, mock_llm=args.mock_llm, max_iterations=args.max_iterations,
                              tool_protocol=args.tool_protocol, use_rag=not args.no_rag) for n in names}
    if not args.mock_llm and any(c.model == "mock" for c in configs.values()):
        print("Thiếu OPENAI_API_KEY / cấu hình LiteLLM. Điền .env, hoặc --mock-llm nếu chỉ thử đường ống.",
              file=sys.stderr)
        return 3
    if not args.mock_llm:  # như run_bench: RAG bật mà kho trống / không vào được DB → không ra số "có RAG" giả
        try:
            for c in configs.values():
                agent.require_knowledge(c)
        except Exception as exc:  # noqa: BLE001  SetupError hoặc lỗi kết nối DB
            print(f"Không chạy được so sánh có RAG: {exc}. Sửa DATABASE_URL / nạp kho, hoặc --no-rag.",
                  file=sys.stderr)
            return 3

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    if args.recordings:
        if not args.labels:
            print("--recordings cần --labels", file=sys.stderr)
            return 2
        answers = load_recording_answers(args.recordings, args.labels)
        if not answers:
            print(f"Không có incident nào vừa có nhãn vừa có recording trong {args.recordings}", file=sys.stderr)
            return 2
        split, source, out = "recordings", f"recording {args.recordings.name}", args.out / f"recordings-{stamp}"

        def base_method(name):
            return recording_method(args.recordings, configs[name])
    else:
        ids = splits.load_split(args.split, args.splits)
        answers = splits.load_answers(args.answers, ids)
        split, source, out = args.split, f"RCAEval {args.split}", args.out / f"{args.split}-{stamp}"

        def base_method(name):
            return agent.make_method(split=args.split, config=configs[name])

    def method_for(name):
        method = base_method(name)
        if not args.mock_llm:
            return method
        inv = mock_investigator(name)

        def with_mock(case):
            agent.INVESTIGATOR = inv
            try:
                return method(case)
            finally:
                agent.INVESTIGATOR = None

        return with_mock

    doc = compare(investigators=names, answers=answers, out=out, split=split, source=source, method_for=method_for,
                  configs=configs, blind=args.blind, limit=args.limit, budget_usd_total=args.budget_usd_total,
                  confirm=args.confirm_test, mock_llm=args.mock_llm)
    print(render_markdown(doc))
    print(f"\nkết quả: {out / 'compare.json'}, {out / 'compare.md'}")
    return 5 if doc["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
