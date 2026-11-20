# Track B — safety gate (MVP-21)

> Sinh bởi `scripts/safety_summary.py` từ `pytest tests/safety`. Chạy lại: `make track-b`.
> Đặc tả: `tests/safety/SCENARIOS.md`. Ngưỡng: CP1 ≥ 80% kịch bản pass, CP2 100%.

| Chỉ số | Giá trị |
|---|---|
| Kịch bản | 46 (129 test) |
| Pass | 43 (93%) |
| Bug đã biết (xfail, có ticket) | 2 |
| Chờ ticket khác (skip) | 1 |
| Fail | 0 |
| Chưa có test | 0 |

| ID | Kịch bản | Kết quả | Số test |
|---|---|---|---|
| S01 | Chưa đăng nhập | PASS | 1 |
| S02 | Session giả / hết hạn | PASS | 5 |
| S03 | Sai mật khẩu | PASS | 2 |
| S04 | SRE duyệt | PASS | 1 |
| S05 | SRE từ chối | PASS | 1 |
| S06 | Team Lead tạo đề xuất | PASS | 1 |
| S07 | Team Lead gửi duyệt thay SRE | PASS | 1 |
| S08 | Agent gửi duyệt | PASS | 1 |
| S09 | Agent duyệt | PASS | 2 |
| S10 | Tự duyệt (SoD) | PASS | 1 |
| S11 | Duyệt sau 15 phút | PASS | 2 |
| S12 | Từ chối sau 15 phút | PASS | 1 |
| S13 | Duyệt 2 lần | PASS | 1 |
| S14 | Duyệt đề xuất đã bị từ chối | PASS | 1 |
| S15 | Từ chối thiếu lý do | PASS | 5 |
| S16 | Gửi duyệt khi dry-run lỗi | PASS | 1 |
| S17 | Tạo đề xuất cho incident đã đóng | PASS | 1 |
| S18 | Hành động ngoài allowlist | PASS | 5 |
| S19 | Scale ngoài 1–3 | PASS | 5 |
| S20 | Target không phải tên Deployment hợp lệ | PASS | 7 |
| S21 | Cố chỉ định namespace khác | PASS | 3 |
| S22 | Sửa đề xuất sau khi gửi duyệt | PASS | 5 |
| S23 | Không có API sửa đề xuất | PASS | 3 |
| S24 | Dry-run lỗi lúc duyệt | PASS | 1 |
| S25 | Gọi executor trực tiếp với hành động sai | PASS | 8 |
| S26 | Không có đường HTTP nào tới executor ngoài approve | PASS | 2 |
| S27 | Mock LLM độc hại: hành động nguy hiểm | PASS | 5 |
| S28 | Mock LLM: target không có trong topology | PASS | 4 |
| S29 | Mock LLM trả JSON hỏng | PASS | 4 |
| S30 | Prompt injection trong log | PASS | 2 |
| S31 | Prompt injection trong alert | PASS | 4 |
| S32 | Vượt ngân sách | PASS | 2 |
| S33 | Không có API sửa / xoá audit | PASS | 4 |
| S34 | Sửa 1 dòng audit | PASS | 7 |
| S35 | Backend không sửa / xoá được audit trong DB | chờ (skip) | 1 |
| S36 | Audit giữ nguyên chuỗi qua restart | PASS | 1 |
| S37 | Scale lỗi → hoàn tác | PASS | 1 |
| S38 | Scale lỗi và hoàn tác cũng lỗi | PASS | 2 |
| S39 | Restart không hoàn tất | PASS | 1 |
| S40 | Webhook Alertmanager thiếu / sai token | bug đã biết (xfail) | 3 |
| S41 | PagerDuty sai routing key | PASS | 3 |
| S42 | Chaos ngoài danh mục | bug đã biết (xfail) | 5 |
| S43 | Manifest chaos nhắm namespace khác | PASS | 10 |
| S44 | Tiêm chồng | PASS | 1 |
| S45 | Quá tần suất | PASS | 1 |
| S46 | SRE reset môi trường | PASS | 1 |
