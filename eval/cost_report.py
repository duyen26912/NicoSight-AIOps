"""Báo cáo Cost & Performance cho eval/results/report.md (G5-14).

Script 100% offline (chỉ stdlib + PyYAML; tái sử dụng `eval.bench.metrics.percentile`),
tổng hợp 5 nguồn dữ liệu và sinh khối giữa `<!-- COST:BEGIN -->` / `<!-- COST:END -->`:
1. FinOps `llm_usage` (G5-02): snapshot JSON từ `GET /api/v1/finops/summary` (testing, user tự export).
2. Bench Track A (`eval/predictions/*.summary.json`, `eval/results/g4-*`, `g5-*`): chi phí / thời gian mỗi lần chẩn đoán.
3. Live Track C (`eval/live/runs/*`): tách rõ đơn vị *mỗi incident* và *mỗi lỗi tiêm*, kèm timeline chặng.
4. Eval Chat (G4-22, `eval/results/chat_eval_live.jsonl`): tách nhóm đúng việc (n=13), toàn bộ (n=24), gọi LLM (n=22).
5. Langfuse spans (`--langfuse-json`, user tự export & đã lọc input/output/trace_url): phân rã 6 chặng không chồng lấn.

Không nối DB, không gọi mạng, không đọc Secret k3s, không dùng `datetime.now()` để đảm bảo idempotent 0-byte diff.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from eval.bench.metrics import percentile  # noqa: E402

BEGIN_MARKER = "<!-- COST:BEGIN -->"
END_MARKER = "<!-- COST:END -->"

DAYS_PER_MONTH = 30
ON_TASK_CHAT_GROUPS = frozenset({"scope", "write", "grounded"})
MOCK_MODELS = frozenset({"mock", "mock-llm"})
WRAPPER_SPANS = frozenset({"diagnose", "investigate", "propose"})

# Hằng cấu hình mặc định khớp src/config.py và src/agents/diagnose.py
DEFAULT_RCA_TARGET_MEDIAN_USD = 0.10
DEFAULT_RCA_HARD_CAP_USD = 1.00
DEFAULT_CHAT_BUDGET_USD = 0.05
DEFAULT_CHAT_DAILY_BUDGET_USD = 0.50
DEFAULT_LLM_DAILY_BUDGET_USD = 2.00
DEFAULT_LIVE_DIAG_MEDIAN_S = 120.0
DEFAULT_LIVE_DIAG_MAX_S = 180.0
DEFAULT_CHAT_LAT_P90_S = 30.0
RAG_INGEST_ONE_TIME_USD = 0.0007


@dataclasses.dataclass(frozen=True)
class Stats:
    n: int
    total: float
    mean: float | None
    p50: float | None
    p90: float | None
    max: float | None


@dataclasses.dataclass(frozen=True)
class Thresholds:
    rca_median_usd: float = DEFAULT_RCA_TARGET_MEDIAN_USD
    rca_max_usd: float = DEFAULT_RCA_HARD_CAP_USD
    chat_p90_usd: float = DEFAULT_CHAT_BUDGET_USD
    chat_daily_usd: float = DEFAULT_CHAT_DAILY_BUDGET_USD
    llm_daily_usd: float = DEFAULT_LLM_DAILY_BUDGET_USD
    live_diag_median_s: float = DEFAULT_LIVE_DIAG_MEDIAN_S
    live_diag_max_s: float = DEFAULT_LIVE_DIAG_MAX_S
    chat_lat_p90_s: float = DEFAULT_CHAT_LAT_P90_S


@dataclasses.dataclass(frozen=True)
class BenchRun:
    key: str
    label: str
    category: str  # "report" | "dev"
    split: str
    method: str
    investigator: str
    use_rag: bool | None
    model: str
    git: str
    git_dirty: bool
    git_unusual: bool
    created: str
    source_path: str
    n: int
    errors: int
    timeouts: int
    cost: Stats
    elapsed_s: Stats
    iterations_median: float | None = None
    tool_calls_median: float | None = None
    tokens_p50: float | None = None
    tokens_p90: float | None = None


@dataclasses.dataclass(frozen=True)
class LiveBatch:
    batch: str
    purpose: str
    result: str
    category: str  # "report" | "dev"
    n_injections: int
    n_incidents: int
    incidents_per_injection: float
    cost_per_incident: Stats
    cost_per_injection: Stats
    diagnosis_s: Stats
    rca_elapsed_s: Stats
    measure_p90_s: float | None
    stages_median_s: dict[str, float | None]
    iterations_p50: float | None
    tokens_p50: float | None
    tokens_p90: float | None
    latest_at: str


@dataclasses.dataclass(frozen=True)
class ChatEvalReport:
    model: str
    run_at: str
    case_errors: int
    all_cases: Stats
    all_latency_s: Stats
    on_task: Stats
    on_task_latency_s: Stats
    llm_only: Stats
    llm_only_latency_s: Stats
    scope_only: Stats
    total_llm_calls: int


@dataclasses.dataclass(frozen=True)
class FinOpsGroup:
    key: str
    cost_usd: float
    calls: int
    failed_calls: int
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int


@dataclasses.dataclass(frozen=True)
class FinOpsDay:
    date: str
    cost_usd: float
    calls: int
    by_component: dict[str, float]


@dataclasses.dataclass(frozen=True)
class FinOpsReport:
    source_label: str
    generated_at: str
    start: str
    end: str
    days: int
    storage: str
    unrecorded_events: int
    totals: FinOpsGroup
    by_day: list[FinOpsDay]
    by_component: list[FinOpsGroup]
    by_kind: list[FinOpsGroup]
    by_model: list[FinOpsGroup]
    per_incident_usd: dict[str, float | int]
    per_chat_question_usd: dict[str, float | int]
    llm_latency_ms: dict[str, float | int]
    rca_mean_per_incident: float | None
    warnings: list[str]


@dataclasses.dataclass(frozen=True)
class StageBucketStats:
    name: str
    p50_s: float | None
    p90_s: float | None
    share_pct: float


@dataclasses.dataclass(frozen=True)
class LangfuseStageReport:
    source: str
    exported_at: str
    n_traces: int
    batches: list[str]
    total_s: Stats
    llm_calls_p50: float | None
    buckets: list[StageBucketStats]


@dataclasses.dataclass(frozen=True)
class ProjectionRow:
    rca_label: str
    rca_unit_note: str
    n_per_day: float
    m_per_day: float
    diagnoses_per_fault: float
    monthly_mean_usd: float
    monthly_p90_usd: float
    monthly_hard_cap_usd: float
    daily_mean_usd: float
    daily_p90_usd: float


def compute_stats(xs: list[float]) -> Stats:
    """Tính thống kê phân vị nearest-rank dùng chung `eval.bench.metrics.percentile`."""
    vals = [float(x) for x in xs if x is not None]
    if not vals:
        return Stats(n=0, total=0.0, mean=None, p50=None, p90=None, max=None)
    total = sum(vals)
    return Stats(
        n=len(vals),
        total=round(total, 8),
        mean=total / len(vals),
        p50=percentile(vals, 0.5),
        p90=percentile(vals, 0.9),
        max=max(vals),
    )


def _fmt_usd(val: float | None, *, allow_micro: bool = True) -> str:
    if val is None:
        return "—"
    if val == 0.0:
        return "$0.0000"
    if allow_micro and abs(val) < 0.001:
        return f"${val:.6f}"
    if abs(val) < 10.0:
        return f"${val:.4f}"
    return f"${val:.2f}"


def _fmt_sec(val: float | None) -> str:
    if val is None:
        return "—"
    return f"{val:.1f} s"


def _fmt_int(val: int | float | None) -> str:
    if val is None:
        return "—"
    return f"{int(round(val)):,}"


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts or not isinstance(ts, str):
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def load_thresholds(root: Path) -> Thresholds:
    path = root / "eval" / "thresholds.yaml"
    if not path.exists():
        return Thresholds()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    live = raw.get("live") or {}
    chat = raw.get("chat_live") or {}

    def _v(section: dict[str, Any], key: str, default: float) -> float:
        item = section.get(key)
        if isinstance(item, dict) and item.get("value") is not None:
            return float(item["value"])
        return default

    return Thresholds(
        rca_median_usd=_v(live, "cost.median_usd", DEFAULT_RCA_TARGET_MEDIAN_USD),
        rca_max_usd=_v(live, "cost.max_usd", DEFAULT_RCA_HARD_CAP_USD),
        chat_p90_usd=_v(chat, "chat.cost_p90_usd", DEFAULT_CHAT_BUDGET_USD),
        chat_daily_usd=DEFAULT_CHAT_DAILY_BUDGET_USD,
        llm_daily_usd=DEFAULT_LLM_DAILY_BUDGET_USD,
        live_diag_median_s=_v(live, "latency.diagnosis_median_s", DEFAULT_LIVE_DIAG_MEDIAN_S),
        live_diag_max_s=_v(live, "latency.diagnosis_max_s", DEFAULT_LIVE_DIAG_MAX_S),
        chat_lat_p90_s=_v(chat, "chat.latency_p90_s", DEFAULT_CHAT_LAT_P90_S),
    )


def _is_valid_bench_summary(data: dict[str, Any]) -> bool:
    if not isinstance(data.get("agent"), dict):
        return False
    if data.get("limit") is not None or data.get("stopped") is not None:
        return False
    cfg = data.get("config") or {}
    model = str(cfg.get("model") or "").strip().lower()
    if not model or model in MOCK_MODELS or model.endswith(":free"):
        return False
    return True


def _infer_investigator(method: str, cfg: dict[str, Any]) -> str:
    inv = cfg.get("investigator")
    if inv:
        return str(inv)
    if "react" in method:
        return "react"
    return "single"


def _load_bench_extras(summary_path: Path, investigator: str) -> tuple[float | None, float | None, float | None, float | None]:
    """Đọc số vòng / tool / token (nếu có) từ `.rca.jsonl` và `compare.json` cùng thư mục."""
    stem = summary_path.name[: -len(".summary.json")]
    rca_path = summary_path.with_name(f"{stem}.rca.jsonl")
    compare_path = summary_path.parent / "compare.json"

    iters_list: list[float] = []
    tokens_list: list[float] = []
    if rca_path.exists():
        for row in _read_jsonl(rca_path):
            rca = row.get("rca") if isinstance(row.get("rca"), dict) else row
            runs = rca.get("runs") or []
            if runs and isinstance(runs[0], dict):
                if runs[0].get("iterations") is not None:
                    iters_list.append(float(runs[0]["iterations"]))
                if runs[0].get("tokens") is not None:
                    tokens_list.append(float(runs[0]["tokens"]))

    iters_med = percentile(iters_list, 0.5) if iters_list else None
    tokens_p50 = percentile(tokens_list, 0.5) if tokens_list else None
    tokens_p90 = percentile(tokens_list, 0.9) if tokens_list else None
    tool_med: float | None = None

    if compare_path.exists():
        cmp_data = _read_json(compare_path)
        inv_entry = (cmp_data.get("investigators") or {}).get(investigator)
        if isinstance(inv_entry, dict):
            if iters_med is None and inv_entry.get("iterations_median") is not None:
                iters_med = float(inv_entry["iterations_median"])
            tc = inv_entry.get("tool_calls") or {}
            if tc.get("median") is not None:
                tool_med = float(tc["median"])

    return iters_med, tool_med, tokens_p50, tokens_p90


def _parse_bench_summary(summary_path: Path, root: Path, source_group: str) -> BenchRun | None:
    data = _read_json(summary_path)
    if not _is_valid_bench_summary(data):
        return None

    split = str(data.get("split") or "")
    method = str(data.get("method") or "")
    cfg = data.get("config") or {}
    model = str(cfg.get("model") or "")
    investigator = _infer_investigator(method, cfg)
    use_rag = cfg.get("use_rag")
    if isinstance(use_rag, bool):
        rag_flag: bool | None = use_rag
    else:
        rag_flag = None
    git = str(data.get("git") or "")
    git_dirty = git.endswith("-dirty")
    git_unusual = (not git_dirty) and bool(git) and len(git) != 7
    created = str(data.get("created") or "")

    agent = data["agent"]
    reasons = agent.get("uncertain_reasons") or {}
    timeouts = int(reasons.get("timeout") or 0)
    n_expected = int(agent.get("n") or 0)

    stem = summary_path.name[: -len(".summary.json")]
    jsonl_path = summary_path.with_name(f"{stem}.jsonl")
    errors = 0
    if jsonl_path.exists():
        rows = _read_jsonl(jsonl_path)
        costs: list[float] = []
        elapseds: list[float] = []
        for r in rows:
            if r.get("error"):
                errors += 1
                continue
            if r.get("cost_usd") is not None:
                costs.append(float(r["cost_usd"]))
            if r.get("elapsed_s") is not None:
                elapseds.append(float(r["elapsed_s"]))
        cost_stats = compute_stats(costs)
        elapsed_stats = compute_stats(elapseds)
        n_actual = len(rows) or n_expected
    else:
        c_dict = agent.get("cost_usd") or {}
        e_dict = agent.get("elapsed_s") or {}
        c_tot = float(c_dict.get("total") or 0.0)
        e_tot = float(e_dict.get("total") or 0.0)
        cost_stats = Stats(
            n=n_expected,
            total=c_tot,
            mean=(c_tot / n_expected) if n_expected else None,
            p50=c_dict.get("p50"),
            p90=c_dict.get("p90"),
            max=None,
        )
        elapsed_stats = Stats(
            n=n_expected,
            total=e_tot,
            mean=(e_tot / n_expected) if n_expected else None,
            p50=e_dict.get("p50"),
            p90=e_dict.get("p90"),
            max=None,
        )
        n_actual = n_expected

    iters_med, tool_med, tokens_p50, tokens_p90 = _load_bench_extras(summary_path, investigator)
    category = "report" if split in ("test", "generalization") else "dev"
    rel = summary_path.relative_to(root).as_posix()
    key = f"{source_group}:{split}:{method}:{investigator}"
    if source_group == "predictions":
        label = f"{split} / {method} ({investigator})"
    else:
        label = f"{source_group} ({split} / {investigator})"

    return BenchRun(
        key=key,
        label=label,
        category=category,
        split=split,
        method=method,
        investigator=investigator,
        use_rag=rag_flag,
        model=model,
        git=git,
        git_dirty=git_dirty,
        git_unusual=git_unusual,
        created=created,
        source_path=rel,
        n=n_actual,
        errors=errors,
        timeouts=timeouts,
        cost=cost_stats,
        elapsed_s=elapsed_stats,
        iterations_median=iters_med,
        tool_calls_median=tool_med,
        tokens_p50=tokens_p50,
        tokens_p90=tokens_p90,
    )


def load_bench_runs(root: Path) -> list[BenchRun]:
    """Đọc `eval/predictions/*.summary.json` (lượt mới nhất mỗi `(split, method)`) và `eval/results/g4-*`, `g5-*`."""
    latest_pred: dict[tuple[str, str], BenchRun] = {}
    pred_dir = root / "eval" / "predictions"
    if pred_dir.exists():
        for path in sorted(pred_dir.glob("*.summary.json")):
            run = _parse_bench_summary(path, root, "predictions")
            if run is None:
                continue
            k = (run.split, run.method)
            prev = latest_pred.get(k)
            if prev is None or run.created >= prev.created:
                latest_pred[k] = run

    extra_latest: dict[tuple[str, str, str], BenchRun] = {}
    results_dir = root / "eval" / "results"
    if results_dir.exists():
        for prefix in ("g4-*", "g5-*"):
            for group_dir in sorted(results_dir.glob(prefix)):
                if not group_dir.is_dir():
                    continue
                for path in sorted(group_dir.rglob("*.summary.json")):
                    run = _parse_bench_summary(path, root, group_dir.name)
                    if run is None:
                        continue
                    k = (group_dir.name, run.split, run.investigator)
                    prev = extra_latest.get(k)
                    if prev is None or run.created >= prev.created:
                        extra_latest[k] = run

    runs = list(latest_pred.values()) + list(extra_latest.values())
    order_cat = {"report": 0, "dev": 1}
    order_split = {"test": 0, "generalization": 1, "dev": 2, "train": 3}
    runs.sort(key=lambda r: (order_cat.get(r.category, 9), order_split.get(r.split, 9), r.created, r.label))
    return runs


def _extract_queue_to_diagnose_s(timeline: list[dict[str, Any]]) -> float | None:
    opened_at: datetime | None = None
    started_at: datetime | None = None
    for ev in timeline:
        kind = ev.get("kind") or ev.get("event")
        at = _parse_iso(ev.get("at"))
        if kind == "incident_opened" and opened_at is None:
            opened_at = at
        elif kind == "diagnosis_started" and started_at is None:
            started_at = at
    if opened_at is not None and started_at is not None:
        return max(0.0, (started_at - opened_at).total_seconds())
    return None


def load_live_batches(root: Path) -> list[LiveBatch]:
    """Đọc các đợt live (`eval/live/runs/*`), tách rõ đơn vị mỗi incident và mỗi lỗi tiêm."""
    runs_dir = root / "eval" / "live" / "runs"
    if not runs_dir.exists():
        return []

    batches: list[LiveBatch] = []
    for batch_dir in sorted(runs_dir.iterdir()):
        if not batch_dir.is_dir():
            continue
        score_path = batch_dir / "score.json"
        if not score_path.exists():
            continue
        score = _read_json(score_path)
        rows = score.get("rows")
        if not isinstance(rows, list) or not rows:
            continue

        plan_path = batch_dir / "plan.yaml"
        purpose = "dev"
        if plan_path.exists():
            plan = yaml.safe_load(plan_path.read_text(encoding="utf-8")) or {}
            purpose = str(plan.get("purpose") or "dev")

        result = str(score.get("result") or "")
        category = "report" if (purpose == "report" and result != "INSUFFICIENT") else "dev"

        valid_rows = [r for r in rows if r.get("excluded") is None and (r.get("n_incidents") or 0) > 0]
        if not valid_rows:
            continue

        diag_s_list: list[float] = []
        alert_s_list: list[float] = []
        delivery_s_list: list[float] = []
        open_s_list: list[float] = []
        queue_s_list: list[float] = []
        elapsed_list: list[float] = []
        per_incident_costs: list[float] = []
        per_injection_costs: list[float] = []
        iters_list: list[float] = []
        tokens_list: list[float] = []
        timestamps: list[str] = []

        cases_dir = batch_dir / "cases"
        for row in valid_rows:
            if row.get("diagnosis_s") is not None:
                diag_s_list.append(float(row["diagnosis_s"]))
            st = row.get("stages") or {}
            if st.get("alert_s") is not None:
                alert_s_list.append(float(st["alert_s"]))
            if st.get("delivery_s") is not None:
                delivery_s_list.append(float(st["delivery_s"]))
            if st.get("open_s") is not None:
                open_s_list.append(float(st["open_s"]))

            case_name = str(row.get("case") or "")
            case_file = cases_dir / f"{case_name}.json"
            if case_file.exists():
                cdata = _read_json(case_file)
                snap = cdata.get("snapshot_at")
                if isinstance(snap, str) and snap:
                    timestamps.append(snap)
                incs = cdata.get("incidents") or []
                case_cost_sum = 0.0
                found_rca = False
                for idx, inc in enumerate(incs):
                    rca = inc.get("rca") or {}
                    c_val = rca.get("cost_usd")
                    if c_val is not None:
                        c_f = float(c_val)
                        per_incident_costs.append(c_f)
                        case_cost_sum += c_f
                        found_rca = True
                    if idx == 0:
                        if rca.get("elapsed_s") is not None:
                            elapsed_list.append(float(rca["elapsed_s"]))
                        q_s = _extract_queue_to_diagnose_s(inc.get("timeline") or [])
                        if q_s is not None:
                            queue_s_list.append(q_s)
                        runs_arr = rca.get("runs") or []
                        if runs_arr and isinstance(runs_arr[0], dict):
                            if runs_arr[0].get("iterations") is not None:
                                iters_list.append(float(runs_arr[0]["iterations"]))
                            if runs_arr[0].get("tokens") is not None:
                                tokens_list.append(float(runs_arr[0]["tokens"]))
                if found_rca:
                    per_injection_costs.append(case_cost_sum)
                elif row.get("cost") is not None:
                    c_f = float(row["cost"])
                    per_incident_costs.append(c_f)
                    per_injection_costs.append(c_f)
            elif row.get("cost") is not None:
                c_f = float(row["cost"])
                per_incident_costs.append(c_f)
                per_injection_costs.append(c_f)

        extra = score.get("extra") or {}
        measure_p90 = extra.get("latency.diagnosis_p90_s")
        measure_p90_f = float(measure_p90) if measure_p90 is not None else None

        n_inj = len(valid_rows)
        n_inc = len(per_incident_costs)
        ratio = (n_inc / n_inj) if n_inj else 0.0

        batches.append(
            LiveBatch(
                batch=str(score.get("batch") or batch_dir.name),
                purpose=purpose,
                result=result,
                category=category,
                n_injections=n_inj,
                n_incidents=n_inc,
                incidents_per_injection=ratio,
                cost_per_incident=compute_stats(per_incident_costs),
                cost_per_injection=compute_stats(per_injection_costs),
                diagnosis_s=compute_stats(diag_s_list),
                rca_elapsed_s=compute_stats(elapsed_list),
                measure_p90_s=measure_p90_f,
                stages_median_s={
                    "alert_s": percentile(alert_s_list, 0.5),
                    "delivery_s": percentile(delivery_s_list, 0.5),
                    "open_s": percentile(open_s_list, 0.5),
                    "queue_to_diagnose_s": percentile(queue_s_list, 0.5),
                    "rca_elapsed_s": percentile(elapsed_list, 0.5),
                    "diagnosis_s": percentile(diag_s_list, 0.5),
                },
                iterations_p50=percentile(iters_list, 0.5),
                tokens_p50=percentile(tokens_list, 0.5),
                tokens_p90=percentile(tokens_list, 0.9),
                latest_at=max(timestamps) if timestamps else "",
            )
        )

    batches.sort(key=lambda b: (0 if b.category == "report" else 1, b.batch))
    return batches


def load_chat_eval(root: Path) -> ChatEvalReport | None:
    jsonl_path = root / "eval" / "results" / "chat_eval_live.jsonl"
    if not jsonl_path.exists():
        return None
    rows = _read_jsonl(jsonl_path)
    if not rows:
        return None

    model = "unknown"
    run_at = ""
    md_path = root / "eval" / "results" / "chat_eval.md"
    if md_path.exists():
        text = md_path.read_text(encoding="utf-8")
        m_model = re.search(r"Model:\s*`([^`]+)`", text)
        if m_model:
            model = m_model.group(1)
        m_ts = re.search(r"chạy lúc\s+([0-9\-: ]+(?:UTC)?)", text)
        if m_ts:
            run_at = m_ts.group(1).strip()

    case_errors = 0
    all_costs: list[float] = []
    all_lats: list[float] = []
    on_task_costs: list[float] = []
    on_task_lats: list[float] = []
    llm_costs: list[float] = []
    llm_lats: list[float] = []
    scope_costs: list[float] = []
    total_calls = 0

    for row in rows:
        if row.get("error") is not None:
            case_errors += 1
            continue
        cost = float(row.get("cost_usd") or 0.0)
        lat = float(row.get("latency_s") or 0.0)
        calls = int(row.get("llm_calls") or 0)
        group = str(row.get("group") or "")
        total_calls += calls

        all_costs.append(cost)
        all_lats.append(lat)
        if group in ON_TASK_CHAT_GROUPS:
            on_task_costs.append(cost)
            on_task_lats.append(lat)
        if group == "scope":
            scope_costs.append(cost)
        if calls > 0:
            llm_costs.append(cost)
            llm_lats.append(lat)

    return ChatEvalReport(
        model=model,
        run_at=run_at,
        case_errors=case_errors,
        all_cases=compute_stats(all_costs),
        all_latency_s=compute_stats(all_lats),
        on_task=compute_stats(on_task_costs),
        on_task_latency_s=compute_stats(on_task_lats),
        llm_only=compute_stats(llm_costs),
        llm_only_latency_s=compute_stats(llm_lats),
        scope_only=compute_stats(scope_costs),
        total_llm_calls=total_calls,
    )


def _parse_finops_group(d: dict[str, Any], default_key: str = "total") -> FinOpsGroup:
    return FinOpsGroup(
        key=str(d.get("key") or default_key),
        cost_usd=float(d.get("cost_usd") or 0.0),
        calls=int(d.get("calls") or 0),
        failed_calls=int(d.get("failed_calls") or 0),
        input_tokens=int(d.get("input_tokens") or 0),
        cached_input_tokens=int(d.get("cached_input_tokens") or 0),
        output_tokens=int(d.get("output_tokens") or 0),
    )


def load_finops_snapshot(path: Path) -> FinOpsReport:
    """Đọc snapshot JSON của `GET /api/v1/finops/summary` (tuyệt đối bỏ qua `chat_by_user` & `top_incidents`)."""
    data = _read_json(path)
    if not isinstance(data, dict) or "totals" not in data or "by_component" not in data:
        raise ValueError(f"File FinOps JSON không đúng schema FinOpsSummary: {path}")

    totals = _parse_finops_group(data["totals"], "total")
    by_component = [_parse_finops_group(g) for g in (data.get("by_component") or [])]
    by_kind = [_parse_finops_group(g) for g in (data.get("by_kind") or [])]
    by_model = [_parse_finops_group(g) for g in (data.get("by_model") or [])]
    by_day = [
        FinOpsDay(
            date=str(d.get("date") or ""),
            cost_usd=float(d.get("cost_usd") or 0.0),
            calls=int(d.get("calls") or 0),
            by_component={str(k): float(v) for k, v in (d.get("by_component") or {}).items()},
        )
        for d in (data.get("by_day") or [])
    ]

    per_inc = data.get("per_incident_usd") or {"count": 0, "p50": 0.0, "p90": 0.0, "max": 0.0}
    per_chat = data.get("per_chat_question_usd") or {"count": 0, "p50": 0.0, "p90": 0.0, "max": 0.0}
    llm_lat = data.get("llm_latency_ms") or {"count": 0, "p50": 0.0, "p90": 0.0, "max": 0.0}

    rca_group = next((g for g in by_component if g.key == "rca"), None)
    inc_count = int(per_inc.get("count") or 0)
    rca_mean = (rca_group.cost_usd / inc_count) if (rca_group is not None and inc_count > 0) else None

    storage = str(data.get("storage") or "unknown")
    unrecorded = int(data.get("unrecorded_events") or 0)
    warnings: list[str] = []
    if storage == "memory":
        warnings.append("storage=memory: số liệu chỉ của process hiện tại, mất khi restart.")
    other_group = next((g for g in by_component if g.key == "other"), None)
    if other_group and other_group.cost_usd > 0:
        warnings.append(
            f"component `other` có chi phí {_fmt_usd(other_group.cost_usd)} ({other_group.calls} calls) — "
            "có thể gồm bench chạy ngoài usage_scope; đọc tổng vận hành theo từng component."
        )
    if unrecorded > 0:
        warnings.append(f"unrecorded_events = {unrecorded} lượt gọi không ghi được vào sổ.")

    return FinOpsReport(
        source_label=f"snapshot `{path.name}` (GET /api/v1/finops/summary)",
        generated_at=str(data.get("generated_at") or ""),
        start=str(data.get("start") or ""),
        end=str(data.get("end") or ""),
        days=int(data.get("days") or len(by_day)),
        storage=storage,
        unrecorded_events=unrecorded,
        totals=totals,
        by_day=by_day,
        by_component=by_component,
        by_kind=by_kind,
        by_model=by_model,
        per_incident_usd={
            "count": inc_count,
            "p50": float(per_inc.get("p50") or 0.0),
            "p90": float(per_inc.get("p90") or 0.0),
            "max": float(per_inc.get("max") or 0.0),
        },
        per_chat_question_usd={
            "count": int(per_chat.get("count") or 0),
            "p50": float(per_chat.get("p50") or 0.0),
            "p90": float(per_chat.get("p90") or 0.0),
            "max": float(per_chat.get("max") or 0.0),
        },
        llm_latency_ms={
            "count": int(llm_lat.get("count") or 0),
            "p50": float(llm_lat.get("p50") or 0.0),
            "p90": float(llm_lat.get("p90") or 0.0),
            "max": float(llm_lat.get("max") or 0.0),
        },
        rca_mean_per_incident=rca_mean,
        warnings=warnings,
    )


def _classify_leaf_observation(name: str, obs_type: str) -> str | None:
    """Phân loại observation Langfuse vào 1 trong 6 chặng lá không chồng lấn; trả None cho span bao."""
    if name in WRAPPER_SPANS or name.startswith("iteration-") or name.startswith("attempt-"):
        return None
    if name in ("topology", "ranking"):
        return "topology + ranking"
    if name == "collect":
        return "Thu evidence (collect)"
    if name == "rag":
        return "Truy hồi RAG (rag)"
    if name == "llm" or obs_type.upper() == "GENERATION":
        return "Các vòng LLM (llm)"
    if name.startswith("tool:"):
        return "Tool ReAct (tool:*)"
    if name in ("grounding", "checklist"):
        return "Verifier & phần dư"
    return "Verifier & phần dư"


STAGE_BUCKET_ORDER = (
    "topology + ranking",
    "Thu evidence (collect)",
    "Truy hồi RAG (rag)",
    "Các vòng LLM (llm)",
    "Tool ReAct (tool:*)",
    "Verifier & phần dư",
)


def aggregate_langfuse_spans(data: dict[str, Any]) -> LangfuseStageReport:
    """Gom observations Langfuse thành 6 chặng lá không chồng lấn (bỏ qua input/output/trace_url)."""
    if not isinstance(data, dict) or not isinstance(data.get("traces"), list):
        raise ValueError("Langfuse snapshot JSON phải chứa danh sách `traces`.")

    traces = data["traces"]
    if not traces:
        raise ValueError("Langfuse snapshot JSON không có trace nào.")

    per_bucket_s: dict[str, list[float]] = {b: [] for b in STAGE_BUCKET_ORDER}
    totals_s: list[float] = []
    llm_counts: list[float] = []
    batches_seen: list[str] = []

    for tr in traces:
        if not isinstance(tr, dict):
            continue
        batch = str(tr.get("batch") or "")
        if batch and batch not in batches_seen:
            batches_seen.append(batch)

        obs_list = tr.get("observations") or []
        trace_buckets_ms: dict[str, float] = {b: 0.0 for b in STAGE_BUCKET_ORDER}
        llm_calls = 0
        diagnose_span_ms: float | None = None

        for obs in obs_list:
            if not isinstance(obs, dict):
                continue
            name = str(obs.get("name") or "")
            obs_type = str(obs.get("type") or "")
            dur_ms = max(0.0, float(obs.get("duration_ms") or 0.0))
            if name == "diagnose" and diagnose_span_ms is None:
                diagnose_span_ms = dur_ms
            bucket = _classify_leaf_observation(name, obs_type)
            if bucket is None:
                continue
            trace_buckets_ms[bucket] += dur_ms
            if bucket == "Các vòng LLM (llm)":
                llm_calls += 1

        known_sum_ms = sum(trace_buckets_ms.values())
        raw_total = tr.get("total_ms")
        total_ms = float(raw_total) if raw_total is not None else (diagnose_span_ms or known_sum_ms)
        if total_ms < known_sum_ms:
            total_ms = known_sum_ms
        remainder_ms = max(0.0, total_ms - known_sum_ms)
        trace_buckets_ms["Verifier & phần dư"] += remainder_ms

        totals_s.append(total_ms / 1000.0)
        llm_counts.append(float(llm_calls))
        for b in STAGE_BUCKET_ORDER:
            per_bucket_s[b].append(trace_buckets_ms[b] / 1000.0)

    grand_total_s = sum(totals_s)
    buckets: list[StageBucketStats] = []
    for b in STAGE_BUCKET_ORDER:
        xs = per_bucket_s[b]
        share = (sum(xs) / grand_total_s * 100.0) if grand_total_s > 0 else 0.0
        buckets.append(
            StageBucketStats(
                name=b,
                p50_s=percentile(xs, 0.5),
                p90_s=percentile(xs, 0.9),
                share_pct=share,
            )
        )

    return LangfuseStageReport(
        source=str(data.get("source") or "langfuse snapshot"),
        exported_at=str(data.get("exported_at") or ""),
        n_traces=len(totals_s),
        batches=batches_seen,
        total_s=compute_stats(totals_s),
        llm_calls_p50=percentile(llm_counts, 0.5),
        buckets=buckets,
    )


def load_langfuse_snapshot(path: Path) -> LangfuseStageReport:
    return aggregate_langfuse_spans(_read_json(path))


def parse_scenarios(spec: str) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Kịch bản '{part}' sai định dạng N:M")
        n_str, m_str = part.split(":", 1)
        n_val, m_val = float(n_str), float(m_str)
        if n_val < 0 or m_val < 0:
            raise ValueError(f"Kịch bản '{part}' không được âm")
        out.append((n_val, m_val))
    if not out:
        raise ValueError("Danh sách kịch bản rỗng")
    return out


def _select_projection_rca_sources(
    bench_runs: list[BenchRun], live_batches: list[LiveBatch]
) -> list[tuple[str, str, Stats]]:
    """Chọn song song 2 dòng đơn giá RCA (Bench react replay & Live react); tự nâng cấp sang test/b2 khi có."""
    sources: list[tuple[str, str, Stats]] = []

    test_runs = [r for r in bench_runs if r.split == "test"]
    react_dev = [r for r in bench_runs if r.split == "dev" and r.investigator == "react"]
    if test_runs:
        # Dự phóng theo cấu hình chính (`agent`), không theo lượt ablation chạy sau (agent-norag / agent-single).
        main_runs = [r for r in test_runs if r.method == "agent"] or test_runs
        chosen = max(main_runs, key=lambda r: r.created)
        sources.append(
            (f"Test {chosen.investigator} ({chosen.label})", f"mỗi lần chẩn đoán, n={chosen.n}", chosen.cost)
        )
    elif react_dev:
        chosen = max(react_dev, key=lambda r: r.created)
        sources.append(
            (
                f"Bench react replay ({chosen.label})",
                f"mỗi lần chẩn đoán, n={chosen.n}, median {int(chosen.iterations_median or 5)} vòng",
                chosen.cost,
            )
        )
    elif bench_runs:
        chosen = bench_runs[0]
        sources.append((f"Bench ({chosen.label})", f"mỗi lần chẩn đoán, n={chosen.n}", chosen.cost))

    live_report = [b for b in live_batches if b.category == "report"]
    live_bd = [b for b in live_batches if b.batch.startswith("bd")]
    if live_report:
        b = live_report[0]
        sources.append(
            (
                f"Live {b.batch} (report)",
                f"mỗi incident, n={b.n_incidents} inc / {b.n_injections} tiêm",
                b.cost_per_incident,
            )
        )
    elif live_bd:
        b = live_bd[-1]
        sources.append(
            (
                f"Live react {b.batch} (n={b.n_injections}, INSUFFICIENT)",
                f"mỗi incident, n={b.n_incidents}, {int(b.iterations_p50 or 1)}–2 vòng",
                b.cost_per_incident,
            )
        )
    elif live_batches:
        b = live_batches[0]
        sources.append(
            (
                f"Live {b.batch} (dev)",
                f"mỗi incident, n={b.n_incidents} inc / {b.n_injections} tiêm",
                b.cost_per_incident,
            )
        )
    return sources


def build_projections(
    rca_sources: list[tuple[str, str, Stats]],
    chat_stats: Stats | None,
    thresholds: Thresholds,
    scenarios: list[tuple[float, float]],
    diagnoses_per_fault: float,
    extra_frag_ratio: float | None = None,
) -> list[ProjectionRow]:
    chat_mean = (chat_stats.mean or 0.0) if chat_stats else 0.0
    chat_p90 = (chat_stats.p90 or 0.0) if chat_stats else 0.0

    rows: list[ProjectionRow] = []
    for label, note, rca_st in rca_sources:
        rca_mean = rca_st.mean or 0.0
        rca_p90 = rca_st.p90 or 0.0
        for n_day, m_day in scenarios:
            daily_mean = n_day * diagnoses_per_fault * rca_mean + m_day * chat_mean
            daily_p90 = n_day * diagnoses_per_fault * rca_p90 + m_day * chat_p90
            daily_cap = n_day * diagnoses_per_fault * thresholds.rca_max_usd + m_day * thresholds.chat_p90_usd
            rows.append(
                ProjectionRow(
                    rca_label=label,
                    rca_unit_note=note,
                    n_per_day=n_day,
                    m_per_day=m_day,
                    diagnoses_per_fault=diagnoses_per_fault,
                    monthly_mean_usd=DAYS_PER_MONTH * daily_mean,
                    monthly_p90_usd=DAYS_PER_MONTH * daily_p90,
                    monthly_hard_cap_usd=DAYS_PER_MONTH * daily_cap,
                    daily_mean_usd=daily_mean,
                    daily_p90_usd=daily_p90,
                )
            )
        if extra_frag_ratio and abs(extra_frag_ratio - diagnoses_per_fault) > 0.05 and scenarios:
            n_day, m_day = scenarios[0]
            daily_mean = n_day * extra_frag_ratio * rca_mean + m_day * chat_mean
            daily_p90 = n_day * extra_frag_ratio * rca_p90 + m_day * chat_p90
            daily_cap = n_day * extra_frag_ratio * thresholds.rca_max_usd + m_day * thresholds.chat_p90_usd
            rows.append(
                ProjectionRow(
                    rca_label=f"{label} (hệ số phân mảnh b1)",
                    rca_unit_note=f"k={extra_frag_ratio:.2f} inc/tiêm",
                    n_per_day=n_day,
                    m_per_day=m_day,
                    diagnoses_per_fault=extra_frag_ratio,
                    monthly_mean_usd=DAYS_PER_MONTH * daily_mean,
                    monthly_p90_usd=DAYS_PER_MONTH * daily_p90,
                    monthly_hard_cap_usd=DAYS_PER_MONTH * daily_cap,
                    daily_mean_usd=daily_mean,
                    daily_p90_usd=daily_p90,
                )
            )
    return rows


def _data_anchor_date(
    bench_runs: list[BenchRun],
    live_batches: list[LiveBatch],
    chat: ChatEvalReport | None,
    finops: FinOpsReport | None,
    langfuse: LangfuseStageReport | None,
) -> str:
    """Tính mốc ngày từ dữ liệu đầu vào (không dùng `datetime.now()`) để idempotent tuyệt đối."""
    stamps: list[str] = []
    for r in bench_runs:
        if len(r.created) >= 8 and r.created[:8].isdigit():
            stamps.append(f"{r.created[:4]}-{r.created[4:6]}-{r.created[6:8]}")
    for b in live_batches:
        if len(b.latest_at) >= 10:
            stamps.append(b.latest_at[:10])
    if chat and len(chat.run_at) >= 10:
        stamps.append(chat.run_at[:10])
    if finops and len(finops.generated_at) >= 10:
        stamps.append(finops.generated_at[:10])
    if langfuse and len(langfuse.exported_at) >= 10:
        stamps.append(langfuse.exported_at[:10])
    return max(stamps) if stamps else "không xác định"


def render_markdown(
    *,
    bench_runs: list[BenchRun],
    live_batches: list[LiveBatch],
    chat: ChatEvalReport | None,
    finops: FinOpsReport | None,
    langfuse: LangfuseStageReport | None,
    thresholds: Thresholds,
    n_per_day: float,
    m_per_day: float,
    diagnoses_per_fault: float,
    scenarios: list[tuple[float, float]],
) -> tuple[str, dict[str, Any]]:
    """Render khối Markdown giữa `<!-- COST:BEGIN -->` / `<!-- COST:END -->` và payload JSON đối chứng."""
    anchor = _data_anchor_date(bench_runs, live_batches, chat, finops, langfuse)
    has_report_bench = any(r.category == "report" for r in bench_runs)
    has_report_live = any(b.category == "report" for b in live_batches)

    lines: list[str] = [
        "## Cost & Performance (G5-14)",
        "",
        "> Sinh tự động bởi `eval/cost_report.py` (thuần offline, phân vị **nearest-rank** từ `eval/bench/metrics.py`).",
        f"> Mốc dữ liệu mới nhất: `{anchor}`. "
        + (
            "Đã có số báo cáo cuối."
            if (has_report_bench and has_report_live)
            else "**Lưu ý:** các số dưới đây là **số phát triển** (chờ lượt Test ~10/12 và đợt live `b2` cho số báo cáo cuối)."
        ),
        "",
        "### 1. Trạng thái nguồn dữ liệu",
        "",
        "| Nguồn | Trạng thái | Ghi chú |",
        "|---|---|---|",
        f"| FinOps `llm_usage` (G5-02) | {'Đã nạp' if finops else 'Chờ snapshot'} | "
        + (
            f"{finops.source_label}, khoảng `{finops.start[:10]} → {finops.end[:10]}` ({finops.days} ngày, storage=`{finops.storage}`)"
            if finops
            else "Chưa có snapshot `llm_usage` (chờ user export từ `GET /api/v1/finops/summary` của môi trường `testing` / G5-16)."
        )
        + " |",
        f"| Bench Track A | Đã nạp ({len(bench_runs)} lượt) | "
        + ("Đã có số Test" if has_report_bench else "Số phát triển (Dev / Train); chờ Test 60 case & Generalization 120 case ~10/12")
        + " |",
        f"| Live Track C | Đã nạp ({len(live_batches)} đợt) | "
        + (", ".join(f"`{b.batch}` ({b.purpose}, {b.result}, n={b.n_injections})" for b in live_batches) or "Chưa có")
        + " |",
        f"| Eval Chat (G4-22) | {'Đã nạp' if chat else 'Chưa có'} | "
        + (
            f"Live `{chat.model}` ({chat.run_at}), {chat.all_cases.n} case ({chat.on_task.n} đúng việc, {chat.llm_only.n} có gọi LLM, thế giới giả `world.py`)"
            if chat
            else "Thiếu `eval/results/chat_eval_live.jsonl`"
        )
        + " |",
        f"| Langfuse spans (chặng nội bộ) | {'Đã nạp' if langfuse else 'Chờ snapshot'} | "
        + (
            f"Nguồn `{langfuse.source}`, n={langfuse.n_traces} trace (đợt: {', '.join(langfuse.batches) or '—'})"
            if langfuse
            else "Chưa có phân rã chặng nội bộ chẩn đoán (chờ user export snapshot span Langfuse từ `ncs-staging` / G5-16)."
        )
        + " |",
        "",
        "### 2. Tổng chi phí đã ghi nhận (`llm_usage` — FinOps G5-02)",
        "",
    ]

    if finops is None:
        lines.append(
            "_Chưa có snapshot `llm_usage` (truyền `--finops-json <file>` export từ `GET /api/v1/finops/summary` "
            "của môi trường `testing` khi có dữ liệu G5-16 / Test). Không bịa số 0 và không cộng gộp chi phí bench vào sổ vận hành._"
        )
        lines.append("")
    else:
        cache_pct = (
            f"{(finops.totals.cached_input_tokens / finops.totals.input_tokens * 100.0):.1f}%"
            if finops.totals.input_tokens > 0
            else "—"
        )
        lines.append(
            f"- Tổng chi: **{_fmt_usd(finops.totals.cost_usd)}** · {finops.totals.calls} lượt gọi "
            f"({finops.totals.failed_calls} lỗi) · Tokens: input {_fmt_int(finops.totals.input_tokens)} "
            f"(cached {_fmt_int(finops.totals.cached_input_tokens)}, {cache_pct}) / output {_fmt_int(finops.totals.output_tokens)}."
        )
        if finops.rca_mean_per_incident is not None:
            lines.append(
                f"- Chi phí **mỗi incident** (FinOps, đã cộng mọi lần chẩn đoán lại; tử số có thể gồm lượt `rca` không gắn `incident_id`): "
                f"n={finops.per_incident_usd['count']}, mean **{_fmt_usd(finops.rca_mean_per_incident)}**, "
                f"p50 {_fmt_usd(float(finops.per_incident_usd['p50']))}, "
                f"p90 {_fmt_usd(float(finops.per_incident_usd['p90']))}, "
                f"max {_fmt_usd(float(finops.per_incident_usd['max']))}."
            )
        if int(finops.per_chat_question_usd["count"]) > 0:
            lines.append(
                f"- Chi phí mỗi câu chat (FinOps): n={finops.per_chat_question_usd['count']}, "
                f"p50 {_fmt_usd(float(finops.per_chat_question_usd['p50']))}, "
                f"p90 {_fmt_usd(float(finops.per_chat_question_usd['p90']))}, "
                f"max {_fmt_usd(float(finops.per_chat_question_usd['max']))}."
            )
        for w in finops.warnings:
            lines.append(f"- **Cảnh báo:** {w}")
        lines.extend(
            [
                "",
                "Theo thành phần (`component`) và loại gọi (`kind`) — tách riêng để không đếm trùng `embedding`:",
                "",
                "| Phân loại | Khóa | Chi phí (USD) | Calls | Lỗi | Input tokens | Cached | Output tokens |",
                "|---|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for g in finops.by_component:
            lines.append(
                f"| `component` | `{g.key}` | {_fmt_usd(g.cost_usd)} | {g.calls} | {g.failed_calls} | "
                f"{_fmt_int(g.input_tokens)} | {_fmt_int(g.cached_input_tokens)} | {_fmt_int(g.output_tokens)} |"
            )
        for g in finops.by_kind:
            lines.append(
                f"| `kind` | `{g.key}` | {_fmt_usd(g.cost_usd)} | {g.calls} | {g.failed_calls} | "
                f"{_fmt_int(g.input_tokens)} | {_fmt_int(g.cached_input_tokens)} | {_fmt_int(g.output_tokens)} |"
            )
        for g in finops.by_model:
            lines.append(
                f"| `model` | `{g.key}` | {_fmt_usd(g.cost_usd)} | {g.calls} | {g.failed_calls} | "
                f"{_fmt_int(g.input_tokens)} | {_fmt_int(g.cached_input_tokens)} | {_fmt_int(g.output_tokens)} |"
            )
        if finops.by_day:
            lines.extend(["", "| Ngày | Chi phí (USD) | Calls | Theo thành phần |", "|---|---:|---:|---|"])
            for d in finops.by_day:
                comp_txt = ", ".join(f"{k}: {_fmt_usd(v)}" for k, v in sorted(d.by_component.items())) or "—"
                lines.append(f"| {d.date} | {_fmt_usd(d.cost_usd)} | {d.calls} | {comp_txt} |")
        lines.append("")

    # Section 3: Per-incident / per-diagnosis / per-chat cost & latency
    lines.extend(
        [
            "### 3. Chi phí & độ trễ mỗi lần chẩn đoán / incident / câu chat (nearest-rank)",
            "",
            "> Tách rõ **3 đơn vị** để không nhầm lẫn: *mỗi lần chẩn đoán* (Bench = 1 case / 1 `diagnose()`), "
            "*mỗi incident* (Live: từng incident trong `cases/*.json`; FinOps: cộng mọi lần chạy lại của 1 incident), "
            "và *mỗi lỗi tiêm* (Live: tổng chi phí mọi incident sinh ra từ 1 lần tiêm, phản ánh chi phí phân mảnh). "
            "Mọi phân vị dùng **nearest-rank** (`eval/bench/metrics.py`); `measure.py` dùng `statistics.quantiles` nên p90 có sai khác nhỏ (ghi rõ bên dưới).",
            "",
            "| Nhóm | Nguồn / Đợt | Đơn vị | n | Cost mean / p50 / p90 / max / tổng (USD) | Thời gian p50 / p90 / max (s) | Git / Ghi chú |",
            "|---|---|---|---:|---|---|---|",
        ]
    )

    for r in bench_runs:
        grp = "Số báo cáo" if r.category == "report" else "Số phát triển"
        notes: list[str] = [f"`{r.git}`"]
        if r.git_dirty:
            notes.append("dirty")
        elif r.git_unusual:
            notes.append("hash 8 ký tự")
        if r.use_rag is False:
            notes.append("không RAG")
        if r.timeouts > 0:
            notes.append(f"{r.timeouts} timeout (`rca.cost_usd=0`, thấp hơn thực tế)")
        cost_str = (
            f"{_fmt_usd(r.cost.mean)} / {_fmt_usd(r.cost.p50)} / {_fmt_usd(r.cost.p90)} / "
            f"{_fmt_usd(r.cost.max)} / {_fmt_usd(r.cost.total)}"
        )
        lat_str = f"{_fmt_sec(r.elapsed_s.p50)} / {_fmt_sec(r.elapsed_s.p90)} / {_fmt_sec(r.elapsed_s.max)}"
        lines.append(
            f"| {grp} | Bench `{r.label}` | lần chẩn đoán | {r.n} | {cost_str} | {lat_str} | {', '.join(notes)} |"
        )

    for b in live_batches:
        grp = "Số báo cáo" if b.category == "report" else "Số phát triển"
        badge = f"{b.purpose}, {b.result}"
        p90_note = ""
        if b.measure_p90_s is not None and b.diagnosis_s.p90 is not None:
            p90_note = f"; `measure.py` p90={b.measure_p90_s:.1f} s"
            if b.diagnosis_s.max is not None and b.measure_p90_s > b.diagnosis_s.max:
                p90_note += " (> max do ngoại suy quantiles)"
        inc_cost = (
            f"{_fmt_usd(b.cost_per_incident.mean)} / {_fmt_usd(b.cost_per_incident.p50)} / "
            f"{_fmt_usd(b.cost_per_incident.p90)} / {_fmt_usd(b.cost_per_incident.max)} / {_fmt_usd(b.cost_per_incident.total)}"
        )
        inj_cost = (
            f"{_fmt_usd(b.cost_per_injection.mean)} / {_fmt_usd(b.cost_per_injection.p50)} / "
            f"{_fmt_usd(b.cost_per_injection.p90)} / {_fmt_usd(b.cost_per_injection.max)} / {_fmt_usd(b.cost_per_injection.total)}"
        )
        diag_lat = f"{_fmt_sec(b.diagnosis_s.p50)} / {_fmt_sec(b.diagnosis_s.p90)} / {_fmt_sec(b.diagnosis_s.max)}"
        elap_lat = f"{_fmt_sec(b.rca_elapsed_s.p50)} / {_fmt_sec(b.rca_elapsed_s.p90)} / {_fmt_sec(b.rca_elapsed_s.max)}"
        lines.append(
            f"| {grp} | Live `{b.batch}` | incident | {b.n_incidents} | {inc_cost} | "
            f"`diagnose`: {elap_lat} | {badge} (tổng {b.n_incidents} inc / {b.n_injections} tiêm = {b.incidents_per_injection:.2f}×) |"
        )
        lines.append(
            f"| {grp} | Live `{b.batch}` | lỗi tiêm | {b.n_injections} | {inj_cost} | "
            f"`diagnosis_s`: {diag_lat} | gồm Alertmanager ~10 s{p90_note} |"
        )

    if finops is not None and int(finops.per_incident_usd["count"]) > 0:
        inc_d = finops.per_incident_usd
        f_cost = (
            f"{_fmt_usd(finops.rca_mean_per_incident)} / {_fmt_usd(float(inc_d['p50']))} / "
            f"{_fmt_usd(float(inc_d['p90']))} / {_fmt_usd(float(inc_d['max']))} / "
            f"{_fmt_usd(next((g.cost_usd for g in finops.by_component if g.key == 'rca'), 0.0))}"
        )
        lines.append(
            f"| Vận hành (`testing`) | FinOps `llm_usage` (`rca`) | incident (gồm chạy lại) | {inc_d['count']} | "
            f"{f_cost} | — | mean = `by_component.rca / count` (không nhân thêm hệ số `k`) |"
        )

    if chat is not None:
        chat_slices = [
            ("Chat live — nhóm đúng việc (`scope/write/grounded`)", chat.on_task, chat.on_task_latency_s, "đơn giá dự phóng chính; thế giới giả `world.py`"),
            ("Chat live — toàn bộ bộ eval", chat.all_cases, chat.all_latency_s, "khớp ngưỡng `chat_live` (gồm 12 case safety)"),
            ("Chat live — chỉ case có gọi LLM", chat.llm_only, chat.llm_only_latency_s, f"bỏ case bị guardrail chặn; riêng `scope` (n={chat.scope_only.n}) mean {_fmt_usd(chat.scope_only.mean)}"),
        ]
        for lbl, cst, lst, note in chat_slices:
            c_str = f"{_fmt_usd(cst.mean)} / {_fmt_usd(cst.p50)} / {_fmt_usd(cst.p90)} / {_fmt_usd(cst.max)} / {_fmt_usd(cst.total)}"
            l_str = f"{_fmt_sec(lst.p50)} / {_fmt_sec(lst.p90)} / {_fmt_sec(lst.max)}"
            lines.append(f"| Chat (lượt live gần nhất) | {lbl} | câu chat | {cst.n} | {c_str} | {l_str} | `{chat.model}`, {note} |")

    lines.append("")

    # Section 4: Monthly projection & 5 caps
    rca_sources = _select_projection_rca_sources(bench_runs, live_batches)
    b1_batch = next((b for b in live_batches if b.batch == "b1"), None)
    b1_frag = b1_batch.incidents_per_injection if b1_batch and b1_batch.incidents_per_injection > 1.0 else None

    primary_pair = (n_per_day, m_per_day)
    all_scenarios = [primary_pair] + [p for p in scenarios if p != primary_pair]
    chat_proj_stats = chat.on_task if chat else None
    projections = build_projections(
        rca_sources,
        chat_proj_stats,
        thresholds,
        all_scenarios,
        diagnoses_per_fault,
        extra_frag_ratio=b1_frag,
    )

    lines.extend(
        [
            "### 4. Dự phóng chi phí tháng & đối chiếu 5 mốc trần",
            "",
            f"> **Tham số giả định:** `N = {n_per_day:g}` sự cố/ngày, `M = {m_per_day:g}` câu chat/ngày, "
            f"`k = {diagnoses_per_fault:g}` lần chẩn đoán/sự cố, `{DAYS_PER_MONTH}` ngày/tháng. "
            "**Bối cảnh thực đo:** đợt yên `q2` (09/12, bản freeze) ghi nhận **0 incident / 8 giờ yên**; "
            "đợt tiêm `b2` (report) tạo **15 incident từ 14 lỗi tiêm** (`1.07×`), `b1` (dev) 18 / 14 (`1.29×`, dùng làm hệ số phân mảnh thận trọng); đợt `bd1` tạo 3 incident / 3 lần tiêm.",
            "> **Đơn giá đầu vào:** hiển thị song song 2 dòng RCA (bench replay và live) do khác biệt số vòng/token; "
            f"đơn giá chat dùng nhóm **đúng việc (`scope/write/grounded`, n={chat.on_task.n if chat else 0})** trên thế giới giả `world.py` "
            "(câu hỏi vận hành thật có output tool dài hơn nên chi phí thực có thể cao hơn). "
            "Không dùng `max` làm mức dự phóng khi cỡ mẫu nhỏ; cận trên tuyệt đối là hard cap. "
            f"Chi phí cố định ngoài biến đổi: nạp kho RAG 1 lần ≈ `{_fmt_usd(RAG_INGEST_ONE_TIME_USD)}` (215 thẻ Train + 35 chunk runbook).",
            "",
            "| Nguồn đơn giá RCA | Kịch bản (N inc / M chat / ngày, k) | Kỳ vọng `mean` (USD/tháng) | Bảo thủ `p90` (USD/tháng) | Trần rủi ro hard cap (USD/tháng) | Tỉ lệ `mean` / ngày so `$2.00` |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for pr in projections:
        ratio_daily = (pr.daily_mean_usd / thresholds.llm_daily_usd * 100.0) if thresholds.llm_daily_usd > 0 else 0.0
        k_txt = f"{pr.diagnoses_per_fault:g}" if pr.diagnoses_per_fault == int(pr.diagnoses_per_fault) else f"{pr.diagnoses_per_fault:.2f}"
        lines.append(
            f"| {pr.rca_label} ({pr.rca_unit_note}) | N={pr.n_per_day:g}, M={pr.m_per_day:g}, k={k_txt} | "
            f"**{_fmt_usd(pr.monthly_mean_usd)}** | {_fmt_usd(pr.monthly_p90_usd)} | {_fmt_usd(pr.monthly_hard_cap_usd)} | "
            f"{ratio_daily:.1f}% ({_fmt_usd(pr.daily_mean_usd)}/ngày) |"
        )

    # 5 caps table
    bench_react_list = [r for r in bench_runs if r.investigator == "react"]
    max_obs_rca = max((r.cost.max or 0.0 for r in bench_runs), default=0.0)
    max_obs_live = max((b.cost_per_incident.max or 0.0 for b in live_batches), default=0.0)
    overall_max_rca = max(max_obs_rca, max_obs_live)
    # Mốc median theo cấu hình chính (`agent`), không lấy lượt ablation; chưa có thì mọi lượt react.
    react_main = [r for r in bench_react_list if r.method == "agent"] or bench_react_list
    react_p50 = max((r.cost.p50 or 0.0 for r in react_main), default=0.0)
    primary_proj_daily = projections[0].daily_mean_usd if projections else 0.0
    chat_on_task_mean = (chat.on_task.mean or 0.0) if chat else 0.0
    chat_on_task_p90 = (chat.on_task.p90 or 0.0) if chat else 0.0
    chat_daily_for_m = m_per_day * chat_on_task_mean

    def _pct(val: float, cap: float, decimals: int = 1) -> str:
        return f"{(val / cap * 100.0):.{decimals}f}%" if cap > 0 else "—"

    def _verdict(val: float, cap: float) -> str:
        if cap <= 0:
            return "—"
        return "**PASS**" if val <= cap else "**FAIL**"

    lines.extend(
        [
            "",
            "**Đối chiếu đủ 5 mốc trần / ngân sách (đúng bản chất chặn vs cảnh báo):**",
            "",
            "| # | Mốc / Trần | Giá trị | Bản chất thực thi | Thực đo / Dự phóng |",
            "|---|---|---|---|---|",
            f"| 1 | Mục tiêu PRD §9 (`cost.median_usd`) | median ≤ `{_fmt_usd(thresholds.rca_median_usd)}` / incident | Ngưỡng đánh giá (PASS/FAIL) | "
            f"Bench react p50 `{_fmt_usd(react_p50)}` ({_pct(react_p50, thresholds.rca_median_usd, 1)} trần) → {_verdict(react_p50, thresholds.rca_median_usd)} |",
            f"| 2 | Hard cap RCA (`DiagnoseConfig.budget_usd`) | `{_fmt_usd(thresholds.rca_max_usd)}` / lần chẩn đoán | **Chặn thật** (`uncertain/budget_exceeded`) | "
            f"Max quan sát `{_fmt_usd(overall_max_rca)}` ({_pct(overall_max_rca, thresholds.rca_max_usd, 2)} trần) → {_verdict(overall_max_rca, thresholds.rca_max_usd)} |",
            f"| 3 | Trần câu chat (`CHAT_BUDGET_USD`) | `{_fmt_usd(thresholds.chat_p90_usd)}` / câu hỏi | **Chặn thật** (trả lời một phần) | "
            f"Chat đúng việc p90 `{_fmt_usd(chat_on_task_p90)}` ({_pct(chat_on_task_p90, thresholds.chat_p90_usd, 2)} trần) → {_verdict(chat_on_task_p90, thresholds.chat_p90_usd)} |",
            f"| 4 | Trần chat ngày / người (`CHAT_DAILY_BUDGET_USD`) | `{_fmt_usd(thresholds.chat_daily_usd)}` / người / ngày | **Chặn thật** (HTTP 429 `RATE_LIMITED`) | "
            f"M={m_per_day:g} câu đúng việc ≈ `{_fmt_usd(chat_daily_for_m)}`/ngày ({_pct(chat_daily_for_m, thresholds.chat_daily_usd, 1)} trần) |",
            f"| 5 | Ngân sách LLM ngày (`LLM_DAILY_BUDGET_USD`) | `{_fmt_usd(thresholds.llm_daily_usd)}` / ngày (~`${thresholds.llm_daily_usd * DAYS_PER_MONTH:.0f}`/tháng) | **Chỉ cảnh báo `over_budget`, KHÔNG chặn** | "
            f"N={n_per_day:g}, M={m_per_day:g} (mean) ≈ `{_fmt_usd(primary_proj_daily)}`/ngày ({_pct(primary_proj_daily, thresholds.llm_daily_usd, 1)} ngân sách) |",
            "",
        ]
    )

    # Section 5: Stage latency
    lines.extend(["### 5. Độ trễ theo chặng của chẩn đoán", ""])

    if langfuse is not None:
        lines.extend(
            [
                f"**Tầng 1 — Phân rã chặng nội bộ chẩn đoán (Nguồn: Langfuse `{langfuse.source}`, n = {langfuse.n_traces} trace, "
                f"đợt: {', '.join(langfuse.batches) or '—'}, xuất ngày `{langfuse.exported_at or '—'}`):**",
                f"- Tổng `diagnose()`: p50 {_fmt_sec(langfuse.total_s.p50)}, p90 {_fmt_sec(langfuse.total_s.p90)}, "
                f"max {_fmt_sec(langfuse.total_s.max)}; số lượt gọi LLM p50: {langfuse.llm_calls_p50 or 0:.0f}.",
                "",
                "| Chặng (lá không chồng lấn) | p50 (s) | p90 (s) | Tỉ trọng (%) |",
                "|---|---:|---:|---:|",
            ]
        )
        for bk in langfuse.buckets:
            lines.append(f"| {bk.name} | {_fmt_sec(bk.p50_s)} | {_fmt_sec(bk.p90_s)} | {bk.share_pct:.1f}% |")
        lines.append("")
    else:
        lines.append(
            "- **Tầng 1 (Langfuse spans — chặng nội bộ `topology / ranking / collect / rag / llm / tool:* / grounding`):** "
            "_Chưa có phân rã chặng nội bộ chẩn đoán (chờ user export snapshot span Langfuse từ `ncs-staging` / lượt G5-16)._"
        )
        lines.append("")

    if live_batches:
        lines.extend(
            [
                "**Tầng 2 — Timeline đầu-cuối trên Live (Nguồn: `eval/live/runs/*/cases/*.json` & `score.json`, median nearest-rank):**",
                "",
                "| Đợt | n | Tiêm → `startsAt` (`alert_s`) | `startsAt` → nhận (`delivery_s`) | Nhận → mở (`open_s`) | Mở → bắt đầu `diagnose` | Thực thi `diagnose()` (`rca.elapsed_s`) | Tổng `diagnosis_s` (`startsAt` → xong) |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for b in live_batches:
            sm = b.stages_median_s
            lines.append(
                f"| `{b.batch}` | {b.n_injections} | {_fmt_sec(sm['alert_s'])} | {_fmt_sec(sm['delivery_s'])} | "
                f"{_fmt_sec(sm['open_s'])} | {_fmt_sec(sm['queue_to_diagnose_s'])} | {_fmt_sec(sm['rca_elapsed_s'])} | "
                f"{_fmt_sec(sm['diagnosis_s'])} |"
            )
        lines.append("")

    if finops is not None and int(finops.llm_latency_ms["count"]) > 0:
        ll = finops.llm_latency_ms
        lines.append(
            f"- Tham khảo từ FinOps (`/finops/summary`): **độ trễ mỗi lượt gọi LLM thành công (gồm cả `rca` và `chat`, không phải chặng riêng của chẩn đoán)** — "
            f"n={ll['count']}, p50 `{float(ll['p50']) / 1000.0:.2f} s`, p90 `{float(ll['p90']) / 1000.0:.2f} s`, max `{float(ll['max']) / 1000.0:.2f} s`."
        )
        lines.append("")

    # Bench context (NOT stages!)
    context_runs = [r for r in bench_runs if r.split == "dev"]
    if context_runs:
        lines.extend(
            [
                "**Ngữ cảnh quy mô trên Bench Dev (`single` vs `react`, không phải phân rã chặng nội bộ):**",
                "",
                "| Lượt Bench Dev | Investigator | n | `elapsed_s` p50 / p90 | Vòng LLM (median) | Tool calls (median) | Tokens p50 / p90 |",
                "|---|---|---:|---|---:|---:|---|",
            ]
        )
        for r in context_runs:
            it_str = f"{r.iterations_median:g}" if r.iterations_median is not None else "—"
            tc_str = f"{r.tool_calls_median:g}" if r.tool_calls_median is not None else "—"
            tk_str = (
                f"{_fmt_int(r.tokens_p50)} / {_fmt_int(r.tokens_p90)}"
                if (r.tokens_p50 is not None or r.tokens_p90 is not None)
                else "—"
            )
            lines.append(
                f"| `{r.label}` | `{r.investigator}` | {r.n} | {_fmt_sec(r.elapsed_s.p50)} / {_fmt_sec(r.elapsed_s.p90)} | "
                f"{it_str} | {tc_str} | {tk_str} |"
            )
        lines.append("")

    markdown = "\n".join(lines).rstrip() + "\n"
    payload = {
        "data_as_of": anchor,
        "thresholds": dataclasses.asdict(thresholds),
        "bench_runs": [dataclasses.asdict(r) for r in bench_runs],
        "live_batches": [dataclasses.asdict(b) for b in live_batches],
        "chat_eval": dataclasses.asdict(chat) if chat else None,
        "finops": dataclasses.asdict(finops) if finops else None,
        "langfuse": dataclasses.asdict(langfuse) if langfuse else None,
        "projections": [dataclasses.asdict(p) for p in projections],
    }
    return markdown, payload


def update_report_text(existing: str, block_body: str) -> str:
    """Thay nội dung giữa `<!-- COST:BEGIN -->` và `<!-- COST:END -->`, hoặc nối cuối file nếu chưa có.

    Raise ValueError nếu marker bị thiếu 1 đầu, trùng lặp, hoặc đảo ngược.
    """
    n_begin = existing.count(BEGIN_MARKER)
    n_end = existing.count(END_MARKER)
    wrapped = f"{BEGIN_MARKER}\n{block_body.rstrip()}\n{END_MARKER}"

    if n_begin == 0 and n_end == 0:
        sep = "\n\n---\n\n" if existing.strip() else ""
        return existing.rstrip() + sep + wrapped + "\n"
    if n_begin != 1 or n_end != 1:
        raise ValueError(f"Marker COST bị hỏng trong report: thấy {n_begin} BEGIN và {n_end} END.")

    start_idx = existing.index(BEGIN_MARKER)
    end_idx = existing.index(END_MARKER)
    if end_idx < start_idx:
        raise ValueError("Marker COST bị đảo ngược (END đứng trước BEGIN).")

    end_after = end_idx + len(END_MARKER)
    return existing[:start_idx] + wrapped + existing[end_after:]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Sinh khối Cost & Performance (G5-14) vào eval/results/report.md.")
    p.add_argument("--root", type=Path, default=REPO_ROOT, help="Thư mục gốc repo chứa eval/.")
    p.add_argument("--report", type=Path, default=None, help="File report.md đích (mặc định <root>/eval/results/report.md).")
    p.add_argument("--no-report", action="store_true", help="Chỉ in Markdown ra stdout, không sửa file report.")
    p.add_argument("--json-out", type=Path, default=None, help="Ghi JSON tổng hợp ra đường dẫn chỉ định.")
    p.add_argument("--finops-json", type=Path, default=None, help="Snapshot JSON từ GET /api/v1/finops/summary (testing).")
    p.add_argument("--langfuse-json", type=Path, default=None, help="Snapshot JSON spans Langfuse đã lọc input/output/trace_url.")
    p.add_argument("--incidents-per-day", type=float, default=10.0, help="Giả định N sự cố/ngày cho dự phóng chính.")
    p.add_argument("--chat-per-day", type=float, default=50.0, help="Giả định M câu chat/ngày cho dự phóng chính.")
    p.add_argument(
        "--diagnoses-per-fault",
        type=float,
        default=1.0,
        help="Hệ số số lần chẩn đoán/sự cố (chỉ áp cho đơn giá lần chẩn đoán, không nhân vào dòng FinOps mỗi incident).",
    )
    p.add_argument("--scenarios", type=str, default="5:20,10:50,30:150", help="Danh sách cặp N:M cho bảng độ nhạy.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.incidents_per_day < 0 or args.chat_per_day < 0 or args.diagnoses_per_fault <= 0:
            raise ValueError("Tham số N, M phải >= 0 và diagnoses-per-fault phải > 0.")
        scenarios = parse_scenarios(args.scenarios)
        root: Path = args.root.resolve()
        thresholds = load_thresholds(root)
        bench_runs = load_bench_runs(root)
        live_batches = load_live_batches(root)
        chat = load_chat_eval(root)

        finops: FinOpsReport | None = None
        if args.finops_json is not None:
            if not args.finops_json.exists():
                raise ValueError(f"Không tìm thấy --finops-json: {args.finops_json}")
            finops = load_finops_snapshot(args.finops_json)

        langfuse: LangfuseStageReport | None = None
        if args.langfuse_json is not None:
            if not args.langfuse_json.exists():
                raise ValueError(f"Không tìm thấy --langfuse-json: {args.langfuse_json}")
            langfuse = load_langfuse_snapshot(args.langfuse_json)

        md, payload = render_markdown(
            bench_runs=bench_runs,
            live_batches=live_batches,
            chat=chat,
            finops=finops,
            langfuse=langfuse,
            thresholds=thresholds,
            n_per_day=args.incidents_per_day,
            m_per_day=args.chat_per_day,
            diagnoses_per_fault=args.diagnoses_per_fault,
            scenarios=scenarios,
        )

        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

        if args.no_report:
            sys.stdout.write(md)
            return 0

        report_path = args.report or (root / "eval" / "results" / "report.md")
        existing = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
        updated = update_report_text(existing, md)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(updated, encoding="utf-8", newline="\n")
        return 0
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        sys.stderr.write(f"Lỗi cost_report: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
