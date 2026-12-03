"""LLM giả cho test độ tin cậy (G5-12): `ChatFn` async có bộ đếm lời gọi, luôn trả `LLMReply` (không trả `str`).

Dùng với `make_react_investigator(chat, protocol="json")`; `real_diagnose_fn` chạy `diagnose()` THẬT (graph LangGraph)
nên chỉ phần LLM và datasource là giả.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import re

from src.agents.diagnose import DiagnoseConfig, diagnose
from src.agents.llm_client import LLMReply
from src.agents.react_investigator import make_react_investigator
from tests.fixtures.fake_datasource import EXPECTED_PATH, ROOT_CAUSE

_ID_LINE = re.compile(r"^\[(?P<id>[mltg]-\d+)\] \((?P<src>\w+), (?P<svc>[^)]+)\) ", re.M)


class FakeChat:
    """Cơ sở: đếm lời gọi (`calls`); lớp con cài `_reply`."""

    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, messages) -> LLMReply:
        self.calls += 1
        return await self._reply(messages)

    async def _reply(self, messages) -> LLMReply:  # pragma: no cover - lớp con ghi đè
        raise NotImplementedError


class _Raising(FakeChat):
    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.exc = exc

    async def _reply(self, messages):
        raise self.exc


class _Sleeping(FakeChat):
    def __init__(self, seconds: float) -> None:
        super().__init__()
        self.seconds = seconds

    async def _reply(self, messages):
        await asyncio.sleep(self.seconds)
        return LLMReply(content="{}", cost_usd=0.0)


class _Malformed(FakeChat):
    async def _reply(self, messages):
        return LLMReply(content="đây không phải JSON {{{", cost_usd=0.0)


class _Concluding(FakeChat):
    def __init__(self, sources: tuple[str, ...]) -> None:
        super().__init__()
        self.sources = sources

    async def _reply(self, messages):
        text = "\n".join(str(m.get("content") or "") for m in messages if m["role"] in ("user", "tool"))
        ids = list(dict.fromkeys(
            m["id"] for m in _ID_LINE.finditer(text) if m["svc"] == ROOT_CAUSE and m["src"] in self.sources))
        body = {
            "ranking": [ROOT_CAUSE, "checkoutservice", "frontend"],
            "root_cause": ROOT_CAUSE,
            "fault_type": "mem",
            "propagation_path": EXPECTED_PATH,
            "evidence_ids": ids,
            "ruled_out": [{"service": "productcatalogservice", "reason": "latency bình thường", "evidence_ids": []},
                          {"service": "currencyservice", "reason": "không có lỗi", "evidence_ids": []}],
            "summary": "paymentservice hết bộ nhớ, checkout và frontend lỗi theo.",
            "recommendation": {"action": "rollout_restart", "target": ROOT_CAUSE, "replicas": None, "rationale": "x"},
        }
        return LLMReply(content=json.dumps(body), cost_usd=0.0)


def raising(exc: Exception) -> FakeChat:
    return _Raising(exc)


def sleeping(seconds: float) -> FakeChat:
    return _Sleeping(seconds)


def malformed() -> FakeChat:
    return _Malformed()


def concluding(sources: tuple[str, ...]) -> FakeChat:
    """Kết luận paymentservice với `evidence_ids` chỉ lấy từ các nguồn trong `sources` (không trạng thái)."""
    return _Concluding(sources)


def real_diagnose_fn(chat, timeout_s: float = 20.0):
    """`diagnose_fn` cho `DiagnosisPipeline`: chạy `diagnose()` thật với LLM giả.

    Event loop + executor riêng như `run_diagnose` (không `asyncio.run`: nó chờ executor mặc định tới 300 s)."""
    own_timeout_s = timeout_s

    def diagnose_fn(ds, *, incident_id, window, alerts, timeout_s: float = 0.0):
        # timeout do pipeline truyền (150 s) bị bỏ qua: test tự chọn `timeout_s` (chỉ ca chậm dùng giá trị nhỏ)
        loop = asyncio.new_event_loop()
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="diagnose-io")
        loop.set_default_executor(executor)
        try:
            config = DiagnoseConfig(model="fake", investigator="react", use_rag=False, timeout_s=own_timeout_s)
            return loop.run_until_complete(diagnose(
                ds, incident_id=incident_id, mode="live", window=window, alerts=alerts, config=config,
                investigator=make_react_investigator(chat, protocol="json"), knowledge=None))
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
            loop.close()

    return diagnose_fn
