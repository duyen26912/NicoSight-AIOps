-- G5-26.1 (PRD E.3, v2.23): sổ thay đổi (change events) bền vững. K8s Event chỉ sống ~1 giờ, Deployment giữ tối đa
-- `revisionHistoryLimit` (mặc định 10) ReplicaSet và scale không tạo revision, nên đọc lúc chẩn đoán không đủ: watcher
-- của backend (`src/services/change_watcher.py`) ghi lại từng revision / lần scale của Deployment trong namespace app,
-- webhook `POST /api/v1/changes` nhận thay đổi từ nguồn ngoài K8s (CD, hệ khác). Chỉ thêm: không sửa / xoá dòng cũ.
CREATE TABLE change_events (
    id bigserial PRIMARY KEY,
    at timestamptz NOT NULL,                       -- lúc thay đổi xảy ra (ReplicaSet tạo / lúc watcher thấy scale)
    source text NOT NULL CHECK (source IN ('k8s', 'cicd', 'hitl', 'manual')),
    service text NOT NULL CHECK (length(btrim(service)) > 0),
    kind text NOT NULL CHECK (kind IN ('image', 'env', 'resources', 'replicas', 'rollout', 'other')),
    actor text,                                    -- người / hệ thống gây ra (nếu biết); hitl: người duyệt
    summary text NOT NULL DEFAULT '' CHECK (length(summary) <= 500),  -- dữ liệu, không phải chỉ thị (cắt độ dài)
    ref text,                                      -- Proposal/<id>, commit, URL pipeline...
    revision text,                                 -- revision Deployment, generation, phiên bản
    dedup_key text,                                -- chống ghi trùng khi watcher khởi động lại / webhook gửi lại
    created_at timestamptz NOT NULL DEFAULT now()  -- lúc ghi vào sổ
);

CREATE INDEX change_events_service_at ON change_events (service, at);
CREATE INDEX change_events_at ON change_events (at);
CREATE UNIQUE INDEX change_events_dedup ON change_events (dedup_key) WHERE dedup_key IS NOT NULL;

-- Backend (aiops_runtime) chỉ thêm và đọc; default privileges của bootstrap.sql cấp cả UPDATE / DELETE nên gỡ ra.
-- `INSERT ... ON CONFLICT DO NOTHING` chỉ cần quyền INSERT.
REVOKE UPDATE, DELETE, TRUNCATE ON change_events FROM aiops_runtime;
GRANT SELECT, INSERT ON change_events TO aiops_runtime;
GRANT USAGE, SELECT ON SEQUENCE change_events_id_seq TO aiops_runtime;
