-- G6-9 (F8, PRD v2.37): Team Lead review post-mortem sau sự cố: đóng / trả lại / mở lại.
-- Chỉ thêm: mỗi lần review là một dòng với `seq` kế tiếp. `review_status` của incident KHÔNG lưu ở đâu cả, tính lúc
-- đọc từ revision mới nhất (bảng postmortems) + dòng review cuối (`services/postmortem.py::derive_review_status`).
-- `revision`: revision mới nhất lúc review (Lead đang xem đúng revision đó, backend đã kiểm).
-- Ai review nằm ở `actor`; audit `postmortem.review` ghi mọi lần gọi, kể cả bị chặn.
CREATE TABLE postmortem_reviews (
    incident_id text NOT NULL REFERENCES incidents(id),
    seq integer NOT NULL CHECK (seq > 0),
    action text NOT NULL CHECK (action IN ('close', 'return', 'reopen')),
    revision integer NOT NULL CHECK (revision > 0),
    reason text CHECK (reason IS NULL OR length(btrim(reason)) BETWEEN 1 AND 2000),
    actor text NOT NULL CHECK (length(btrim(actor)) > 0),
    at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (incident_id, seq),
    FOREIGN KEY (incident_id, revision) REFERENCES postmortems (incident_id, revision),
    -- Trả lại / mở lại bắt buộc có lý do; đóng thì tùy.
    CONSTRAINT postmortem_reviews_reason_required CHECK (action = 'close' OR reason IS NOT NULL)
);

-- Backend (aiops_runtime) chỉ thêm và đọc; default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
REVOKE UPDATE, DELETE, TRUNCATE ON postmortem_reviews FROM aiops_runtime;
GRANT SELECT, INSERT ON postmortem_reviews TO aiops_runtime;
