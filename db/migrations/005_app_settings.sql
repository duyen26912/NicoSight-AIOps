-- G4-23: cấu hình lúc chạy do Team Lead sửa trên trang Cài đặt (hiện có: URL công cụ giám sát cho deeplink của
-- dashboard). Lưu trong DB của từng cụm nên testing / production tự tách, không nướng vào image web lúc build.
-- Mỗi khoá một dòng, `value` là JSON; trường null = dùng mặc định của dashboard (http://<hostname>:<NodePort>).
CREATE TABLE app_settings (
    key text PRIMARY KEY CHECK (key ~ '^[a-z][a-z0-9_.]{0,63}$'),
    value jsonb NOT NULL CHECK (jsonb_typeof(value) = 'object'),
    updated_by text NOT NULL CHECK (length(btrim(updated_by)) > 0),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Backend (aiops_runtime) đọc / thêm / sửa; không xoá (đặt lại mặc định = ghi null). Lịch sử sửa nằm ở audit_log.
REVOKE DELETE, TRUNCATE ON app_settings FROM aiops_runtime;
GRANT SELECT, INSERT, UPDATE ON app_settings TO aiops_runtime;
