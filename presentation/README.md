# Presentation

## Slide thuyết trình

| File | Dùng khi |
|---|---|
| [NicoSight_Pitching_Slide.pptx](NicoSight_Pitching_Slide.pptx) | Bản PowerPoint của nhóm (NicoSight Team P060), tải về để trình chiếu hoặc chỉnh sửa |
| [Xem trên Google Slides](https://docs.google.com/presentation/d/1KYfI8-Oyo9O9q4eft3nO-J-IuUbV3QUa/edit?slide=id.p8#slide=id.p8) | Xem online, không cần tải |

### Nội dung 15 slide

| Slide | Phần | Nội dung |
|---|---|---|
| 1 | Mở đầu | NicoSight, AI agent chẩn đoán sự cố hạ tầng: gom alert, tìm nguyên nhân gốc, đề xuất khắc phục, con người duyệt mọi thay đổi |
| 2 | Vấn đề | Hàng chục alert nhưng chỉ một nguyên nhân gốc, người trực vẫn phải tự đi tìm |
| 3 | Số liệu vấn đề | 60,2% sự cố lớn mất hơn 30 phút để khắc phục; 70% dùng từ 4 công cụ observability trở lên; 52% mới thoải mái cho AI tự sửa (nguồn: New Relic, Grafana Labs) |
| 4 | Người dùng | Một sự cố, ba hệ dữ liệu rời rạc; nỗi đau của người trực ca, team lead và developer |
| 5 | Xu hướng thị trường | Vận hành chuyển từ nhìn dashboard sang giao việc cho AI agent; thị trường AIOps từ 14,6 tỷ USD (2024) lên 36 tỷ USD (dự báo 2030) |
| 6 | So sánh | NicoSight so với dashboard, AIOps gom alert và AI agent tự sửa |
| 7 | Giải pháp | AI làm phần tốn thời gian (gom alert, tìm gốc lỗi, đề xuất sửa), con người giữ quyết định |
| 8 | Kiến trúc | Pipeline 6 lớp: nguồn dữ liệu, thống kê, AI agent (ReAct tối đa 12 vòng, RAG), Verifier chặn bằng chứng bịa, người duyệt, thực thi; trần 1 USD mỗi incident |
| 9 | Kết quả đầu ra | RCA kèm bằng chứng và độ tin cậy, đề xuất khắc phục dry-run / rollback, audit log hash chain, Dashboard và Slack |
| 10 | Benchmark | Test 60 case chạy 1 lần; đúng cả service và loại lỗi 76,7%, vượt reference agent 21,7 điểm và BARO 40,0 điểm |
| 11 | Chi phí, tốc độ, an toàn | Chi phí 0,0036 USD mỗi case, 127/127 kịch bản an toàn đạt, 0 thao tác chưa duyệt, chẩn đoán 47 s, phát hiện ở 98 s |
| 12 | Vì sao bây giờ | LLM đủ rẻ (dưới 0,4 cent mỗi case), hệ thống ngày càng phân tán, cần AI có kiểm soát |
| 13 | Giá trị và mô hình tiền | Chẩn đoán 47 s mỗi incident, 0 false positive trong 8 giờ yên; ba gói đề xuất: tự host miễn phí, Team theo số service, Enterprise theo hợp đồng |
| 14 | Moat và định hướng | Bộ eval đóng băng, dữ liệu incident và RAG, HITL với audit hash chain; lộ trình: replay và live K3s, thêm nguồn dữ liệu và cloud, học từ phản hồi SRE |
| 15 | Kết | Cảm ơn và hỏi đáp |

## Video

**NicoSight – Giám sát hệ thống và chẩn đoán sự cố bằng AI | Nhóm T060 - NicoAI | Pitching**

<https://www.youtube.com/watch?v=2LDRMKr2fuM>

**Thông điệp chính:** AI điều tra. Con người quyết định. Trước khi làm, mọi thứ được kiểm lại.

NicoSight gom alert thành incident, chẩn đoán root cause kèm evidence, đề xuất cách khắc phục. Team Lead duyệt, executor kiểm lại rồi mới chạy, mọi bước ghi vào audit log.

### Nội dung video

| Thời gian | Phần | Nội dung |
|---|---|---|
| 0:00 | Vấn đề | Một service lỗi kéo theo hàng loạt alert, alert to nhất chưa chắc là nguyên nhân |
| 0:10 | Giới thiệu | AI điều tra và đề xuất, con người quyết định. Sáu tính năng chính |
| 0:39 | Tạo sự cố | SRE chọn kịch bản payment rò rỉ bộ nhớ |
| 0:49 | Phát hiện | Gom 3 alert thành 1 incident, mức SEV0 |
| 0:57 | Chẩn đoán | Xếp hạng 5 nghi phạm, kết luận paymentservice rò rỉ bộ nhớ. Bằng chứng từ metrics, log và trace |
| 1:29 | Đề xuất | Khởi động lại paymentservice, kèm dry-run, phạm vi ảnh hưởng và cách hoàn tác |
| 1:39 | Duyệt | SRE gửi, Team Lead duyệt. Người gửi không tự duyệt cho mình |
| 1:50 | Khắc phục | Executor kiểm lại quyền, chạy thử lại rồi mới thực thi. Kết quả minh hoạ bằng một sự cố khác (cartservice): rollout xong sau 1 phút |
| 2:07 | Sau sự cố | Post-mortem và audit log, ghi cả lần bị chặn |
| 2:20 | Kho tri thức, Trợ lý AI | Lưu kinh nghiệm cho lần chẩn đoán sau. Hỏi đáp bằng tiếng Việt, chỉ đọc |
| 2:33 | Kết quả đo | Trên 60 ca test, đúng cả service lẫn loại lỗi 77%, baseline mạnh nhất 55% |
| 2:41 | Kết | AI điều tra. Con người quyết định. |
