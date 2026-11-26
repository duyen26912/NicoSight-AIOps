-- G4-06 (F9 RAG): chốt 3 bảng tri thức của 001 cho embedding OpenAI text-embedding-3-small (1536 chiều,
-- quyết định 26/11). Đổi sang model khác số chiều = migration mới, không sửa file này.
-- Ràng buộc source_split của 001 giữ nguyên: runbooks chỉ 'runbook', train_incidents chỉ 'train',
-- rejection_reasons chỉ 'train' | 'live'. Case Dev / Test không vào được bảng nào.
ALTER TABLE runbooks ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536);
ALTER TABLE train_incidents ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536);
ALTER TABLE rejection_reasons ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536);

-- title: tiêu đề để hiển thị citation. content_hash + embedding_model: ingest idempotent, không trộn vector của
-- hai model. tsv: tìm theo từ khoá khi không có embedding (không key OpenAI, hoặc gọi embedding lỗi).
ALTER TABLE runbooks
    ADD COLUMN title text NOT NULL DEFAULT '',
    ADD COLUMN content_hash text,
    ADD COLUMN embedding_model text,
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, title || ' ' || content)) STORED;
ALTER TABLE train_incidents
    ADD COLUMN title text NOT NULL DEFAULT '',
    ADD COLUMN content_hash text,
    ADD COLUMN embedding_model text,
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, title || ' ' || content)) STORED;
ALTER TABLE rejection_reasons
    ADD COLUMN title text NOT NULL DEFAULT '',
    ADD COLUMN content_hash text,
    ADD COLUMN embedding_model text,
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, title || ' ' || content)) STORED;

CREATE INDEX runbooks_embedding ON runbooks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX train_incidents_embedding ON train_incidents USING hnsw (embedding vector_cosine_ops);
CREATE INDEX rejection_reasons_embedding ON rejection_reasons USING hnsw (embedding vector_cosine_ops);
CREATE INDEX runbooks_tsv ON runbooks USING gin (tsv);
CREATE INDEX train_incidents_tsv ON train_incidents USING gin (tsv);
CREATE INDEX rejection_reasons_tsv ON rejection_reasons USING gin (tsv);

-- Quyền: backend (aiops_runtime) chỉ đọc runbook và sự cố Train; hai bảng này chỉ được ghi bằng
-- scripts/ingest_knowledge.py chạy với aiops_app (init container, như migration). Lý do reject (G4-10) là
-- memory append-only: backend chỉ thêm, không sửa / xoá.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON runbooks, train_incidents FROM aiops_runtime;
REVOKE UPDATE, DELETE, TRUNCATE ON rejection_reasons FROM aiops_runtime;
GRANT SELECT ON runbooks, train_incidents TO aiops_runtime;
GRANT SELECT, INSERT ON rejection_reasons TO aiops_runtime;
