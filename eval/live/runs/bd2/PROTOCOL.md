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

## Phụ lục (04/12, trước lần tiêm đầu tiên): duyệt tự động theo ủy quyền

Chủ dự án (Khuất Duy Hiếu) ủy quyền tự động hóa bước người: script `approve_bd2.py` (chạy trên k3s-docker, cạnh
runner) đăng nhập `sre1` gửi duyệt và `lead1` duyệt, qua đúng API như dashboard (policy, SoD, IC, recheck dry-run vẫn
chạy ở backend). Luật cố định, viết trước khi tiêm: chỉ duyệt đề xuất `draft` do `agent` tạo, `rollout_undo`
`productcatalogservice`, dry-run OK, incident mở sau khi bắt đầu đợt; còn lại không làm gì (ghi log). Vì vậy thời gian
draft → executed trong đợt này là thời gian máy, **không** đo thời gian người duyệt; report ghi rõ.

## Phụ lục 2 (04/12 ~09:40 UTC, trước khi chạy tiếp): dừng giữa đợt, agent đổi

- c01 xong. c02 lượt đầu: undo 4→3 đúng, rồi incident trễ → undo 5→4 áp lại bản lỗi (lỗi G5-27, duyệt tự động theo
  luật trên). Dừng runner + script duyệt, Team Lead reset. Lượt c02 này lưu ở `cases/c02.aborted.json`, báo cáo riêng.
- Sửa: PR #186 (`b7bcc91`, Track B S121). k3s-docker apply `sha-b7bcc91f0d699a08a7c13b8fda2495d79fba8cbb`.
- Chạy tiếp cùng `plan.yaml`: runner tiêm lại c02 (chưa `case_done`) rồi c03, trên bản sửa. Luật duyệt **không đổi**
  (vẫn không kiểm diff) để đo lớp chặn của hệ thống. Report ghi c01 / c02-aborted trên `sha-5bcb799`, c02 / c03 trên
  `sha-b7bcc91`.
