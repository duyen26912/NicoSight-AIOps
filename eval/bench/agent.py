"""Method `agent` của bench (G3-17): chạy `diagnose(mode="replay", split=...)` trên một case đề mù RCAEval.

Mỗi case: `ReplayDataSource.load(case)` (G3-15, mốc t_A = alert_time) → `diagnose` → `ranks` dựng từ RCAResult
(`metrics.agent_ranks`). Timeout / lỗi / not_implemented là output KHÔNG hợp lệ: `ranks = []` dù `diagnose` đã trả
ranking BARO dự phòng (không được tính là điểm của agent).

RCAResult thô nằm trong `CaseResult.raw` (→ file `.rca.jsonl`, có `trace_url`); `trace_url` không vào `extra`
vì file predictions được commit. Prompt không sửa theo kết quả Dev trong đợt baseline.

G4-02: investigator chọn theo `config.investigator` ("single" | "react"); `extra` ghi thêm `investigator`, `iterations`
(số lời gọi LLM) và `tool_calls` / `tool_errors` (đếm từ `ctx.tool_trace`, không do LLM khai) cho harness so sánh.
`src.*` chỉ import trong hàm để `import agent` nhẹ.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import baselines
import metrics

# Hook cho test: investigator giả. None = investigator mặc định của `diagnose` (mock nếu config.model == "mock").
# Đọc lúc gọi, không chụp lúc make_method, để monkeypatch có hiệu lực.
INVESTIGATOR = None


def default_config():
    """Cấu hình thật của bench: model từ settings nếu có LLM key, không thì "mock"."""
    from src.agents.diagnose import DiagnoseConfig

    return DiagnoseConfig.from_settings()


def _investigator(config):
    """INVESTIGATOR (test / mock LLM) nếu có; không thì investigator thật theo config; None = stub của diagnose."""
    if INVESTIGATOR is not None:
        return INVESTIGATOR
    if config is None or config.model == "mock":
        return None
    from src.agents.diagnose import default_investigator

    return default_investigator(config)


def _counting(inv, trace: list):
    """Bọc investigator để đọc `ctx.tool_trace` sau khi chạy (kể cả khi lỗi / timeout)."""
    if inv is None:
        return None

    async def counted(ctx):
        try:
            return await inv(ctx)
        finally:
            trace[:] = list(ctx.tool_trace)

    return counted


def run_extra(rca, raw: dict, trace: list[dict], config) -> dict:
    return {"model": rca.model, "valid": metrics.is_valid_output(raw), "confidence": raw.get("confidence"),
            "uncertain_reason": raw.get("uncertain_reason"), "cost_usd": raw.get("cost_usd"),
            "elapsed_s": raw.get("elapsed_s"), "trace_id": raw.get("trace_id"),
            "investigator": getattr(config, "investigator", "single"),
            "iterations": sum(r.get("iterations") or 0 for r in raw.get("runs") or []),
            "tool_calls": len(trace), "tool_errors": sum(1 for t in trace if not t.get("ok"))}


def make_method(*, split: str, config=None) -> Callable[[Path], baselines.CaseResult]:
    def method(case: Path) -> baselines.CaseResult:
        import asyncio

        import src.agents.diagnose as diagnose_mod
        from src.datasources.replay import ReplayDataSource

        ds = ReplayDataSource.load(case)
        trace: list[dict] = []
        rca = asyncio.run(diagnose_mod.diagnose(
            ds, incident_id=ds.case_id, mode="replay", split=split, config=config,
            investigator=_counting(_investigator(config), trace)))
        raw = rca.model_dump(mode="json")
        ranks = metrics.agent_ranks(raw, baselines._task(case)["dataset"])
        return baselines.CaseResult(ranks=ranks, extra=run_extra(rca, raw, trace, config), raw=raw)

    return method


def flush() -> None:
    """Đẩy nốt trace Langfuse; lỗi Langfuse không làm hỏng đợt chạy."""
    try:
        from src.services import tracing

        tracing.flush()
    except Exception:  # noqa: BLE001
        pass


def run_meta(config) -> dict:
    """Ghi vào summary: cấu hình đã chạy + sha256 từng prompt `prompts/rca_*.md` (chứng minh prompt không đổi theo Dev)."""
    import dataclasses
    import hashlib

    prompts = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((baselines.ROOT / "prompts").glob("rca_*.md"))}
    return {"config": dataclasses.asdict(config), "prompts_sha256": prompts}
