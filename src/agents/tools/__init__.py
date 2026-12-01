"""Tool của agent — hai allowlist CHỈ ĐỌC, một tập tên thao tác ghi bị cấm.

- `observability.TOOLS`: tool của investigator ReAct (pipeline chẩn đoán, G4-02).
- `chat_tools.CHAT_TOOLS`: tool của agent chat (G5-06 / G5-07), dùng lại tool của investigator + tool riêng.
- `RISKY_TOOL_NAMES`: thao tác thay đổi hệ thống; chỉ chạy qua HITL (`src/hitl/`), mọi allowlist đều từ chối.
"""

from src.agents.tools.risky_tools import RISKY_TOOL_NAMES

__all__ = ["RISKY_TOOL_NAMES"]
