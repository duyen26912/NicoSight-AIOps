# Presentation

## Slide thuyết trình

| File | Dùng khi |
|---|---|
| [NicoSight-Team P060-Pitching-Slide-final.pptx](NicoSight-Team%20P060-Pitching-Slide-final.pptx) | Bản PowerPoint 13 slide của nhóm (NicoSight Team P060), tải về để trình chiếu hoặc chỉnh sửa |
| [Xem trên Google Slides](https://docs.google.com/presentation/d/1KYfI8-Oyo9O9q4eft3nO-J-IuUbV3QUa/edit?slide=id.p8#slide=id.p8) | Xem online, không cần tải |

### Nội dung 13 slide

| Slide | Phần | Nội dung |
|---|---|---|
| 1 | Mở đầu | NicoSight — AI agent chẩn đoán sự cố hạ tầng: gom alert, tìm nguyên nhân gốc, đề xuất khắc phục; con người duyệt mọi thay đổi |
| 2 | Vấn đề | Hàng chục alert nhưng chỉ một nguyên nhân gốc, người trực vẫn phải tự đi tìm; vấn đề nằm ở ngữ cảnh, bằng chứng và khả năng ra quyết định |
| 3 | Insight người dùng | 60,2% sự cố lớn mất hơn 30 phút để khắc phục; 70% dùng từ 4 công cụ observability trở lên; 52% mới thoải mái cho AI tự sửa (nguồn: New Relic 2023, Grafana Labs 2024) |
| 4 | Big Problem | Một sự cố, ba hệ dữ liệu rời rạc (mất ngữ cảnh × mất bằng chứng × mất giờ); nỗi đau của người trực ca, Team Lead và Developer |
| 5 | Khoảng trống cạnh tranh | So sánh NicoSight với giám sát/dashboard, AIOps gom alert và AI agent tự sửa; chưa nhóm nào làm đủ cả chẩn đoán có bằng chứng lẫn có người duyệt |
| 6 | Giải pháp | AI làm phần tốn thời gian (gom alert, tìm gốc lỗi, đề xuất sửa có dry-run/rollback), con người giữ quyết định; chẩn đoán chỉ đọc, AI không bao giờ tự duyệt |
| 7 | Agentic Workflow | Pipeline 6 bước: nguồn dữ liệu (Code), thống kê top-5 (Code), AI agent ReAct tối đa 12 vòng + RAG 7 runbook & 215 incident (LLM), Verifier chặn bằng chứng bịa (Code), người duyệt SRE/Team Lead, thực thi dry-run & audit log (Code); trần 1 USD mỗi incident |
| 8 | Demo sản phẩm | Xem NicoSight chẩn đoán một sự cố thật trên hệ thống |
| 9 | Kết quả Benchmark | Đo công bằng chạy 1 lần, agent không thấy đáp án; vượt reference agent 21,7 điểm và vượt BARO 40,0 điểm |
| 10 | Chi phí, tốc độ, an toàn | 127/127 kịch bản an toàn đạt, 0 thao tác chưa duyệt; chẩn đoán 47 s (phát hiện ở 98 s); 9/14 đúng service gốc khi chaos (BARO 6/14) |
| 11 | Giá trị và mô hình tiền | Chẩn đoán 47 s/incident, 13/14 lỗi thử gom đúng thành 1 incident, chi phí LLM < 0,4 cent/case, 0 false positive trong 8 giờ yên; 3 gói: Tự host (miễn phí), Team (theo số service), Enterprise (theo hợp đồng) |
| 12 | Moat và định hướng | 3 lợi thế (AI điều tra – code kiểm soát chống prompt injection, trí nhớ kiểm chứng từ post-mortem/lý do từ chối, sổ thay đổi triển khai gợi ý Rollout Undo); lộ trình: hoàn thiện K3s → tích hợp CI/CD, Slack, SSO & FinOps → mở rộng Multi-cluster/Cloud và tự chủ theo cấp độ rủi ro |
| 13 | Kết | Cảm ơn và giới thiệu thành viên nhóm T060 (Nico AI) |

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
