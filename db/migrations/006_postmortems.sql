-- G5-03 (F8, PRD v2.10): post-mortem SRE đã sửa và lưu. Bản nháp không lưu (sinh lại từ incident + audit mỗi lần đọc).
-- Chỉ thêm: mỗi lần lưu là một dòng với revision kế tiếp, revision cũ giữ nguyên để xem lại ai sửa gì.
-- Ai lưu + sha256 nội dung nằm ở audit_log (postmortem.save).
CREATE TABLE postmortems (
    incident_id text NOT NULL REFERENCES incidents(id),
    revision integer NOT NULL CHECK (revision > 0),
    sections jsonb NOT NULL CHECK (jsonb_typeof(sections) = 'object'),
    generated_at timestamptz NOT NULL,
    saved_by text NOT NULL CHECK (length(btrim(saved_by)) > 0),
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (incident_id, revision)
);

-- Backend (aiops_runtime) chỉ thêm và đọc; default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
REVOKE UPDATE, DELETE, TRUNCATE ON postmortems FROM aiops_runtime;
GRANT SELECT, INSERT ON postmortems TO aiops_runtime;
