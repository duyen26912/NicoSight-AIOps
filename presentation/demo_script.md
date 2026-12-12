# Kịch bản demo — NicoSight (Demo Day)

Demo trên production <https://c5-app-t060.hieukd.dev>. Agent không đổi từ bản freeze `v2.14.0` (W5 không chỉnh agent);
production chạy bản release mới nhất (xem trang Cài đặt hoặc `GET /api/v1/version`).

## 1. Chọn kịch bản chaos

Theo đợt live báo cáo `b2` trên bản freeze ([eval/results/mvp_live_b2.md](../eval/results/mvp_live_b2.md), mỗi kịch
bản 2 lần tiêm):

| Kịch bản | Đúng service | Đúng cả loại lỗi | Phát hiện (s) | Chẩn đoán (s) | Dùng cho |
|---|---|---|---|---|---|
| `recommendation-pod-failure` | 2/2 | 2/2 | 25–32 | 40–52 | **Demo chính**: alert nhanh nhất |
| `currency-cpu-stress` | 2/2 | 2/2 | 92–100 | 25–26 | Dự phòng 1 |
| `payment-memory-leak` | 2/2 | 2/2 | 202–206 | 26–27 | Dự phòng 2: chỉ dùng khi còn ≥ 5 phút chờ |
| `redis-network-loss`, `checkout-payment-partition` | 0/2 | 0/2 | | | Không dùng để demo; nói trong phần giới hạn |

n = 2 mỗi kịch bản, nên đây là kinh nghiệm chạy thật, không phải cam kết: agent có thể ra kết luận khác hoặc
**Không chắc**. Nếu vậy, trình bày đúng như thiết kế: thiếu căn cứ thì giao SRE, không đề xuất bừa.

## 2. Luồng demo (~6–8 phút)

| # | Ai | Thao tác | Nói gì | Thời gian |
|---|---|---|---|---|
| 1 | sre1 | Đăng nhập (khối Đăng nhập nhanh) → trang Tổng quan | Vai SRE trực ca, 2 vai trò SRE / Team Lead | 0:30 |
| 2 | sre1 | Thử nghiệm Chaos → chọn `recommendation-pod-failure` → Tạo sự cố | Chaos Mesh chỉ nhắm namespace `boutique`, 1 sự cố / lúc, tự xoá sau 10 phút | 0:30 |
| 3 | | Chờ incident hiện ở trang Incident (realtime) | Nhiều alert được gom thành **1 incident** (thời gian + topology) | ~0:30–2:00 |
| 4 | sre1 | Mở incident: chế độ NicoSight (tiến trình 5 bước, root cause, loại lỗi, confidence); bật Chi tiết kỹ thuật để xem Top-5 & đã loại, Bằng chứng, Quá trình chẩn đoán | Agent chỉ đọc; Verifier bỏ bằng chứng không có thật; chi phí ~0.003 USD / incident | 1:30 |
| 5 | sre1 | Bước / tab Đề xuất: dry-run, blast radius, rollback → **Gửi duyệt**. Agent không đề xuất thì SRE tự tạo `rollout_restart recommendationservice` | Đề xuất hết hạn sau 15 phút; policy là code, AI không bao giờ duyệt | 1:00 |
| 6 | sre1 | Thử bấm duyệt chính đề xuất của mình → bị chặn (`403`) | Backend chặn, không chỉ ẩn nút | 0:20 |
| 7 | lead1 | Chuyển tài khoản (menu Tài khoản ở đáy sidebar) → Phê duyệt → **Accept** | Kiểm lại policy + dry-run ngay trước khi chạy; Executor dùng ServiceAccount riêng | 0:40 |
| 8 | lead1 | Xem thực thi `executed`, incident `resolved` | Lỗi khi chạy → rollback → escalate cho người | 0:30 |
| 9 | sre1 | Tab Post-mortem: bản nháp tự sinh, SRE sửa rồi lưu | Post-mortem đã lưu thành memory cho RAG | 0:40 |
| 10 | lead1 | Nhật ký audit: mọi bước, kể cả lần bị chặn; hash chain hợp lệ | DB chặn sửa / xoá audit; script `verify_audit_chain.py` | 0:30 |
| 11 | | Trang Đánh giá (`/eval`) | AC@1 service 0.967, service + loại lỗi 0.767 trên Test 60 case; 127/127 safety | 0:40 |

Trong lúc chờ ở bước 3 (`currency-cpu-stress` và `payment-memory-leak` lâu hơn), mở Grafana / Jaeger qua link trên
dashboard hoặc hỏi Trợ lý AI ("incident nào đang mở?").

## 3. Kiểm trước giờ demo (chỉ đọc trên production)

- [ ] `curl -s https://c5-app-t060.hieukd.dev/api/v1/version`: `env` = `production`, đúng version release mới nhất;
      trang Cài đặt hiện cùng version backend và web.
- [ ] Đăng nhập nhanh còn bật (`AUTH_DEMO_LOGIN_UNTIL`, hiện tới 20/12); Turnstile hiện trên trang login.
- [ ] Không có sự cố chaos đang chạy, không có incident mở từ lượt trước (Team Lead reset chaos nếu cần).
- [ ] Online Boutique, Prometheus, Alertmanager, Jaeger, Grafana khoẻ (`make status` trên server, hoặc Grafana qua
      subdomain sau khi đăng nhập dashboard).
- [ ] Không có CD hay release đang chạy (`gh run list --limit 5`), không merge PR trong khung giờ demo.
- [ ] Diễn tập một lượt đầy đủ trên **testing** (không phải production), khi không có CD đang chạy.
- [ ] Giới hạn chaos: mỗi tài khoản 1 lần / 5 phút. Người demo dùng `sre2` nếu `sre1` vừa tiêm.

## 4. Phương án dự phòng

| Sự cố | Xử lý |
|---|---|
| Incident chưa hiện sau 3 phút | Nói về chặng `for:` của rule alert; chuyển sang video demo đầy đủ (8:29) từ phút tương ứng |
| Agent ra Không chắc / sai service | Trình bày luồng giao SRE; SRE tự tạo đề xuất rồi đi tiếp bước 5–10 |
| OpenAI lỗi | Backend thử lại 5 lần (G7-06); vẫn lỗi thì incident Không chắc, đi tiếp như trên |
| Production không vào được | Video: giới thiệu 3:10, demo ngắn 2:28, demo đầy đủ 8:29 (link trong [README.md](README.md#video-demo)) |
| Hết giờ | Bỏ bước 9 và 11, giữ bước 6 (chặn tự duyệt) và 10 (audit) |
