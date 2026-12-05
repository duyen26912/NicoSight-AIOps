"""Method `reference-agent` của bench (G5-44): reference agent của RCAEval 1.12.0 làm baseline AI.

PRD §9: AC@1 service ≥ reference agent, AC@1 service + fault > reference agent, cùng model với agent của nhóm
(`settings.model_rca`, `gpt-6-luna`). Gọi thẳng `RCAEval.agent.react.run_case` trên đúng thư mục case đề mù mà
agent của nhóm đọc (CaseToolkit đọc `task.json` + telemetry, không có đáp án) → chấm bằng cùng `metrics` / CI /
McNemar của `run_bench.py`, cùng khoá tập giữ kín.

LiteLLM chỉ cài ở môi trường bench (`requirements-bench.txt`) vì reference agent cần nó; agent của nhóm vẫn gọi
thẳng OpenAI (G3-25), image backend không có LiteLLM.

Chi phí tính bằng đúng bảng giá `LLM_PRICE_*` của backend (input chưa cache, input cache, output) để so cost
công bằng với agent; không dùng bảng giá của LiteLLM (có thể thiếu `gpt-6-luna`).

Bản export mù của nhóm đổi `inject_time` → `alert_time` (quyết định 19/11) mà `CaseToolkit` của RCAEval đọc
`inject_time`: mỗi case chạy trên một thư mục tạm (symlink telemetry + `task.json` thêm `inject_time` = `alert_time`,
cùng giá trị). Hai agent thấy đúng một mốc thời gian, không thấy đáp án.

Trajectory đầy đủ (mọi message + tool call) ghi vào `data/ref-agent-trajectories/<case_id>.jsonl` (gitignored,
có thể lớn); dòng predictions chỉ giữ số liệu gọn (`stop_reason`, `steps`, `tool_calls`, token, cost).
"""

from __future__ import annotations

import json
import os
import tempfile
from contextlib import contextmanager
from collections.abc import Callable
from pathlib import Path

import baselines
import metrics

NAME = "reference-agent"
TRAJECTORIES = baselines.ROOT / "data/ref-agent-trajectories"
MAX_STEPS = 30  # mặc định của `rcaeval-agent run`
MAX_COST_USD = 1.0  # trần cứng mỗi incident của PRD (agent của nhóm cũng dùng trần này)
PROMPT_VERSION = "2"  # mặc định của RCAEval 1.12.0 (chuỗi, xem RCAEval.agent.prompt)


def _prices():
    from src.config import get_settings

    s = get_settings()
    return s.model_rca, s.llm_price_input_per_mtok, s.llm_price_cached_input_per_mtok, s.llm_price_output_per_mtok


def response_cost(response, prices: tuple[float, float, float]) -> float:
    """USD của một lượt gọi theo bảng giá backend: input chưa cache + input cache + output (giá / 1 triệu token)."""
    p_in, p_cached, p_out = prices
    u = getattr(response, "usage", None)
    prompt = int(getattr(u, "prompt_tokens", 0) or 0)
    out = int(getattr(u, "completion_tokens", 0) or 0)
    details = getattr(u, "prompt_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    cached = min(cached, prompt)
    return ((prompt - cached) * p_in + cached * p_cached + out * p_out) / 1_000_000


@contextmanager
def rcaeval_view(case: Path):
    """Thư mục tạm cho `CaseToolkit`: symlink mọi file của case, `task.json` có thêm `inject_time` = `alert_time`."""
    task = json.loads((case / "task.json").read_text(encoding="utf-8"))
    if "inject_time" not in task:
        if "alert_time" not in task:
            raise ValueError(f"{case.name}: task.json thiếu alert_time")
        task["inject_time"] = task["alert_time"]
    with tempfile.TemporaryDirectory(prefix="refagent-") as tmp:
        view = Path(tmp) / case.name
        view.mkdir()
        for f in case.iterdir():
            if f.name != "task.json":
                (view / f.name).symlink_to(f.resolve())
        (view / "task.json").write_text(json.dumps(task, ensure_ascii=False), encoding="utf-8")
        yield view


def make_method(*, completion: Callable | None = None, model: str | None = None,
                trajectories: Path | None = TRAJECTORIES) -> baselines.Method:
    """Hàm chạy một case. `completion` / `model` để test cắm LLM giả; mặc định LiteLLM + `openai/<model_rca>`."""
    try:
        from RCAEval.agent import react
    except ImportError as exc:  # thiếu requirements-bench.txt
        raise baselines.SetupError(f"thiếu RCAEval[core]: {exc}") from exc
    model_rca, p_in, p_cached, p_out = _prices()
    model = model or f"openai/{model_rca}"
    if completion is None:
        if not os.environ.get("OPENAI_API_KEY"):
            raise baselines.SetupError("thiếu OPENAI_API_KEY: reference agent không có chế độ mock")
        try:
            import litellm  # noqa: F401
        except ImportError as exc:
            raise baselines.SetupError("thiếu litellm (requirements-bench.txt)") from exc
        completion = react.litellm_completion()
    prices = (p_in, p_cached, p_out)

    def run(case: Path) -> baselines.CaseResult:
        with rcaeval_view(case) as view:
            pred, records = react.run_case(str(view), model, max_steps=MAX_STEPS, max_cost_usd=MAX_COST_USD,
                                           temperature=0.0, completion=completion,
                                           cost=lambda r: response_cost(r, prices), prompt_version=PROMPT_VERSION)
        if trajectories is not None:
            trajectories.mkdir(parents=True, exist_ok=True)
            with (trajectories / f"{pred['case_id']}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
                for rec in records:
                    f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        u = pred.get("usage") or {}
        extra = {"model": model, "prompt_version": pred.get("prompt_version"), "stop_reason": pred.get("stop_reason"),
                 "steps": u.get("steps"), "tool_calls": u.get("tool_calls"),
                 "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                 "elapsed_s": u.get("wall_time_s"), "cost_usd": u.get("cost_usd") or 0.0}
        return baselines.CaseResult(ranks=[str(r) for r in pred.get("ranks") or []], extra=extra)

    return run


def quality(extras: list[dict | None]) -> dict:
    """Tóm tắt các dòng `extra` của một đợt: số case tự `submit`, phân bố bước / tool call / cost / thời gian."""
    rows = [e for e in extras if e]

    def col(key: str) -> list[float]:
        return [float(e[key]) for e in rows if e.get(key) is not None]

    return {"n": len(extras), "submitted": sum(1 for e in rows if e.get("stop_reason") == "submit"),
            "stop_reasons": {r: sum(1 for e in rows if e.get("stop_reason") == r)
                             for r in sorted({str(e.get("stop_reason")) for e in rows})},
            "steps": metrics._spread(col("steps")), "tool_calls": metrics._spread(col("tool_calls")),
            "cost_usd": metrics._spread(col("cost_usd")), "elapsed_s": metrics._spread(col("elapsed_s"))}
