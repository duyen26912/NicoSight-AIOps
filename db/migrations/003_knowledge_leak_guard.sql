-- G4-09 (F9 RAG, hard rule PRD §7.4): kho tri thức không được chứa đề đánh giá.
-- Cùng luật với src/services/knowledge_guard.py, đặt ở DB để chặn cả đường ghi không qua scripts/ingest_knowledge.py
-- (vd. backend ghi rejection_reasons lúc chạy, G4-10):
--   1. mọi mã case RCAEval (re<n>-<hệ>-<4 số>) phải thuộc bộ Train re1-ob / re2-ss (Dev / Test = re2-ob,
--      Generalization = re2-tt + re3-ob, đều là bộ khác);
--   2. không có chuỗi inject_time;
--   3. id của train_incidents là đúng một mã case Train.
-- Quét id, source, title, content và metadata. Dữ liệu hiện có (runbook + 215 thẻ Train) đã sạch nên ADD CONSTRAINT
-- kiểm luôn dữ liệu cũ (không NOT VALID).

CREATE FUNCTION knowledge_leak(t text) RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT regexp_replace(lower(coalesce(t, '')), '(^|[^a-z0-9])re(1-ob|2-ss)-[0-9]{4}(?![0-9])', '\1', 'g')
               ~ '(^|[^a-z0-9])re[0-9]-[a-z]{2}-[0-9]{4}($|[^0-9])'
        OR strpos(lower(coalesce(t, '')), 'inject_time') > 0
$$;

ALTER TABLE runbooks ADD CONSTRAINT runbooks_no_eval_leak
    CHECK (NOT knowledge_leak(id || ' ' || source || ' ' || title || ' ' || content || ' ' || metadata::text));
ALTER TABLE train_incidents ADD CONSTRAINT train_incidents_no_eval_leak
    CHECK (NOT knowledge_leak(id || ' ' || source || ' ' || title || ' ' || content || ' ' || metadata::text));
ALTER TABLE train_incidents ADD CONSTRAINT train_incidents_train_case_id
    CHECK (id ~ '^re(1-ob|2-ss)-[0-9]{4}$');
ALTER TABLE rejection_reasons ADD CONSTRAINT rejection_reasons_no_eval_leak
    CHECK (NOT knowledge_leak(id || ' ' || source || ' ' || title || ' ' || content || ' ' || metadata::text));
