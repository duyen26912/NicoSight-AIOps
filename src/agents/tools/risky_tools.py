"""Tên thao tác THAY ĐỔI hệ thống — agent (chẩn đoán lẫn chat) không bao giờ tự chạy.

Thao tác thật (`rollout_restart`, `scale`, `delete_pod`) chỉ chạy qua đề xuất + HITL ở `src/hitl/` (SRE gửi duyệt,
Team Lead duyệt, policy + dry-run kiểm lại). Allowlist tool chỉ đọc (`observability.TOOLS`, `chat_tools.CHAT_TOOLS`)
từ chối mọi tên trong tập này với lỗi `write_forbidden`. `send_email` là tool demo HITL của template, đã bỏ ở G5-06
(chat chỉ đọc), giữ tên để test chặn vẫn phủ.
"""

from src.models.proposal import ALLOWED_ACTIONS

RISKY_TOOL_NAMES: frozenset[str] = frozenset(ALLOWED_ACTIONS) | {"send_email"}
