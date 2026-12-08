"""Smoke test đọc dữ liệu Generalization (G6-19): đường chạy bench không gọi LLM, không đọc đáp án.

Mục đích: bắt lỗi định dạng (đọc metrics / logs / traces, dựng topology, xếp hạng, tool chỉ đọc) trên RE2-TT, RE3-OB
TRƯỚC lượt Test chính thức, vì một case vỡ là một output không hợp lệ (mục tiêu ≥ 95%). Không phải tinh chỉnh:

- Không đọc `data/rcaeval/answers/` hay `inject_time`: case ID lấy từ `eval/splits/rcaeval.json`, bộ dữ liệu suy ra
  từ tiền tố case ID, thư mục case là đề mù.
- Không gọi LLM: investigator giả gọi mọi tool chỉ đọc (trừ RAG) với từng nghi phạm trong top-5, rồi trả ranking
  thống kê nguyên trạng. Không có gì để so với đáp án.
- Chỉ in thông số cấu trúc: lỗi hay không, có file nào, số service / cạnh topology / nghi phạm, tool lỗi theo tên,
  output có hợp lệ theo `metrics.is_valid_output`, thời gian. KHÔNG in tên nghi phạm, ranking hay root cause.

    python scripts/smoke_generalization.py [--split generalization] [--blind data/rcaeval/blind] [--out file.json]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval/bench"))

# Tool chỉ đọc gọi theo service; search_knowledge (RAG, cần DB) và get_recent_changes (replay không có) bỏ qua.
SERVICE_TOOLS = ("get_golden_signals", "get_resources", "get_pod_status", "get_error_logs", "get_traces",
                 "get_neighbors", "get_edge_errors")


def dataset_of(case_id: str) -> str:
    """`re2-tt-0001` → `re2-tt` (không cần đáp án)."""
    return case_id.rsplit("-", 1)[0]


def probe_investigator(stats: dict):
    """Investigator giả: gọi tool, đếm lỗi; trả ranking thống kê của chính pipeline (không đổi thứ tự)."""
    from src.agents.tools.observability import run_tool
    from src.models.rca import RunResult

    async def inv(ctx) -> RunResult:
        import asyncio

        stats["graph_nodes"] = len(ctx.graph.nodes)
        stats["graph_edges"] = len(ctx.graph.edges)
        stats["suspects"] = len(ctx.top5)
        evidence: list[str] = []
        for s in ctx.top5:
            for name in SERVICE_TOOLS:
                res = await asyncio.to_thread(run_tool, ctx, name, {"service": s.service})
                stats["tool_calls"][name] += 1
                if not res.ok:
                    stats["tool_errors"][f"{name}:{res.error}"] += 1
                    if res.error == "source_error":
                        stats["source_error_samples"].append(f"{name}: {res.content[:160]}")
                evidence += res.evidence_ids
        ranking = [s.service for s in ctx.top5]
        root = ranking[0] if ranking else None
        return RunResult(ranking=ranking, root_cause=root, propagation_path=[root] if root else [],
                         evidence_ids=evidence[:10])

    return inv


def run_case(case: Path) -> dict:
    import agent
    from src.agents.diagnose import DiagnoseConfig

    stats: dict = {"tool_calls": Counter(), "tool_errors": Counter(), "source_error_samples": []}
    task = json.loads((case / "task.json").read_text(encoding="utf-8"))
    row: dict = {"case_id": case.name, "dataset": task.get("dataset"),
                 "files": sorted(p.name for p in case.iterdir() if p.is_file() and p.name != "task.json")}
    agent.INVESTIGATOR = probe_investigator(stats)
    t0 = time.monotonic()
    try:
        res = agent.make_method(split="generalization", config=DiagnoseConfig(use_rag=False))(case)
        row |= {"ok": True, "valid": res.extra["valid"], "uncertain_reason": res.extra["uncertain_reason"],
                "app_profile": res.extra["app_profile"], "ranks_len": len(res.ranks)}
    except Exception as exc:  # noqa: BLE001 — smoke test: ghi lỗi, chạy tiếp
        row |= {"ok": False, "valid": False, "exception": f"{type(exc).__name__}: {str(exc)[:200]}"}
    finally:
        agent.INVESTIGATOR = None
    row["elapsed_s"] = round(time.monotonic() - t0, 2)
    row |= {k: (dict(v) if isinstance(v, Counter) else v) for k, v in stats.items()}
    row["source_error_samples"] = row["source_error_samples"][:3]
    return row


def summarize(rows: list[dict]) -> dict:
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["dataset"] or "?"].append(r)
    out = {}
    for ds, rs in sorted(by.items()):
        el = sorted(r["elapsed_s"] for r in rs)
        tool_err: Counter = Counter()
        for r in rs:
            tool_err.update(r.get("tool_errors") or {})
        out[ds] = {
            "n": len(rs), "exceptions": sum(not r["ok"] for r in rs), "valid": sum(bool(r["valid"]) for r in rs),
            "uncertain_reasons": dict(Counter(r.get("uncertain_reason") for r in rs if r.get("uncertain_reason"))),
            "app_profile": sorted({r.get("app_profile") for r in rs if r.get("app_profile")}),
            "files": dict(Counter(f for r in rs for f in r["files"])),
            "graph_edges_min_median_max": _mmm([r.get("graph_edges", 0) for r in rs]),
            "suspects_min": min((r.get("suspects", 0) for r in rs), default=0),
            "tool_errors": dict(tool_err),
            "elapsed_s_median_max": [el[len(el) // 2], el[-1]] if el else None,
        }
    return out


def _mmm(xs: list[int]) -> list[int]:
    xs = sorted(xs)
    return [xs[0], xs[len(xs) // 2], xs[-1]] if xs else []


def main() -> int:
    from splits import load_split

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", default="generalization")
    ap.add_argument("--blind", type=Path, default=ROOT / "data/rcaeval/blind")
    ap.add_argument("--out", type=Path, help="ghi từng case (JSON) ra file này")
    args = ap.parse_args()

    rows = []
    for cid in sorted(load_split(args.split)):
        rows.append(run_case(args.blind / dataset_of(cid) / "cases" / cid))
        r = rows[-1]
        print(f"{cid}: ok={r['ok']} valid={r['valid']} edges={r.get('graph_edges')} suspects={r.get('suspects')} "
              f"tool_err={sum((r.get('tool_errors') or {}).values())} {r['elapsed_s']}s"
              + (f" {r['exception']}" if not r["ok"] else ""), flush=True)
    summary = summarize(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.out:
        args.out.write_text(json.dumps({"summary": summary, "cases": rows}, ensure_ascii=False, indent=1))
    return 0 if all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
