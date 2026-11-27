-- G4-14 (F9, PRD v2.5): Team Lead thu hồi một lý do reject sai / lỗi thời trong memory.
-- Memory vẫn chỉ thêm: không sửa / xoá dòng rejection_reasons, mà thêm một dòng thu hồi ở bảng riêng.
-- Agent (KnowledgeStore) bỏ qua lý do có dòng thu hồi. Mỗi lý do thu hồi tối đa 1 lần (khoá chính).
CREATE TABLE rejection_retractions (
    rejection_id text PRIMARY KEY REFERENCES rejection_reasons(id),
    retracted_by text NOT NULL CHECK (length(btrim(retracted_by)) > 0),
    retracted_at timestamptz NOT NULL DEFAULT now(),
    reason text NOT NULL CHECK (length(btrim(reason)) >= 3),
    -- Cùng luật chống rò rỉ đề đánh giá với 3 bảng tri thức (migration 003).
    CONSTRAINT rejection_retractions_no_eval_leak
        CHECK (NOT knowledge_leak(rejection_id || ' ' || retracted_by || ' ' || reason))
);

-- Backend (aiops_runtime) chỉ thêm và đọc; default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
REVOKE UPDATE, DELETE, TRUNCATE ON rejection_retractions FROM aiops_runtime;
GRANT SELECT, INSERT ON rejection_retractions TO aiops_runtime;
