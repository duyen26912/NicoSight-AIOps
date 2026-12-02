-- G5-02 (PRD E.9 FinOps): sổ chi phí LLM. Mỗi lượt gọi model chat / embedding thật là một dòng, ghi ở một chỗ
-- (`src/services/llm_usage.py`, gọi từ `llm_client.openai_chat` và `OpenAIEmbedder.embed`). Nguồn số cho
-- `GET /finops/summary`, trần chi phí chat theo ngày (G5-15) và mục Cost & Performance của báo cáo (G5-14).
-- Chỉ thêm: không sửa / xoá dòng cũ. Không FK tới incidents: incident của bench / replay không nằm trong bảng đó.
CREATE TABLE llm_usage (
    id bigserial PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL CHECK (kind IN ('llm', 'embedding')),
    component text NOT NULL CHECK (length(btrim(component)) > 0),  -- rca | chat | ingest | other
    model text NOT NULL CHECK (length(btrim(model)) > 0),
    input_tokens integer NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    cached_input_tokens integer NOT NULL DEFAULT 0 CHECK (cached_input_tokens >= 0),
    output_tokens integer NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    cost_usd double precision NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    latency_ms integer CHECK (latency_ms >= 0),
    ok boolean NOT NULL,
    error text,               -- tên lớp lỗi, không có nội dung (có thể chứa dữ liệu nhạy cảm)
    incident_id text,         -- component rca
    session_id text,          -- component chat
    request_id text,          -- một câu hỏi chat / một lần chẩn đoán
    username text             -- người hỏi chat; null cho agent / Alertmanager
);

CREATE INDEX llm_usage_at ON llm_usage (at);
-- G5-15: tổng chi phí chat hôm nay của một người.
CREATE INDEX llm_usage_chat_user_at ON llm_usage (username, at) WHERE component = 'chat';

-- Backend (aiops_runtime) chỉ thêm và đọc; default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
REVOKE UPDATE, DELETE, TRUNCATE ON llm_usage FROM aiops_runtime;
GRANT SELECT, INSERT ON llm_usage TO aiops_runtime;
GRANT USAGE, SELECT ON SEQUENCE llm_usage_id_seq TO aiops_runtime;
