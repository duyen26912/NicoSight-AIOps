-- G5-30 (PRD E.10): sổ các bước của một lần chẩn đoán live, nguồn cho tab "Quá trình chẩn đoán" của dashboard
-- (`GET /incidents/{id}/trace`). Mỗi bước (span của evidence layer, vòng ReAct, tool, lời gọi LLM, checklist,
-- Verifier, tạo đề xuất) là một dòng, ghi khi bước kết thúc, ở MỘT chỗ: `src/services/agent_trace.py` (móc vào
-- `tracing.observe`). Có cả khi tắt Langfuse. input / output đã redact + cắt ngắn; không lưu messages gửi LLM.
-- Chỉ thêm: không sửa / xoá dòng cũ. Không FK tới incidents (cùng lý do với llm_usage, migration 007).
CREATE TABLE agent_steps (
    id bigserial PRIMARY KEY,
    incident_id text NOT NULL CHECK (length(btrim(incident_id)) > 0),
    generation integer NOT NULL CHECK (generation >= 0),        -- lần chẩn đoán của incident (pipeline)
    seq integer NOT NULL CHECK (seq >= 1),                      -- thứ tự BẮT ĐẦU bước trong lần chẩn đoán
    parent_seq integer CHECK (parent_seq >= 1),                 -- bước cha (span bao ngoài); null = gốc
    name text NOT NULL CHECK (length(btrim(name)) > 0),         -- tên span Langfuse: ranking, iteration-2, tool:…
    kind text NOT NULL CHECK (length(btrim(kind)) > 0),         -- span | chain | tool | generation | guardrail | …
    stage text NOT NULL CHECK (stage IN ('pipeline', 'evidence', 'rag', 'investigate', 'verify', 'propose', 'other')),
    status text NOT NULL CHECK (status IN ('ok', 'warning', 'error')),
    status_message text,
    started_at timestamptz NOT NULL,
    ended_at timestamptz NOT NULL,
    input jsonb,
    metadata jsonb,                                             -- round, forced, run_index… (như Langfuse)
    output jsonb,
    model text,
    tokens integer NOT NULL DEFAULT 0 CHECK (tokens >= 0),
    cost_usd double precision NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
    UNIQUE (incident_id, generation, seq)
);

-- Đọc theo incident (mọi lần chẩn đoán, hoặc một lần).
CREATE INDEX agent_steps_incident ON agent_steps (incident_id, generation, seq);

-- Backend (aiops_runtime) chỉ thêm và đọc; default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
REVOKE UPDATE, DELETE, TRUNCATE ON agent_steps FROM aiops_runtime;
GRANT SELECT, INSERT ON agent_steps TO aiops_runtime;
GRANT USAGE, SELECT ON SEQUENCE agent_steps_id_seq TO aiops_runtime;
