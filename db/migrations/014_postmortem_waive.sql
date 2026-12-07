-- PRD v2.39 (F8): không phải incident nào cũng cần post-mortem.
-- `review_status` có thêm `not_required` (vẫn tính lúc đọc, không lưu): incident tự resolved, không có HITL và không phải
-- SEV0 / SEV1 kéo dài ≥ 15 phút thì mặc định không cần post-mortem. Team Lead có hai thao tác mới, chỉ khi chưa có
-- revision post-mortem nào:
--   waive   = đóng không cần post-mortem (kể cả incident luật bắt buộc), bắt buộc lý do;
--   require = yêu cầu viết post-mortem cho incident mặc định không cần, bắt buộc lý do.
-- Hai thao tác này không gắn với revision nào nên `revision` là NULL (khóa ngoại tới `postmortems` bỏ qua NULL);
-- close / return / reopen vẫn bắt buộc revision như migration 012. Bảng vẫn chỉ thêm.
ALTER TABLE postmortem_reviews ALTER COLUMN revision DROP NOT NULL;

ALTER TABLE postmortem_reviews DROP CONSTRAINT postmortem_reviews_action_check;
ALTER TABLE postmortem_reviews ADD CONSTRAINT postmortem_reviews_action_check
    CHECK (action IN ('close', 'return', 'reopen', 'waive', 'require'));

ALTER TABLE postmortem_reviews ADD CONSTRAINT postmortem_reviews_revision_by_action
    CHECK ((action IN ('waive', 'require')) = (revision IS NULL));
