-- G6-12 (PRD E.8): lịch sử chat trợ lý AI lâu dài, gắn với người hỏi. Một nguồn cho cả ngữ cảnh LLM (đọc lại
-- `CHAT_HISTORY_TURNS` lượt gần nhất mỗi câu hỏi) lẫn lịch sử trên dashboard (`GET /chat/sessions`). Thay checkpointer
-- trong RAM (`BoundedMemorySaver`): restart backend không mất ngữ cảnh. Không dùng `PostgresSaver` của langgraph
-- (chỉ cần cặp hỏi / đáp đã che, xem JOURNAL). Ghi / đọc ở MỘT chỗ: `src/services/chat_history.py`.
-- `session_id` = id client gửi (uuid4().hex). Session của người khác → API trả 404, không lộ là cuộc tồn tại.
-- Không tự xoá: người dùng ẩn cuộc bằng `deleted_at` (DELETE /chat/sessions/{id}).
CREATE TABLE chat_sessions (
    id text PRIMARY KEY CHECK (id ~ '^[a-f0-9]{32}$'),
    owner text NOT NULL CHECK (length(btrim(owner)) > 0),
    title text NOT NULL CHECK (length(title) <= 60),            -- câu hỏi đầu, cắt 60 ký tự
    -- Chat cạnh trang incident (G5-22): incident của câu hỏi đầu. Xoá incident không xoá lịch sử chat.
    incident_id text REFERENCES incidents(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz
);

-- Danh sách cuộc của một người, mới nhất trước (`GET /chat/sessions`).
CREATE INDEX chat_sessions_owner_recent ON chat_sessions (owner, updated_at DESC, id DESC) WHERE deleted_at IS NULL;

-- Mỗi câu hỏi là một dòng với `seq` kế tiếp (khoá hàng session FOR UPDATE khi ghi: hai tab gửi cùng lúc không đụng).
-- `answer`: bản đã qua guardrail output (che thẻ / email / token); `tool_calls`: như ChatToolCall, output đã che,
-- cắt ≤ 4.000 ký tự. Không lưu `incident_context` (đọc lại mỗi lượt) hay messages gửi LLM.
CREATE TABLE chat_turns (
    session_id text NOT NULL REFERENCES chat_sessions(id),
    seq integer NOT NULL CHECK (seq > 0),
    question text NOT NULL,
    answer text NOT NULL,
    tool_calls jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(tool_calls) = 'array'),
    partial boolean NOT NULL DEFAULT false,
    cost_usd double precision NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, seq)
);

-- Backend (aiops_runtime): default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
-- chat_sessions: chỉ sửa được title / updated_at / deleted_at (ẩn cuộc), không đổi owner, không xoá hàng.
REVOKE UPDATE, DELETE, TRUNCATE ON chat_sessions FROM aiops_runtime;
GRANT SELECT, INSERT ON chat_sessions TO aiops_runtime;
GRANT UPDATE (title, updated_at, deleted_at) ON chat_sessions TO aiops_runtime;
-- chat_turns: chỉ thêm và đọc.
REVOKE UPDATE, DELETE, TRUNCATE ON chat_turns FROM aiops_runtime;
GRANT SELECT, INSERT ON chat_turns TO aiops_runtime;
