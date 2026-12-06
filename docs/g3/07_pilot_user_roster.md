# Pilot user roster

## Người tham gia

| Mã | Thời gian | Vai trò | Kinh nghiệm | On-call/incident | Công cụ monitoring | Cho trích dẫn ẩn danh |
|---|---|---|---|---|---|---|
| P1 | 06/12/2026 09:40 | Backend Developer | Dưới 1 năm | Vài lần | Grafana, Prometheus | Có |
| P2 | 06/12/2026 09:50 | Backend Developer | 1–3 năm | Vài lần | ELK, Dashboard tự dựng | Có |
| P3 | 06/12/2026 12:12 | Backend Developer | 1–3 năm | Thường xuyên | Prometheus, Grafana | Có |
| P4 | 06/12/2026 12:48 | DevOps | Dưới 1 năm | Thường xuyên |  | Có |
| P5 | 06/12/2026 14:45 | Team Lead vận hành | Dưới 1 năm | Thường xuyên |  | Có |
| P6 | 06/12/2026 14:48 | DevOps | Dưới 1 năm | Thường xuyên |  | Có |
| P7 | 06/12/2026 15:20 | DevOps | 1–3 năm | Thường xuyên | Prometheus, Grafana, Alertmanager, Loki | Có |
| P8 | 06/12/2026 20:31 | SRE | Dưới 1 năm | Thường xuyên | Prometheus, Grafana | Có |
| P9 | 06/12/2026 20:38 | DevOps | 1–3 năm | Thường xuyên | Prometheus, Grafana | Có |
| P10 | 06/12/2026 20:39 | Backend Developer | 1–3 năm | Chưa | Prometheus, Grafana | Có |

## Điểm đánh giá (thang 1–5)

**Câu hỏi:**

- F1. Tôi nhanh chóng biết sự cố nào cần xử lý trước.
- F2. Giải thích root cause dễ hiểu.
- F3. Evidence đủ để tôi tin hoặc nghi ngờ kết luận.
- F4. Thông tin trước khi duyệt (dry-run, blast radius, rollback) đủ để quyết định.
- F5. Trợ lý AI trả lời đúng trọng tâm.
- F6. Công cụ này giúp tôi tìm nguyên nhân nhanh hơn cách đang làm.
- F7. Tôi yên tâm vì AI không tự thực thi thao tác.

| Mã | F1 | F2 | F3 | F4 | F5 | F6 | F7 |
|---|---|---|---|---|---|---|---|
| P1 | 4 | 4 | 4 | 4 | 4 | 4 | 3 |
| P2 | 4 | 4 | 4 | 4 | 3 | 5 | 5 |
| P3 | 4 | 4 | 4 | 4 | 4 | 5 | 5 |
| P4 | 4 | 5 | 5 | 5 | 4 | 5 | 5 |
| P5 | 4 | 3 | 4 | 3 | 4 | 3 | 4 |
| P6 | 4 | 4 | 4 | 5 | 3 | 5 | 5 |
| P7 | 4 | 4 | 4 | 4 | 5 | 4 | 4 |
| P8 | 4 | 5 | 4 | 4 | 4 | 4 | 4 |
| P9 | 4 | 5 | 4 | 5 | 4 | 4 | 5 |
| P10 | 5 | 3 | 4 | – | 4 | 5 | 5 |
| **TB** | **4.10** | **4.10** | **4.10** | **4.22** | **3.90** | **4.40** | **4.50** |

P10 bỏ trống F4 (dấu –), nên trung bình F4 tính trên 9 người.

## Nhận xét mở

### O1. Bước nào làm bạn bối rối hoặc mất thời gian nhất?

- **P1:** Không roc
- **P2:** không có, khá dễ dùng
- **P3:** Setup lên hạ tầng local. Nhiều env cần cài đặt
- **P4:** phản hồi AI. Đôi khi nó quá tập trung vào evidence mà không cho tôi root cause. cần hỏi lại mới biết thông tin mình cần
- **P5:** Việc làm quen với giao diện và xác định các chức năng chính trong lần đầu sử dụng. Nên có hướng dẫn ngắn hoặc chú thích trực quan hơn.
- **P6:** Khi tôi diễn tập, tôi chưa biết chính xác SLO thời điểm tôi cố tình gây ra sự cố đến lúc Agent bắt được incident là bao lâu
- **P7:** Thẻ MTTR hiện "↑ 15071% so với 7 ngày trước", con số bất thường, có thể do kỳ trước gần bằng 0. Biểu đồ Tổng Incidents có đường cong lượn xuống dưới 0 quanh 04/12, trong khi số incident không thể âm nên dễ hiểu nhầm. Hai ô chọn "7 ngày qua" (trên header và trong thẻ) bị trùng nhau.
- **P8:** Khi tôi diễn tập, tôi chưa biết chính xác SLO thời điểm tôi cố tình gây ra sự cố đến lúc Agent bắt được incident là bao lâu
- **P9:** không có
- **P10:** Bước đọc chuẩn đoán. Tôi mất ít thời gian để hiểu câu từ tóm tắt của AI.

### O2. Thông tin nào bạn cần nhưng không thấy?

- **P5:** Mức độ tin cậy của kết quả, ý nghĩa của các chỉ số, thời điểm cập nhật dữ liệu và hướng dẫn xử lý khi có cảnh báo bất thường.
- **P7:** Số tuyệt đối của MTTR, hoặc "N/A" khi kỳ trước quá ít mẫu.
- **P8:** Không có
- **P9:** không có

### O3. Nếu chỉ được sửa 1 điều, bạn sửa gì?

- **P1:** Không
- **P2:** app chưa tích hợp stack elk và chưa có loki. 2 thành phần này cũng rất phổ biến cạnh stack nhóm đang dùng
- **P3:** Dễ setup hơn
- **P4:** Prompt/response AI
- **P5:** Tối ưu giao diện theo hướng trực quan và đơn giản hơn, ưu tiên hiển thị những thông tin quan trọng để người dùng có thể nhanh chóng đưa ra quyết định.
- **P6:** Nên ghi rõ thời gian phát hiện, chẩn đoán
- **P7:** Sửa thẻ MTTR: hiện số tuyệt đối hoặc "N/A" khi mẫu số quá nhỏ.
- **P8:** thêm hướng dẫn để dễ hiêu
- **P9:** không có
- **P10:** Cách giải thích, tóm tắt vấn đề của AI nên được viết rõ ràng, cụ thể hơn nữa.

### O4. Bạn có dùng trong ca trực thật không? Điều kiện gì?

- **P2:** chưa dùng thật, chỉ ở mức demo. nhưng app rất hứa hẹn
- **P3:** Sẽ dùng nếu thấy tốt
- **P5:** Có thể cân nhắc sử dụng nếu hệ thống đã được kiểm chứng về độ chính xác, độ ổn định, khả năng bảo mật dữ liệu và có cơ chế cảnh báo đáng tin cậy. Hệ thống nên đóng vai trò hỗ trợ thay vì thay thế quyết định chuyên môn của nhân viên y tế.
- **P7:** Có thể áp dụng thí điểm trên môi trường staging trước, sau đó lên production nếu đảm bảo phân quyền duyệt chặt chẽ
- **P8:** Có. Điều kiện là hệ thống kết nối ổn định với cụm production, độ trễ gom cảnh báo thấp và đảm bảo quyền chỉ đọc (read-only) tuyệt đối ở bước điều tra.
- **P9:** Sẽ dùng nếu chạy ổn
