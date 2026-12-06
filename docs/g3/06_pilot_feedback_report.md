# Pilot Feedback Report — ITOPS-03 (NicoSight)

> Nguồn: feedback form Google Forms (xuất Excel, 06/12/2026, 8 phản hồi từ 09:40 đến 15:20).\
> Người tham gia gọi theo mã **P1–P8** (thứ tự thời gian nộp). Họ tên, email **không** đưa vào repository;
> bảng mã ↔ người giữ ngoài repository. Roster trong repo: [07_pilot_user_roster.md](07_pilot_user_roster.md)
> (chuyển từ bản Excel gốc, đã bỏ cột họ tên và email, thêm mã P1–P8).\
> Cả 8 người đồng ý cho nhóm trích dẫn nhận xét ẩn danh.

## 1. Kết luận

| Tiêu chí | Kết quả |
|---|---|
| ≥ 5 người dùng thật có feedback form | **Đạt**: 8 phản hồi |
| Ghi chú phỏng vấn, giờ bắt đầu / kết thúc để đối chiếu log | Chưa có trong file này |
| Danh sách cải tiến đã làm từ feedback | 5 mục đã làm (§5, #1–#4 và #7); 5 mục còn lại chưa làm |
| Họ tên, email không commit | **Đạt** (file này chỉ dùng mã P1–P8) |

## 2. Người tham gia

| | Số người | Mã |
|---|---|---|
| Backend Developer | 4 | P1, P2, P3, P7 |
| DevOps | 3 | P4, P6, P8 |
| Team Lead vận hành | 1 | P5 |
| Kinh nghiệm < 1 năm / 1–3 năm | 5 / 3 | |
| Từng trực on-call hoặc xử lý incident: thường xuyên / vài lần | 5 / 3 | |

Nhóm mục tiêu (SRE, DevOps, Team Lead vận hành) là **4 / 8** người (P4, P5, P6, P8); 4 người còn lại là Backend
Developer. Không có ai ghi vai trò SRE. Cần ghi rõ giới hạn này khi dùng số liệu dưới đây.

## 3. Điểm Likert (1–5, n = 8)

| Mã | Câu hỏi | Trung bình | Thấp nhất |
|---|---|---|---|
| F1 | Biết ngay sự cố nào cần xử lý trước | 4,0 | 4 |
| F2 | Giải thích root cause dễ hiểu | 4,0 | 3 (P5) |
| F3 | Evidence đủ để tin hoặc nghi ngờ kết luận | 4,0 | 3 (P7) |
| F4 | Thông tin trước khi duyệt (dry-run, blast radius, rollback) đủ để quyết định | 4,0 | 3 (P5, P7) |
| F5 | Trợ lý AI trả lời đúng trọng tâm | 3,9 | 3 (P2, P6) |
| F6 | Tìm nguyên nhân nhanh hơn cách đang làm | 4,4 | 3 (P5) |
| F7 | Yên tâm vì AI không tự thực thi | 4,4 | 3 (P1) |

Không có điểm dưới 3. Điểm thấp nhất chung là F5 (Trợ lý AI), cao nhất là F6 và F7. Với n = 8, đây là chỉ báo
định tính, chưa đủ để kết luận thống kê.

## 4. Phản hồi theo chủ đề

### 4.1 UX

- P5: khó làm quen giao diện lần đầu, cần hướng dẫn ngắn hoặc chú thích trực quan; muốn giao diện đơn giản, ưu
  tiên thông tin quan trọng.
- P7: khi xem evidence phải bấm qua lại giữa tóm tắt root cause và chi tiết logs / metrics để đối chiếu mốc thời
  gian.
- P3: setup lên hạ tầng local cần nhiều env; muốn setup dễ hơn.
- P8: thẻ MTTR hiện "↑ 15071% so với 7 ngày trước"; biểu đồ Tổng Incidents có đường cong xuống dưới 0 (khoảng
  04/12); hai ô chọn "7 ngày qua" (header và trong thẻ) trùng nhau.
- P1, P2: không gặp bước nào gây bối rối ("khá dễ dùng").

### 4.2 Độ chính xác chẩn đoán

- Điểm F2 và F3 đều 4,0. Không ai nêu một kết luận sai cụ thể.
- P4: AI đôi khi tập trung vào evidence mà không nêu root cause, phải hỏi lại mới có (liên quan F5, xem 4.4).
- P5 cho rằng cần thêm ý nghĩa của các chỉ số và độ tin cậy của kết quả.

### 4.3 Độ tin cậy

- P6: chưa biết khoảng thời gian từ lúc gây sự cố đến lúc Agent bắt được incident, và đến lúc có chẩn đoán;
  muốn hiển thị thời gian phát hiện và chẩn đoán.
- P5: cần thời điểm cập nhật dữ liệu và hướng dẫn xử lý khi có cảnh báo bất thường.
- P7 chỉ dùng trong ca thật nếu kết nối ổn định, độ trễ gom cảnh báo thấp và read-only tuyệt đối ở bước điều tra.
- F7 trung bình 4,4: người dùng yên tâm vì AI không tự thực thi (P1 cho 3, không kèm nhận xét).

### 4.4 Tính hữu ích

- F6 trung bình 4,4: 6 / 8 người cho 4–5 điểm so với cách đang làm.
- P2: app chưa tích hợp ELK và Loki, hai thành phần phổ biến cạnh stack nhóm đang dùng.
- Dùng trong ca trực thật: P2 mới ở mức demo; P3 "sẽ dùng nếu thấy tốt"; P5 cân nhắc khi đã kiểm chứng độ
  chính xác, ổn định, bảo mật; P7 nếu đảm bảo điều kiện ở 4.3; P8 thí điểm trên staging trước, rồi production
  nếu phân quyền duyệt chặt. P1, P4, P6 không trả lời.

## 5. Bảng feedback → cải tiến → trạng thái

Mục #1–#4 và #7 đã làm. Các mục còn lại chưa làm.

| # | Feedback (nguồn) | Cải tiến đề xuất | Trạng thái |
|---|---|---|---|
| 1 | Thẻ MTTR hiện ↑ 15071%, kỳ trước gần 0 (P8) | Hiện số tuyệt đối hoặc "N/A" khi mẫu số quá nhỏ | Đã làm |
| 2 | Biểu đồ Tổng Incidents có đường cong xuống dưới 0 (P8) | Dùng nội suy không âm hoặc đường gấp khúc | Đã làm |
| 3 | Hai ô chọn "7 ngày qua" trùng nhau (P8) | Gộp về một bộ chọn khoảng thời gian | Đã làm |
| 4 | Không biết thời gian từ lúc gây sự cố đến lúc phát hiện và chẩn đoán (P6) | Hiện thời gian phát hiện và thời gian chẩn đoán trên incident | Đã làm |
| 5 | AI nghiêng về evidence, thiếu root cause trong câu trả lời đầu (P4) | Chỉnh prompt Trợ lý AI: nêu root cause trước, evidence sau | Chưa làm |
| 6 | Phải bấm qua lại giữa root cause và logs / metrics để đối chiếu mốc thời gian (P7) | Hiện mốc thời gian cạnh từng evidence trong phần tóm tắt | Chưa làm |
| 7 | Khó làm quen giao diện lần đầu (P5) | Hướng dẫn ngắn hoặc chú thích trực quan | Đã làm |
| 8 | Thiếu thời điểm cập nhật dữ liệu và ý nghĩa chỉ số (P5) | Hiện "cập nhật lúc" và tooltip giải thích chỉ số | Chưa làm |
| 9 | Setup local cần nhiều env (P3) | Rút gọn `.env.example`, ghi bước setup tối thiểu | Chưa làm |
| 10 | Chưa tích hợp ELK và Loki (P2) | Ngoài phạm vi hiện tại; ghi vào backlog | Chưa làm (backlog) |

Mục chưa làm (ghi riêng theo yêu cầu): #5, #6, #8, #9, #10.
