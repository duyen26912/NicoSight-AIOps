"""Regression offline trên recording live (MVP-22).

Chạy lại `diagnose()` trên mỗi `<incident_id>.json.gz` (ghi bởi backend khi đặt RECORDINGS_DIR) mà không cần
tiêm chaos lại. Dùng khi đổi prompt / BARO / rule: so với lúc chạy live và với lần chạy trước.

    python eval/live/regress.py eval/live/recordings/<đợt> [--labels labels.yaml] [--out kết_quả.json]
                                [--baseline kết_quả_trước.json] [--mock]

- `--labels`: YAML `{incident_id: {service, fault_type}}` (MVP-19 sinh từ nhãn tiêm). Có thì tính AC@1/AC@3
  theo định nghĩa ở eval/mvp_metrics.md; không có thì chỉ so với kết quả live đã ghi.
- `--mock`: không gọi LLM (chỉ kiểm tầng thống kê / pipeline). Mặc định dùng LLM thật nếu có API key.
- `--remap-severity`: đổi severity của alert Alertmanager trong recording ghi trước G5-37 sang mức của rule hiện tại
  (`G5_37_SEVERITY`), để đo ảnh hưởng của việc chia lại SEV0–SEV3 lên RCA mà không tiêm lại.
- Kiểm tra tất định: top-5 BARO khi replay phải trùng lúc live. Khác → in cảnh báo, exit code 1.

Lưu ý: các recording của đợt dev (MVP-20 đợt 1) được dùng để tune; không dùng chúng để báo số cuối.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agents.diagnose import DiagnoseConfig, diagnose  # noqa: E402
from src.datasources.recording import RecordedDataSource  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure import IN_PROCESS_FAULTS, NETWORK_FAULTS, action_appropriate  # noqa: E402  G5-19, một định nghĩa


# G5-37: mức của rule nhóm sau khi chia lại SEV0–SEV3 (infra/manifests/monitoring/rules-*.yaml, PRD 8.3).
# Rule không có ở đây giữ nguyên mức đã ghi. ServiceLatencyP99High tách theo service như trong rule.
G5_37_SEVERITY = {
    "FrontendHTTP5xxRateHigh": "critical",
    "FrontendErrorBudgetBurn": "critical",
    "ServiceErrorRateHigh": "error",
    "ContainerOOMKilled": "error",
    "PodNotReady": "error",
    "ServiceTrafficDrop": "warning",
    "ContainerMemoryNearLimit": "warning",
    "ContainerCPUThrottled": "warning",
    "PodRestarting": "warning",
}
LATENCY_SEV1_SERVICES = {"frontend", "checkoutservice"}


def remap_severity(alerts: list) -> list:
    out = []
    for a in alerts:
        sev = a.severity
        if a.source == "alertmanager":
            if a.name == "ServiceLatencyP99High":
                sev = "error" if a.service in LATENCY_SEV1_SERVICES else "warning"
            else:
                sev = G5_37_SEVERITY.get(a.name, sev)
        out.append(a if sev == a.severity else a.model_copy(update={"severity": sev}))
    return out


async def replay_one(path: Path, config: DiagnoseConfig, remap: bool = False) -> dict:
    ds = RecordedDataSource.load(path)
    live = ds.recorded_rca
    alerts = remap_severity(ds.alerts) if remap else ds.alerts
    rca = await diagnose(ds, incident_id=ds.incident_id, mode="live", window=ds.window(), alerts=alerts,
                         config=config)
    top5 = [s.service for s in rca.top5]
    live_top5 = [s.service for s in live.top5] if live else None
    return {
        "incident_id": ds.incident_id,
        "file": path.name,
        "root_cause": rca.root_cause,
        "fault_type": rca.fault_type,
        "confidence": rca.confidence,
        "uncertain_reason": rca.uncertain_reason,
        "top5": top5,
        "cost_usd": rca.cost_usd,
        "elapsed_s": rca.elapsed_s,
        "model": rca.model,
        "action": rca.recommendation.action if rca.recommendation else None,
        "action_target": rca.recommendation.target if rca.recommendation else None,
        "no_action": rca.no_action.reason if rca.no_action else None,
        "live": None if live is None else {
            "root_cause": live.root_cause, "fault_type": live.fault_type, "confidence": live.confidence,
            "top5": live_top5, "model": live.model,
        },
        "top5_matches_live": live_top5 is None or top5 == live_top5,
        "replay_hits": ds.hits,
        "replay_misses": len(ds.misses),
    }


def score(rows: list[dict], labels: dict[str, dict]) -> dict:
    """AC@k theo eval/mvp_metrics.md, chỉ trên incident có nhãn."""
    scored = [(r, labels[r["incident_id"]]) for r in rows if r["incident_id"] in labels]
    n = len(scored)
    if not n:
        return {"n": 0}

    def rate(pred) -> float:
        return round(sum(1 for r, lab in scored if pred(r, lab)) / n, 3)

    return {
        "n": n,
        "rca.ac1_service": rate(lambda r, lab: r["root_cause"] == lab["service"]),
        "rca.ac1_service_fault": rate(
            lambda r, lab: r["root_cause"] == lab["service"] and r["fault_type"] == lab.get("fault_type")
        ),
        "baro.ac1_service": rate(lambda r, lab: r["top5"][:1] == [lab["service"]]),
        "baro.ac3_service": rate(lambda r, lab: lab["service"] in r["top5"][:3]),
        "rca.uncertain_rate": rate(lambda r, lab: r["confidence"] == "uncertain"),
        **action_scores(scored),
    }


def action_scores(scored: list[tuple[dict, dict]]) -> dict:
    """G5-19 (eval/mvp_metrics.md): trên kết luận chắc, gợi ý có hợp loại lỗi đã tiêm không."""
    confident = [(r, lab) for r, lab in scored if r["confidence"] != "uncertain"]

    def rate(faults: frozenset[str]) -> float | None:
        xs = [action_appropriate(lab.get("fault_type"), r.get("action")) for r, lab in confident
              if lab.get("fault_type") in faults]
        return round(sum(xs) / len(xs), 3) if xs else None

    return {"action.appropriate_network": rate(NETWORK_FAULTS),
            "action.appropriate_in_process": rate(IN_PROCESS_FAULTS),
            "action.no_action_rate": round(sum(bool(r.get("no_action")) for r, _ in confident) / len(confident), 3)
            if confident else None}


def summarize(rows: list[dict], labels: dict[str, dict]) -> dict:
    costs = [r["cost_usd"] for r in rows]
    return {
        "n_recordings": len(rows),
        "top5_mismatch": [r["incident_id"] for r in rows if not r["top5_matches_live"]],
        "with_misses": [r["incident_id"] for r in rows if r["replay_misses"]],
        "conclusion_changed_vs_live": [
            r["incident_id"] for r in rows if r["live"] and r["live"]["root_cause"] != r["root_cause"]
        ],
        "cost.median_usd": round(statistics.median(costs), 4) if costs else None,
        "cost.max_usd": round(max(costs), 4) if costs else None,
        **score(rows, labels),
    }


def load_labels(path: Path | None) -> dict[str, dict]:
    if path is None:
        return {}
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def print_table(rows: list[dict], labels: dict, baseline: dict[str, dict]) -> None:
    print(f"{'incident':<16} {'nhãn':<24} {'live':<24} {'replay':<24} {'trước':<24} top5=live misses  gợi ý")
    for r in rows:
        lab = labels.get(r["incident_id"])
        live = r["live"] or {}
        prev = baseline.get(r["incident_id"], {})

        def fmt(svc, ft):
            return f"{svc or '-'}/{ft or '-'}"[:23]

        print(
            f"{r['incident_id']:<16} {fmt(lab and lab['service'], lab and lab.get('fault_type')):<24} "
            f"{fmt(live.get('root_cause'), live.get('fault_type')):<24} {fmt(r['root_cause'], r['fault_type']):<24} "
            f"{fmt(prev.get('root_cause'), prev.get('fault_type')) if prev else '':<24} "
            f"{'ok' if r['top5_matches_live'] else 'KHÁC':<9} {r['replay_misses']:<6} "
            f"{(r.get('action') or '') + (' ' + r['action_target'] if r.get('action_target') else '') or 'no_action:' + str(r.get('no_action'))}"
        )


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recordings", type=Path, help="Thư mục chứa *.json.gz")
    ap.add_argument("--labels", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--baseline", type=Path, help="File --out của lần chạy trước, để so before/after")
    ap.add_argument("--mock", action="store_true", help="Không gọi LLM")
    ap.add_argument("--remap-severity", action="store_true", help="G5-37: severity alert theo rule hiện tại")
    args = ap.parse_args(argv)

    files = sorted(args.recordings.glob("*.json.gz"))
    if not files:
        print(f"Không có recording trong {args.recordings}", file=sys.stderr)
        return 2
    config = DiagnoseConfig(model="mock") if args.mock else DiagnoseConfig.from_settings()
    labels = load_labels(args.labels)
    baseline = {}
    if args.baseline:
        baseline = {r["incident_id"]: r for r in json.loads(args.baseline.read_text(encoding="utf-8"))["rows"]}

    rows = [await replay_one(f, config, args.remap_severity) for f in files]
    summary = summarize(rows, labels)
    print_table(rows, labels, baseline)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps({"model": config.model, "remap_severity": args.remap_severity, "summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if summary["top5_mismatch"]:
        print(f"CẢNH BÁO: top-5 khác lúc live ở {summary['top5_mismatch']} (tầng thống kê không tất định?)",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
