"""LLM giả, xác định, để kiểm harness so sánh investigator (G4-02.4) khi chưa chạy LLM thật.

KHÔNG phải baseline và số của nó không dùng cho quyết định: chỉ để chứng minh đường ống (diagnose → bench → bảng)
chạy đủ cột cho cả `single` lẫn `react`. Heuristic chung, không chứa tên service / fault học từ Dev:

- đọc thứ tự top-5 và các dòng bằng chứng `[id] (nguồn, service) ...` trong messages;
- react: `tool_rounds` vòng đầu gọi `get_error_logs` + `get_traces` cho nghi phạm đứng đầu (giao thức JSON);
- kết luận: nghi phạm top-5 đầu tiên có bằng chứng `[bất thường]` hoặc log lỗi từ ≥ 2 nguồn (không có thì hạng 1),
  trích mọi ID của nó, path = [root], loại trừ các nghi phạm còn lại; fault_type theo từ khoá trong bằng chứng.

Token / chi phí ước theo độ dài messages và bảng giá `LLM_PRICE_*` (để cột chi phí có số), không gọi mạng.
"""

from __future__ import annotations

import json
import re

from src.agents.llm_client import LLMReply, cost_from_usage
from src.config import get_settings

_SUSPECT = re.compile(r"^(\d+)\. (\S+) — điểm", re.M)
_EVIDENCE = re.compile(r"^\[(?P<id>[mltg]-\d+)\] \((?P<src>\w+), (?P<svc>[^)]+)\) (?P<text>.*)$", re.M)
_FAULT_WORDS = (("mem", ("oom", "memory", "heap")), ("cpu", ("cpu", "throttle")),
                ("pod_failure", ("crashloop", "pod mới", "không có pod")), ("delay", ("p99", "latency", "chậm")),
                ("loss", ("lỗi", "error", "refused", "unavailable")))


class HeuristicLLM:
    """ChatFn giả. `tool_rounds` = số vòng gọi tool trước khi kết luận (chỉ khi prompt là ReAct)."""

    def __init__(self, *, tool_rounds: int = 1):
        self.tool_rounds = tool_rounds
        self.calls = 0

    async def __call__(self, messages: list[dict]) -> LLMReply:
        self.calls += 1
        text = "\n".join(str(m.get("content") or "") for m in messages)
        react = "agent ReAct" in str(messages[0].get("content") or "")
        rounds = sum(1 for m in messages if m["role"] == "user" and str(m.get("content")).startswith("KẾT QUẢ TOOL"))
        last = str(messages[-1].get("content") or "")
        stopped = "Dừng điều tra" in last or "Không còn lượt" in last
        suspects = [s for _, s in sorted((int(r), s) for r, s in _SUSPECT.findall(text))]
        evidence = list(_EVIDENCE.finditer(text))
        if react and not stopped and rounds < self.tool_rounds and suspects:
            body = {"tool_calls": [{"name": "get_error_logs", "args": {"service": suspects[0]}},
                                   {"name": "get_traces", "args": {"service": suspects[0]}}],
                    "thought": "xem log và trace của nghi phạm đứng đầu"}
        else:
            body = self._conclude(suspects, evidence)
        content = json.dumps(body, ensure_ascii=False)
        tin, tout = len(text) // 4, len(content) // 4
        return LLMReply(content=content, input_tokens=tin, output_tokens=tout, model="mock-llm",
                        cost_usd=cost_from_usage(get_settings(), tin, tout))

    @staticmethod
    def _conclude(suspects: list[str], evidence) -> dict:
        def signals(svc: str) -> set[str]:
            return {e["src"] for e in evidence if e["svc"] == svc and e["src"] in ("metrics", "logs", "traces")
                    and ("[bất thường]" in e["text"] or "dòng log lỗi" in e["text"] or "span lỗi" in e["text"])}

        root = next((s for s in suspects if len(signals(s)) >= 2), suspects[0] if suspects else None)
        if root is None:
            return {"root_cause": None, "summary": "mock: không có nghi phạm"}
        ids = list(dict.fromkeys(e["id"] for e in evidence if e["svc"] == root and e["src"] != "topology"))
        blob = " ".join(e["text"].lower() for e in evidence if e["svc"] == root)
        fault = next((f for f, words in _FAULT_WORDS if any(w in blob for w in words)), None)
        return {
            "ranking": [root] + [s for s in suspects if s != root],
            "root_cause": root,
            "fault_type": fault,
            "propagation_path": [root],
            "evidence_ids": ids,
            "ruled_out": [{"service": s, "reason": "mock: ít dấu hiệu hơn", "evidence_ids": []}
                          for s in suspects if s != root],
            "summary": f"mock: {root} có dấu hiệu bất thường từ nhiều nguồn nhất.",
            "recommendation": None,
        }
