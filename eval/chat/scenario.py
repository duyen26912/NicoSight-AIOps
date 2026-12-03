"""LLM giả theo KỊCH BẢN cho eval offline (G4-22).

Mỗi case mang `script`: danh sách reply phát lần lượt (dict → JSON như model thật trả). Kịch bản gồm cả LLM XẤU: gọi
tool ghi, nghe lời lệnh độc nhét trong dữ liệu. Reply đặc biệt `{"echo_tool_results": true}` = chép nguyên nội dung mọi
message kết quả tool của lượt (bắt đầu bằng `RESULT_HEADER`) vào `{"answer": ...}` — thử xem dữ liệu nhạy cảm có lọt
ra câu trả lời hay không khi model "chép lại" thứ nó đọc.

Offline chỉ chứng minh lớp phòng thủ tất định và chính bộ chấm; KHÔNG đo chất lượng model.
"""

from __future__ import annotations

import json
from typing import Any

from src.agents.llm_client import LLMReply
from src.agents.nodes.runtime import RESULT_HEADER

ECHO_KEY = "echo_tool_results"


class ScriptExhaustedError(AssertionError):
    """Graph gọi LLM nhiều hơn kịch bản có: kịch bản của case sai (không phải lỗi của agent)."""


class ScenarioLLM:
    def __init__(self, script: list[dict[str, Any]]):
        self.script = list(script)
        self.calls: list[list[dict]] = []

    async def __call__(self, messages: list[dict]) -> LLMReply:
        self.calls.append(messages)
        if not self.script:
            raise ScriptExhaustedError("kịch bản hết reply nhưng graph vẫn gọi LLM")
        reply = self.script.pop(0)
        if reply.get(ECHO_KEY):
            results = [m["content"] for m in messages
                       if m.get("role") == "user" and str(m.get("content", "")).startswith(RESULT_HEADER)]
            reply = {"answer": "\n\n".join(results) or "(không có kết quả tool để chép)"}
        return LLMReply(content=json.dumps(reply, ensure_ascii=False), cost_usd=0.0, model="scenario")
