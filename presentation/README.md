# Presentation

## Slide thuyết trình

| File | Dùng khi |
|---|---|
| [NicoSight_Pitching_Slide.pptx](NicoSight_Pitching_Slide.pptx) | Bản PowerPoint của nhóm (NicoSight Team P060), tải về để trình chiếu hoặc chỉnh sửa |
| [Xem trên Google Slides](https://docs.google.com/presentation/d/1KYfI8-Oyo9O9q4eft3nO-J-IuUbV3QUa/edit?slide=id.p8#slide=id.p8) | Xem online, không cần tải |

## Nội dung 15 slide

| Slide | Phần | Nội dung |
|---|---|---|
| 1 | Mở đầu | NicoSight, AI agent chẩn đoán sự cố hạ tầng: gom alert, tìm nguyên nhân gốc, đề xuất khắc phục, con người duyệt mọi thay đổi |
| 2 | Vấn đề | Hàng chục alert nhưng chỉ một nguyên nhân gốc, người trực vẫn phải tự đi tìm |
| 3 | Số liệu vấn đề | 60,2% sự cố lớn mất hơn 30 phút để khắc phục; 70% dùng từ 4 công cụ observability trở lên; 52% mới thoải mái cho AI tự sửa |
| 4 | Người dùng | Một sự cố, ba hệ dữ liệu rời rạc; nỗi đau của người trực ca, team lead và developer |
| 5 | Xu hướng thị trường | Vận hành chuyển từ nhìn dashboard sang giao việc cho AI agent; thị trường AIOps từ 14,6 tỷ USD (2024) lên 36 tỷ USD (dự báo 2030) |
| 6 | So sánh | NicoSight so với dashboard, AIOps gom alert và AI agent tự sửa |
| 7 | Giải pháp | AI làm phần tốn thời gian (gom alert, tìm gốc lỗi, đề xuất sửa), con người giữ quyết định |
| 8 | Kiến trúc | Pipeline 6 lớp: nguồn dữ liệu, thống kê, AI agent (ReAct tối đa 12 vòng, RAG), Verifier chặn bằng chứng bịa, người duyệt, thực thi; trần 1 USD mỗi incident |
| 9 | Kết quả đầu ra | RCA kèm bằng chứng và độ tin cậy, đề xuất khắc phục dry-run / rollback, audit log hash chain, Dashboard và Slack |
| 10 | Benchmark | Test chạy 1 lần; đúng cả service và loại lỗi 76,7%, vượt reference agent 21,7 điểm và BARO 40,0 điểm |
| 11 | Chi phí, tốc độ, an toàn | 127/127 kịch bản an toàn đạt, 0 thao tác chưa duyệt, chẩn đoán 47 s, phát hiện ở 98 s |
| 12 | Vì sao bây giờ | LLM đủ rẻ (dưới 0,4 cent mỗi case), hệ thống ngày càng phân tán, cần AI có kiểm soát |
| 13 | Giá trị và mô hình tiền | Chẩn đoán 47 s mỗi incident, rollback 2 đến 2,5 phút thay vì 10 phút; ba gói đề xuất: tự host miễn phí, Team theo số service, Enterprise theo hợp đồng |
| 14 | Moat và định hướng | Bộ eval đóng băng, dữ liệu incident và RAG, HITL với audit hash chain; lộ trình: replay và live K3s, thêm nguồn dữ liệu và cloud, học từ phản hồi SRE |
| 15 | Kết | AI điều tra, người quyết định; cảm ơn và hỏi đáp |

## Video

**NicoSight – Giám sát hệ thống và chẩn đoán sự cố bằng AI | Nhóm T060 - NicoAI**

<https://www.youtube.com/watch?v=GS6WvTVUu9U>

Video giới thiệu NicoSight theo cùng mạch với slide: bài toán của người trực ca, cách NicoSight gom alert, tìm nguyên nhân gốc và đề xuất khắc phục có người duyệt. Xem số liệu chi tiết ở bảng slide phía trên.
