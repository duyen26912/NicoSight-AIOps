# Đợt bd2 (G5-28) — deploy lỗi + rollout undo qua HITL, vòng đầy đủ

Viết và commit TRƯỚC khi tiêm (cùng `plan.yaml`). Purpose `report`, báo cáo tách riêng khỏi 7 kịch bản Track C gốc.

- Máy: `k3s-docker` (testing / bench, không CD; `khuathieu-server` đang chạy test khác). Backend + web
  `sha-5bcb799b3d6226de1d7cd956b0947eaab4b2f219` (develop sau G5-27, #184), apply tay `manifests/aiops/{backend,web}.yaml`
  như G5-13; `kubectl diff` trước khi apply chỉ có image, Secret `aiops-changes` (optional), env APP_ENV / APP_VERSION của web.
- Runner: `run_bench.py run --batch bd2 --user sre2` (tiêm bằng sre2). Runner KHÔNG submit / approve.
- Người thật: khi agent tạo đề xuất `draft`, `sre1` gửi duyệt và `lead1` duyệt trên dashboard, nếu đề xuất là
  `rollout_undo productcatalogservice`. Đề xuất khác (hoặc không có đề xuất) thì **không** duyệt, ghi lại như kết quả.
- Đo thêm so với bd1: đề xuất là `rollout_undo` (tỉ lệ), revision chốt `from_revision → revision`, kết cục
  (`executed` / `rolled_back` / `escalated`), thời gian tiêm → `executed` (gồm thời gian người duyệt, ghi riêng
  tiêm → draft và draft → executed), env `EXTRA_LATENCY` mất trước mốc tự gỡ 10 phút, sổ thay đổi ghi revision undo
  `source=hitl`, sự cố F10 kết thúc kiểu `chaos.clear_external` (không phải `chaos.expire`).
