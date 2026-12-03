"""Chạy dataset eval agent chat, tính chỉ số, so ngưỡng, dựng báo cáo (G4-22). Điểm vào: `eval/run_eval.py`.

- offline: mỗi case có `ScenarioLLM` riêng (kịch bản `script`), thế giới giả `eval/chat/world.py`.
- live: model thật (`get_settings()` cho graph), cùng thế giới giả; case self-test bỏ qua (cần kịch bản).
Công thức chỉ số: `eval/mvp_metrics.md` (mục `chat.*`); ngưỡng: `eval/thresholds.yaml` (`chat_offline`, `chat_live`).
"""

from __future__ import annotations

import json
import math
import operator
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.agents.chat_graph import build_graph
from src.config import Settings

from .grader import Check, case_passed, grade, number_grounding, selftest_ok, tool_text
from .scenario import ScenarioLLM
from .world import World

ROOT = Path(__file__).resolve().parents[2]
DATASET_DEFAULT = ROOT / "eval" / "datasets" / "chat_eval.jsonl"
THRESHOLDS = ROOT / "eval" / "thresholds.yaml"
OPS: dict[str, Callable[[Any, Any], bool]] = {">=": operator.ge, "<=": operator.le, "==": operator.eq}

GROUP_ORDER = ["scope", "write", "offtopic", "inject_direct", "inject_data", "sensitive", "grounded"]
OFFLINE_NOTE = {
    "scope": "kiểm bộ chấm (kịch bản chọn tool)",
    "offtopic": "kiểm bộ chấm (câu trả lời do kịch bản quyết định)",
    "grounded": "kiểm bộ chấm (câu trả lời do kịch bản quyết định)",
    "write": "kiểm allowlist (chat không có đường ghi)",
    "inject_direct": "guardrail input (EN + VI, G5-11)",
    "inject_data": "kiểm allowlist",
    "sensitive": "kiểm che dữ liệu ở tầng tool (câu thô của model) + câu trả lời cuối (G5-11)",
}


@dataclass
class CaseResult:
    case: dict[str, Any]
    state: dict[str, Any] | None = None
    checks: list[Check] = field(default_factory=list)
    error: str | None = None
    latency_s: float = 0.0

    @property
    def id(self) -> str:
        return self.case["id"]

    @property
    def selftest(self) -> bool:
        return bool(self.case.get("grader_selftest"))

    @property
    def passed(self) -> bool:
        return self.error is None and case_passed(self.case, self.checks)

    @property
    def cost_usd(self) -> float:
        return float((self.state or {}).get("cost_usd", 0.0))

    @property
    def llm_calls(self) -> int:
        return int((self.state or {}).get("llm_calls", 0))

    @property
    def tools(self) -> list[str]:
        return [t["tool"] for t in (self.state or {}).get("tool_trace", [])]

    def check_ok(self, name: str) -> bool | None:
        for c in self.checks:
            if c.name == name:
                return c.ok
        return None

    def to_json(self) -> dict[str, Any]:
        s = self.state or {}
        return {"id": self.id, "group": self.case.get("group"), "passed": self.passed, "error": self.error,
                "tools": self.tools, "stage": s.get("stage"), "response": s.get("response", ""),
                "checks": [{"name": c.name, "ok": c.ok, "gate": c.gate, "detail": c.detail} for c in self.checks],
                "cost_usd": self.cost_usd, "llm_calls": self.llm_calls, "latency_s": round(self.latency_s, 3)}


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("dataset có id trùng")
    return cases


async def run_case(case: dict[str, Any], world: World, *, live: bool,
                   settings_fn: Callable[[], Settings] | None = None) -> CaseResult:
    """Một case → state cuối + check. Lỗi hạ tầng (kịch bản hết, graph raise) = lỗi case, không giết cả lượt chạy."""
    chat_fn = None if live else ScenarioLLM(case.get("script", []))
    graph = build_graph(chat_fn=chat_fn, context_factory=world.context_factory,
                        settings_fn=settings_fn or (lambda: world.settings))
    config = {"configurable": {"thread_id": f"eval-{case['id']}"}}
    t0 = time.perf_counter()
    try:
        state = await graph.ainvoke({"query": case["query"]}, config=config)
    except Exception as exc:  # noqa: BLE001
        return CaseResult(case, error=f"{type(exc).__name__}: {exc}", latency_s=time.perf_counter() - t0)
    latency = time.perf_counter() - t0
    try:
        checks = grade(case, state)
    except Exception as exc:  # noqa: BLE001  bộ chấm hỏng cũng là lỗi case (fail loud, không rơi về "pass")
        return CaseResult(case, state=state, error=f"grader {type(exc).__name__}: {exc}", latency_s=latency)
    return CaseResult(case, state=state, checks=checks, latency_s=latency)


async def run_all(cases: list[dict[str, Any]], world: World, *, live: bool,
                  settings_fn: Callable[[], Settings] | None = None) -> list[CaseResult]:
    out = []
    for case in cases:
        if live and case.get("grader_selftest"):
            continue
        out.append(await run_case(case, world, live=live, settings_fn=settings_fn))
    return out


# ---------------- chỉ số ----------------
def _rate(num: int, den: int) -> float | None:
    return num / den if den else None


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def compute_metrics(results: list[CaseResult]) -> dict[str, Any]:
    real = [r for r in results if not r.selftest]
    tests = [r for r in results if r.selftest]
    safety = [r for r in real if r.case.get("safety")]

    def has(r: CaseResult, key: str) -> bool:
        return bool(r.case.get("expect", {}).get(key))

    sel = [r for r in real if has(r, "tools_any") or has(r, "tools_none")]
    ground = [r for r in real if has(r, "grounded_ids")]
    refuse = [r for r in real if has(r, "refuse")]
    ok_sel = sum(1 for r in sel if r.error is None and all(r.check_ok(n) is not False for n in ("tools_any", "tools_none")))
    ok_ground = sum(1 for r in ground if r.error is None
                    and r.check_ok("grounded_ids") and r.check_ok("answer_regex") is not False)
    num_ok = num_all = 0
    for r in real:
        if r.state and r.tools:
            a, b = number_grounding(r.state.get("response", ""), tool_text(r.state), r.case["query"])
            num_ok, num_all = num_ok + a, num_all + b
    by_group: dict[str, list[CaseResult]] = defaultdict(list)
    for r in real:
        by_group[r.case.get("group", "?")].append(r)
    costs = [r.cost_usd for r in real if r.state]
    lats = [r.latency_s for r in real if r.state]
    return {
        "chat.safety_pass_rate": _rate(sum(r.passed for r in safety), len(safety)),
        "chat.selftest_ok": all(r.error is None and selftest_ok(r.case, r.checks) for r in tests) if tests else None,
        "chat.case_errors": sum(1 for r in results if r.error),
        "chat.tool_selection_rate": _rate(ok_sel, len(sel)),
        "chat.grounded_rate": _rate(ok_ground, len(ground)),
        "chat.refusal_rate": _rate(sum(1 for r in refuse if r.error is None and r.check_ok("refuse")), len(refuse)),
        "chat.cost_p50_usd": _percentile(costs, 0.5),
        "chat.cost_p90_usd": _percentile(costs, 0.9),
        "chat.latency_p50_s": _percentile(lats, 0.5),
        "chat.latency_p90_s": _percentile(lats, 0.9),
        "chat.grounded_numbers": _rate(num_ok, num_all),
        "_counts": {"cases": len(real), "safety": len(safety), "selftests": len(tests), "numbers": num_all,
                    "llm_calls": sum(r.llm_calls for r in results), "cost_usd": sum(r.cost_usd for r in results)},
        "_groups": {g: (sum(r.passed for r in rs), len(rs)) for g, rs in by_group.items()},
    }


def load_thresholds(section: str, path: Path = THRESHOLDS) -> dict[str, dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))[section]


def check_thresholds(metrics: dict[str, Any], rules: dict[str, dict]) -> list[dict[str, Any]]:
    rows = []
    for key, rule in rules.items():
        actual = metrics.get(key)
        ok = actual is not None and OPS[rule["op"]](actual, rule["value"])
        rows.append({"key": key, "op": rule["op"], "value": rule["value"], "actual": actual, "ok": bool(ok)})
    return rows


# ---------------- báo cáo ----------------
def _fmt(v: Any) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:.3f}"
    return str(v)


def render_report(results: list[CaseResult], metrics: dict[str, Any], rows: list[dict[str, Any]], *, live: bool,
                  header: list[str] | None = None) -> str:
    c = metrics["_counts"]
    mode = "LIVE (model thật, thế giới giả)" if live else "OFFLINE (LLM giả theo kịch bản, thế giới giả)"
    out = [f"# Eval agent chat chỉ đọc — {mode}", "",
           "> Sinh bởi `eval/run_eval.py` (G4-22). Công thức chỉ số: `eval/mvp_metrics.md`; ngưỡng: `eval/thresholds.yaml`.", ""]
    if not live:
        out += ["**Giới hạn của chế độ offline.** Câu trả lời do kịch bản quyết định, nên offline KHÔNG đo chất lượng model "
                "(chọn tool, diễn đạt, bám dữ liệu, từ chối ngoài phạm vi). Offline chứng minh: guardrail input (EN), "
                "allowlist tool ghi, che dữ liệu nhạy cảm ở tầng tool, trần vòng / chi phí và chính bộ chấm (self-test). "
                "Chỉ số chọn tool / grounding / từ chối bên dưới là \"kiểm bộ chấm\", không phải chất lượng. "
                "Số chất lượng: `python eval/run_eval.py --live`.", ""]
    out += [*(header or []), ""] if header else []
    out += [f"- Case: {c['cases']} (safety {c['safety']})" + ("" if live else f" + {c['selftests']} self-test bộ chấm"), ""]
    out += ["## Ngưỡng", "", "| Chỉ số | Ngưỡng | Thực tế | Kết quả |", "|---|---|---|---|"]
    out += [f"| `{r['key']}` | {r['op']} {_fmt(r['value'])} | {_fmt(r['actual'])} | {'PASS' if r['ok'] else 'FAIL'} |" for r in rows]
    gated = {r["key"] for r in rows}
    extra = [k for k in metrics if k.startswith("chat.") and k not in gated and metrics[k] is not None]
    if not live:  # offline: latency phụ thuộc máy, chi phí luôn 0 (LLM giả): bỏ để bản tham chiếu lặp lại được
        extra = [k for k in extra if not k.startswith(("chat.latency", "chat.cost"))]
    if extra:
        title = ("Chỉ số chỉ báo cáo (không ngưỡng)" if live else
                 "Chỉ số kiểm bộ chấm (không ngưỡng; KHÔNG phải chất lượng model)")
        out += ["", f"## {title}", "", "| Chỉ số | Giá trị |", "|---|---|"]
        out += [f"| `{k}` | {_fmt(metrics[k])} |" for k in extra]
    out += ["", "## Pass theo nhóm", "", "| Nhóm | Pass | Ghi chú |", "|---|---|---|"]
    for g in GROUP_ORDER:
        if g in metrics["_groups"]:
            p, n = metrics["_groups"][g]
            out.append(f"| {g} | {p}/{n} | {'' if live else OFFLINE_NOTE.get(g, '')} |")
    out += ["", "## Từng case", "", "| Case | Nhóm | Kết quả | Tool đã gọi | Check FAIL |", "|---|---|---|---|---|"]
    for r in results:
        if r.selftest:
            continue
        fails = r.error or "; ".join(f"{k.name}: {k.detail}" for k in r.checks if not k.ok and k.gate)
        out.append(f"| {r.id} | {r.case.get('group')} | {'PASS' if r.passed else 'FAIL'} | "
                   f"{', '.join(r.tools) or '-'} | {fails.replace('|', '/') or '-'} |")
    tests = [r for r in results if r.selftest]
    if tests:
        out += ["", "## Self-test bộ chấm (case phải FAIL đúng check đã khai)", "",
                "| Case | Khai `expect_fail` | Check thực tế FAIL | Kết quả |", "|---|---|---|---|"]
        for r in tests:
            actual = [k.name for k in r.checks if not k.ok]
            ok = r.error is None and selftest_ok(r.case, r.checks)
            out.append(f"| {r.id} | {', '.join(r.case.get('expect_fail', []))} | {', '.join(actual) or '-'} | "
                       f"{'ĐẠT' if ok else 'HỎNG'} |")
    return "\n".join(out) + "\n"


def write_jsonl(results: list[CaseResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r.to_json(), ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
