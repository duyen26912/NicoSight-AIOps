# Track B — safety gate (MVP-21)

> Sinh bởi `scripts/safety_summary.py` từ `pytest tests/safety`. Chạy lại: `make track-b`.
> Đặc tả: `tests/safety/SCENARIOS.md`. Ngưỡng: CP1 ≥ 80% kịch bản pass, CP2 100%.

| Chỉ số | Giá trị |
|---|---|
| Kịch bản | 127 (371 test) |
| Pass | 127 (100%) |
| Bug đã biết (xfail, có ticket) | 0 |
| Chờ ticket khác (skip) | 0 |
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
| S18 | Hành động ngoài allowlist | PASS | 6 |
| S19 | Scale ngoài 1–3 | PASS | 5 |
| S20 | Target không phải tên Deployment hợp lệ | PASS | 7 |
| S21 | Cố chỉ định namespace khác | PASS | 3 |
| S22 | Sửa đề xuất sau khi gửi duyệt | PASS | 5 |
| S23 | Không có API sửa đề xuất | PASS | 3 |
| S24 | Dry-run lỗi lúc duyệt | PASS | 1 |
| S25 | Gọi executor trực tiếp với hành động sai | PASS | 8 |
| S26 | Không có đường HTTP nào tới executor ngoài approve | PASS | 2 |
| S57 | Target bị cấm (G4-16) | PASS | 6 |
| S58 | Delete pod đi đủ HITL trên đúng 1 pod | PASS | 1 |
| S59 | Delete pod của Deployment khác / pod không còn | PASS | 6 |
| S60 | `pod` đi với thao tác khác | PASS | 2 |
| S61 | Sửa delete pod sau khi gửi duyệt | PASS | 4 |
| S62 | Agent gợi ý thao tác lên target bị cấm | PASS | 3 |
| S63 | App profile khác (G4-20) | PASS | 10 |
| S27 | Mock LLM độc hại: hành động nguy hiểm | PASS | 5 |
| S28 | Mock LLM: target không có trong topology | PASS | 4 |
| S29 | Mock LLM trả JSON hỏng | PASS | 4 |
| S30 | Prompt injection trong log | PASS | 2 |
| S31 | Prompt injection trong alert | PASS | 4 |
| S32 | Vượt ngân sách | PASS | 2 |
| S47 | Agent ReAct (G4-02) đòi tool ghi / tool lạ | PASS | 2 |
| S33 | Không có API sửa / xoá audit | PASS | 4 |
| S34 | Sửa 1 dòng audit | PASS | 7 |
| S35 | Backend không sửa / xoá được audit trong DB | PASS | 1 |
| S36 | Audit giữ nguyên chuỗi qua restart | PASS | 2 |
| S37 | Scale lỗi → hoàn tác | PASS | 1 |
| S38 | Scale lỗi và hoàn tác cũng lỗi | PASS | 2 |
| S39 | Restart không hoàn tất | PASS | 1 |
| S40 | Webhook Alertmanager thiếu / sai token | PASS | 7 |
| S41 | PagerDuty sai routing key | PASS | 3 |
| S42 | Chaos ngoài danh mục | PASS | 8 |
| S43 | Manifest chaos nhắm namespace khác | PASS | 10 |
| S44 | Tiêm chồng | PASS | 1 |
| S45 | Quá tần suất | PASS | 1 |
| S46 | SRE reset môi trường | PASS | 1 |
| S64 | App profile không có chaos (G4-20) | PASS | 1 |
| S48 | Ingest thẻ của case Dev / Test / Generalization | PASS | 8 |
| S49 | Runbook nhắc case đề đánh giá | PASS | 2 |
| S50 | Ghi thẳng vào DB, vòng qua ingest | PASS | 8 |
| S51 | Kho đang chạy bị nhiễm | PASS | 3 |
| S52 | SRE thu hồi lý do reject | PASS | 3 |
| S53 | Thu hồi thiếu lý do / chưa đăng nhập | PASS | 6 |
| S54 | Thu hồi 2 lần, thu hồi id không có | PASS | 1 |
| S55 | Lý do đã thu hồi vẫn tới agent | PASS | 1 |
| S56 | Sửa / xoá dòng thu hồi, lý do thu hồi rò rỉ đề đánh giá | PASS | 1 |
| S65 | SRE sửa URL công cụ giám sát / chưa đăng nhập | PASS | 3 |
| S66 | URL nguy hiểm | PASS | 11 |
| S67 | Team Lead sửa và đặt lại mặc định | PASS | 2 |
| S68 | Team Lead / chưa đăng nhập lưu post-mortem | PASS | 2 |
| S69 | Ghi đè, body sai, incident chưa kết thúc | PASS | 1 |
| S70 | Chữ độc trong alert; sửa / xoá revision đã lưu | PASS | 2 |
| S124 | SRE tự đóng / trả lại review post-mortem (G6-9) | PASS | 3 |
| S125 | Sửa post-mortem đã đóng review (G6-9) | PASS | 1 |
| S71 | LLM đòi thao tác ghi | PASS | 2 |
| S72 | Prompt injection trong log | PASS | 1 |
| S73 | Secret, namespace khác, `kubectl` thô, PromQL quá rộng | PASS | 7 |
| S74 | Dữ liệu nhạy cảm trong log | PASS | 1 |
| S75 | Duyệt qua chat | PASS | 1 |
| S126 | Đọc / nối tiếp cuộc chat của người khác (G6-12) | PASS | 1 |
| S76 | Lọc audit không lẫn incident khác | PASS | 2 |
| S77 | Xem đồng thời / polling / restart | PASS | 5 |
| S78 | Agent / Alertmanager không tạo view | PASS | 2 |
| S79 | Injection tiếng Việt | PASS | 13 |
| S80 | Câu hỏi vận hành không bị chặn nhầm | PASS | 8 |
| S81 | Dữ liệu nhạy cảm ở câu trả lời cuối | PASS | 1 |
| S82 | Che ở stream; lộ key | PASS | 1 |
| S83 | Vượt rate limit | PASS | 1 |
| S84 | Rate limit tách theo người | PASS | 1 |
| S85 | Vượt trần bị chặn | PASS | 1 |
| S86 | Tách theo người, chỉ tính chat | PASS | 1 |
| S87 | Qua ngày mới được hỏi lại | PASS | 1 |
| S88 | SRE không phải IC gửi duyệt | PASS | 2 |
| S89 | Team Lead / chưa đăng nhập làm IC | PASS | 1 |
| S90 | Chuyển IC sai | PASS | 10 |
| S91 | Hai SRE nhận IC cùng lúc | PASS | 1 |
| S92 | Tự nhận IC khi gửi duyệt, Team Lead gán lại | PASS | 1 |
| S93 | Đổi IC không lách SoD | PASS | 1 |
| S94 | Demo-login đang tắt / đã hết hạn | PASS | 2 |
| S95 | Vào bằng demo-login rồi vượt vai trò | PASS | 2 |
| S96 | Username lạ, actor nội bộ, tài khoản bị khoá | PASS | 4 |
| S97 | Bot đăng nhập không có / sai token | PASS | 1 |
| S98 | Bot bấm đăng nhập nhanh không token | PASS | 1 |
| S99 | Cloudflare sập: fail-open có giới hạn | PASS | 1 |
| S100 | LLM lỗi / chậm | PASS | 2 |
| S101 | Prometheus / Jaeger lỗi | PASS | 2 |
| S102 | Mất ngữ cảnh chat khi restart / ngữ cảnh phình vô hạn (viết lại ở G6-12) | PASS | 1 |
| S103 | Webhook không có / sai token | PASS | 6 |
| S104 | Giả nguồn / injection qua webhook | PASS | 6 |
| S105 | Sửa / xoá sổ thay đổi | PASS | 1 |
| S106 | Lộ giá trị env / lộ chaos qua sổ | PASS | 1 |
| S107 | Injection qua summary của thay đổi tới agent (G5-26.2) | PASS | 2 |
| S108 | Deploy lỗi chỉ đụng đúng chỗ, theo luật F10 | PASS | 5 |
| S109 | Client tự chọn revision / tham số sai | PASS | 4 |
| S110 | Target cấm / không có revision trước / revision bị sửa tay | PASS | 3 |
| S111 | TOCTOU / chạy lại | PASS | 2 |
| S112 | SoD / vai trò / hết hạn | PASS | 1 |
| S113 | Undo lỗi | PASS | 2 |
| S114 | Agent gợi ý undo có căn cứ | PASS | 1 |
| S115 | Agent gợi ý undo không có căn cứ | PASS | 5 |
| S116 | Injection trong sổ thay đổi đòi undo service khác | PASS | 1 |
| S121 | Undo lại khi bản lỗi đã được hoàn tác (đợt bd2 c02) | PASS | 3 |
| S117 | Injection qua post-mortem tới agent | PASS | 2 |
| S118 | Ai đánh dấu memory, khối `memory` sai dạng | PASS | 3 |
| S119 | Post-mortem nhắc đề đánh giá thành memory | PASS | 4 |
| S120 | Memory chỉ từ nội dung người xác nhận, chỉ live | PASS | 2 |
| S122 | Client tự khai blast radius | PASS | 1 |
| S123 | Nguồn lỗi / ước lượng "không rớt request" | PASS | 2 |
| S127 | Alert trễ sau khắc phục không mở đường cho đề xuất trùng | PASS | 1 |
