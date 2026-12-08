"""Method `agent` của bench (G3-17): chạy `diagnose(mode="replay", split=...)` trên một case đề mù RCAEval.

Mỗi case: `ReplayDataSource.load(case)` (G3-15, mốc t_A = alert_time) → `diagnose` → `ranks` dựng từ RCAResult
(`metrics.agent_ranks`). Timeout / lỗi / not_implemented là output KHÔNG hợp lệ: `ranks = []` dù `diagnose` đã trả
ranking BARO dự phòng (không được tính là điểm của agent).

RCAResult thô nằm trong `CaseResult.raw` (→ file `.rca.jsonl`, có `trace_url`); `trace_url` không vào `extra`
vì file predictions được commit. Prompt không sửa theo kết quả Dev trong đợt baseline.

G4-02: investigator chọn theo `config.investigator` ("single" | "react"); `extra` ghi thêm `investigator`, `iterations`
(số lời gọi LLM) và `tool_calls` / `tool_errors` (đếm từ `ctx.tool_trace`, không do LLM khai) cho harness so sánh.
`src.*` chỉ import trong hàm để `import agent` nhẹ.

G6-19: app profile chọn theo bộ dữ liệu của từng case (`DATASET_PROFILES`, qua `use_profile`), vì một đợt có thể lẫn
nhiều app (Generalization = RE2-TT + RE3-OB). Bộ không có trong bảng (re1-ob, re2-ob, re3-ob) giữ profile của process
(mặc định `online-boutique`), nên Dev / Test không đổi. `extra.app_profile` ghi profile đã dùng.

G6-21: thêm `agent-single` (investigator single) và `agent-noA` (react, tắt quy tắc gợi ý thống kê A =
`DIAGNOSE_REACT_HINT_RULE`) để chạy cấu hình phụ trên tập giữ kín: khoá "chỉ chạy 1 lần" kiểm theo (split, method).
Cờ A không nằm trong `DiagnoseConfig` nên đặt qua `SETTINGS` (ghi đè settings trong lúc chạy từng case) và ghi giá
trị thực vào `run_meta`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import baselines
import metrics

# Hook cho test: investigator giả. None = investigator mặc định của `diagnose` (mock nếu config.model == "mock").
# Đọc lúc gọi, không chụp lúc make_method, để monkeypatch có hiệu lực.
INVESTIGATOR = None

# Biến thể của method agent (G4-08): `agent` = cấu hình mặc định (RAG theo RAG_ENABLED, mặc định bật);
# `agent-norag` = cùng agent, tắt RAG (ablation F9). Tên khác nhau để report giữ cả hai dòng.
# G6-21: `agent-single` = investigator single (đường lùi, 1 lời gọi LLM); `agent-noA` = react, tắt quy tắc A.
METHODS: dict[str, dict] = {"agent": {}, "agent-norag": {"use_rag": False},
                            "agent-single": {"investigator": "single"}, "agent-noA": {"investigator": "react"}}
# Ghi đè settings (không thuộc DiagnoseConfig) theo method, áp trong lúc chạy mỗi case.
SETTINGS: dict[str, dict] = {"agent-noA": {"diagnose_react_hint_rule": False}}


# Bộ dữ liệu RCAEval không phải Online Boutique → app profile (profiles/<tên>.yaml). Thiếu = profile của process.
DATASET_PROFILES: dict[str, str] = {"re2-tt": "train-ticket", "re2-ss": "sock-shop"}


def default_config(method: str = "agent"):
    """Cấu hình thật của bench: model từ settings nếu có LLM key, không thì "mock"."""
    from src.agents.diagnose import DiagnoseConfig

    return DiagnoseConfig.from_settings(**METHODS[method])


def require_knowledge(config) -> None:
    """RAG bật + model thật mà kho tri thức trống / không có DB → `SetupError` (không chạy ra số "có RAG" giả).

    Bài học G4-10: test DB (`persistence_db`) truncate kho trên chính Postgres local của devbox; một đợt Dev chạy sau
    đó cho 0/30 citation mà vẫn trông như kết quả thật."""
    if not getattr(config, "use_rag", False) or config.model == "mock":
        return
    from src.services.vector_store import get_knowledge_store

    store = get_knowledge_store()
    if store is None:
        raise baselines.SetupError("RAG bật nhưng không có DATABASE_URL (kho tri thức). Dùng --method agent-norag "
                                   "hoặc đặt DATABASE_URL")
    with store.database.transaction() as conn:
        n = conn.execute("SELECT (SELECT count(*) FROM runbooks) + (SELECT count(*) FROM train_incidents)").fetchone()[0]
    if n == 0:
        raise baselines.SetupError("Kho tri thức trống (runbooks + train_incidents = 0): chạy "
                                   "scripts/ingest_knowledge.py trước")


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
            "tool_calls": len(trace), "tool_errors": sum(1 for t in trace if not t.get("ok")),
            "citations": [c["ref"] for c in raw.get("citations") or []]}


@contextmanager
def settings_override(overrides: dict | None) -> Iterator[None]:
    """Đặt tạm các trường của `get_settings()` (singleton) rồi trả lại giá trị cũ, kể cả khi lỗi."""
    if not overrides:
        yield
        return
    from src.config import get_settings

    s = get_settings()
    old = {k: getattr(s, k) for k in overrides}
    try:
        for k, v in overrides.items():
            setattr(s, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(s, k, v)


def make_method(*, split: str, config=None, settings: dict | None = None) -> Callable[[Path], baselines.CaseResult]:
    """`settings`: ghi đè settings khi chạy mỗi case (`SETTINGS[method]`)."""

    def method(case: Path) -> baselines.CaseResult:
        import asyncio
        from contextlib import nullcontext

        import src.agents.diagnose as diagnose_mod
        from src.app_profile import get_profile, use_profile
        from src.datasources.replay import ReplayDataSource

        dataset = baselines._task(case)["dataset"]
        ref = DATASET_PROFILES.get(dataset)
        ds = ReplayDataSource.load(case)
        trace: list[dict] = []
        with use_profile(ref) if ref else nullcontext(), settings_override(settings):
            profile = get_profile().name
            rca = asyncio.run(diagnose_mod.diagnose(
                ds, incident_id=ds.case_id, mode="replay", split=split, config=config,
                investigator=_counting(_investigator(config), trace)))
        raw = rca.model_dump(mode="json")
        ranks = metrics.agent_ranks(raw, dataset)
        extra = run_extra(rca, raw, trace, config) | {"app_profile": profile}
        return baselines.CaseResult(ranks=ranks, extra=extra, raw=raw)

    return method


def flush() -> None:
    """Đẩy nốt trace Langfuse; lỗi Langfuse không làm hỏng đợt chạy."""
    try:
        from src.services import tracing

        tracing.flush()
    except Exception:  # noqa: BLE001
        pass


def run_meta(config, settings: dict | None = None) -> dict:
    """Ghi vào summary: cấu hình đã chạy + sha256 từng prompt `prompts/rca_*.md` (chứng minh prompt không đổi theo Dev)
    + các cờ settings ảnh hưởng chẩn đoán mà không nằm trong `DiagnoseConfig` (giá trị thực khi chạy, sau ghi đè)."""
    import dataclasses
    import hashlib

    from src.config import get_settings

    prompts = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((baselines.ROOT / "prompts").glob("rca_*.md"))}
    with settings_override(settings):
        s = get_settings()
        flags = {k: getattr(s, k) for k in SETTINGS_RECORDED}
    return {"config": dataclasses.asdict(config), "settings": flags,
            "diagnose_react_hint_rule": flags["diagnose_react_hint_rule"], "prompts_sha256": prompts}


# Cờ settings ghi vào summary (không thuộc DiagnoseConfig nhưng đổi hành vi chẩn đoán).
SETTINGS_RECORDED = ("diagnose_react_hint_rule", "diagnose_fault_hint_guard", "llm_reasoning_effort")
