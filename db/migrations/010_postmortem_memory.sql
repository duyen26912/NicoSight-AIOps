-- G5-29.1 (F8 + F9, PRD v2.27): post-mortem SRE đã lưu thành memory live của agent.
-- `memory` của một revision: {"use": bool, "service": text|null, "fault_type": text|null,
--                             "remediation": "effective"|"not_effective"|"unknown"}.
-- NULL = revision lưu trước v2.27 hoặc không gửi khối memory: không dùng làm kinh nghiệm.
-- Bảng vẫn chỉ thêm (migration 006): đổi memory = lưu revision mới; agent đọc revision mới nhất của mỗi incident.
ALTER TABLE postmortems ADD COLUMN memory jsonb;

ALTER TABLE postmortems ADD CONSTRAINT postmortems_memory_shape CHECK (
    memory IS NULL OR (
        jsonb_typeof(memory) = 'object'
        AND jsonb_typeof(memory->'use') = 'boolean'
        AND COALESCE(memory->>'remediation', 'unknown') IN ('effective', 'not_effective', 'unknown')
        AND (memory->>'use' = 'false' OR length(btrim(COALESCE(memory->>'service', ''))) > 0)
    )
);

-- Cùng luật chống rò rỉ đề đánh giá với kho RAG (migration 003): post-mortem dùng làm kinh nghiệm không được nhắc
-- case RCAEval ngoài Train hay inject_time. Post-mortem không dùng làm kinh nghiệm thì không bị chặn (SRE vẫn lưu được).
ALTER TABLE postmortems ADD CONSTRAINT postmortems_memory_no_eval_leak CHECK (
    memory IS NULL OR memory->>'use' = 'false' OR NOT knowledge_leak(sections::text || ' ' || memory::text)
);
