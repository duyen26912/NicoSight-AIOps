# Pilot Feedback Report — ITOPS-03 (NicoSight)

> Nguồn: feedback form Google Forms (xuất Excel, 06/12/2026, 10 phản hồi từ 09:40 đến 20:39).\
> Người tham gia gọi theo mã **P1–P10** (thứ tự thời gian nộp). Họ tên, email **không** đưa vào repository;
> bảng mã ↔ người giữ ngoài repository. Roster trong repo: [07_pilot_user_roster.md](07_pilot_user_roster.md)
> (chuyển từ bản Excel gốc, đã bỏ cột họ tên và email, thêm mã P1–P10).\
> Cả 10 người đồng ý cho nhóm trích dẫn nhận xét ẩn danh.

## 1. Kết luận

| Tiêu chí | Kết quả |
|---|---|
| ≥ 5 người dùng thật có feedback form | **Đạt**: 10 phản hồi, trong đó 6 người thuộc nhóm mục tiêu (§2) |
| Log sử dụng | access log backend 8.084 dòng (02:15 đến 14:17) và audit log 85 bản ghi (08:53 đến 21:01) ngày 06/12 từ production, đã ẩn IP (§6); không gắn được từng người do dùng chung 3 tài khoản |
| Phỏng vấn người dùng | **video**: [YouTube](https://www.youtube.com/watch?v=KsQ5uebRTng) |
| Danh sách cải tiến đã làm từ feedback | 5 mục đã làm (§5, #1–#4 và #6); 4 mục còn lại chưa làm |
| Họ tên, email không commit | **Đạt** (file này chỉ dùng mã P1–P10) |

## 2. Người tham gia

| | Số người | Mã |
|---|---|---|
| Backend Developer | 4 | P1, P2, P3, P10 |
| DevOps | 4 | P4, P6, P7, P9 |
| Team Lead vận hành | 1 | P5 |
| SRE | 1 | P8 |
| Kinh nghiệm < 1 năm / 1–3 năm | 5 / 5 | |
| Từng trực on-call hoặc xử lý incident: thường xuyên / vài lần / chưa | 7 / 2 / 1 | P10 chưa từng trực |

Nhóm mục tiêu (SRE, DevOps, Team Lead vận hành) là **6 / 10** người (P4, P5, P6, P7, P8, P9); 4 người còn lại là
Backend Developer. Chỉ có 1 người ghi vai trò SRE. Cần ghi rõ giới hạn này khi dùng số liệu dưới đây.

## 3. Điểm Likert (1–5, n = 10; F4 n = 9)

| Mã | Câu hỏi | Trung bình | Thấp nhất |
|---|---|---|---|
| F1 | Biết ngay sự cố nào cần xử lý trước | 4,1 | 4 |
| F2 | Giải thích root cause dễ hiểu | 4,1 | 3 (P5, P10) |
| F3 | Evidence đủ để tin hoặc nghi ngờ kết luận | 4,1 | 4 |
| F4 | Thông tin trước khi duyệt (dry-run, blast radius, rollback) đủ để quyết định | 4,2 | 3 (P5) |
| F5 | Trợ lý AI trả lời đúng trọng tâm | 3,9 | 3 (P2, P6) |
| F6 | Tìm nguyên nhân nhanh hơn cách đang làm | 4,4 | 3 (P5) |
| F7 | Yên tâm vì AI không tự thực thi | 4,5 | 3 (P1) |

Không có điểm dưới 3. P10 bỏ trống F4. Điểm thấp nhất chung là F5 (Trợ lý AI), cao nhất là F7 và F6. Với n = 10, đây là chỉ báo
định tính, chưa đủ để kết luận thống kê.

## 4. Phản hồi theo chủ đề

### 4.1 UX

- P5: khó làm quen giao diện lần đầu, cần hướng dẫn ngắn hoặc chú thích trực quan; muốn giao diện đơn giản, ưu
  tiên thông tin quan trọng.
- P8: nên thêm hướng dẫn để dễ hiểu (nộp lúc 20:31, sau khi tour hướng dẫn lên production ở `v2.10.0`).
- P3: setup lên hạ tầng local cần nhiều env; muốn setup dễ hơn.
- P7: thẻ MTTR hiện "↑ 15071% so với 7 ngày trước"; biểu đồ Tổng Incidents có đường cong xuống dưới 0 (khoảng
  04/12); hai ô chọn "7 ngày qua" (header và trong thẻ) trùng nhau.
- P10: bước đọc chẩn đoán; mất ít thời gian để hiểu câu từ tóm tắt của AI (nộp lúc 20:39).
- P1, P2, P9: không nêu bước nào gây bối rối ("khá dễ dùng" là nhận xét của P2).

### 4.2 Độ chính xác chẩn đoán

- Điểm F2 và F3 cùng trung bình 4,1. Không ai nêu một kết luận sai cụ thể.
- P4: AI đôi khi tập trung vào evidence mà không nêu root cause, phải hỏi lại mới có (liên quan F5, xem 4.4).
- P5 cho rằng cần thêm ý nghĩa của các chỉ số và độ tin cậy của kết quả.
- P10: cách giải thích, tóm tắt vấn đề của AI nên viết rõ ràng, cụ thể hơn (F2 = 3).

### 4.3 Độ tin cậy

- P6 và P8: chưa biết khoảng thời gian từ lúc gây sự cố đến lúc Agent bắt được incident; muốn ghi rõ thời gian
  phát hiện và chẩn đoán. Hai người dùng cùng một câu ở O1.
- P5: cần thời điểm cập nhật dữ liệu và hướng dẫn xử lý khi có cảnh báo bất thường.
- P8 chỉ dùng trong ca thật nếu kết nối ổn định, độ trễ gom cảnh báo thấp và read-only tuyệt đối ở bước điều tra.
- F7 trung bình 4,5: người dùng yên tâm vì AI không tự thực thi (P1 cho 3, không kèm nhận xét).

### 4.4 Tính hữu ích

- F6 trung bình 4,4: 9 / 10 người cho 4–5 điểm so với cách đang làm (chỉ P5 cho 3).
- P2: app chưa tích hợp ELK và Loki, hai thành phần phổ biến cạnh stack nhóm đang dùng.
- Dùng trong ca trực thật: P2 mới ở mức demo; P3 "sẽ dùng nếu thấy tốt"; P9 "sẽ dùng nếu chạy ổn"; P5 cân nhắc
  khi đã kiểm chứng độ chính xác, ổn định, bảo mật; P7 thí điểm trên staging trước, rồi production nếu phân quyền
  duyệt chặt; P8 nếu đảm bảo điều kiện ở 4.3. P1, P4, P6, P10 không trả lời.

## 5. Bảng feedback → cải tiến → trạng thái

Mục #1–#4 và #6 đã làm. Các mục còn lại chưa làm.

| # | Feedback (nguồn) | Cải tiến đề xuất | Trạng thái |
|---|---|---|---|
| 1 | Thẻ MTTR hiện ↑ 15071%, kỳ trước gần 0 (P7) | Hiện số tuyệt đối hoặc "N/A" khi mẫu số quá nhỏ | Đã làm |
| 2 | Biểu đồ Tổng Incidents có đường cong xuống dưới 0 (P7) | Dùng nội suy không âm hoặc đường gấp khúc | Đã làm |
| 3 | Hai ô chọn "7 ngày qua" trùng nhau (P7) | Gộp về một bộ chọn khoảng thời gian | Đã làm |
| 4 | Không biết thời gian từ lúc gây sự cố đến lúc phát hiện và chẩn đoán (P6, P8) | Hiện thời gian phát hiện và thời gian chẩn đoán trên incident | Đã làm |
| 5 | AI nghiêng về evidence, thiếu root cause trong câu trả lời đầu (P4); tóm tắt của AI cần rõ ràng, cụ thể hơn (P10) | Chỉnh prompt Trợ lý AI: nêu root cause trước, evidence sau, tóm tắt cụ thể | Chưa làm |
| 6 | Khó làm quen giao diện lần đầu; nên thêm hướng dẫn (P5, P8) | Hướng dẫn ngắn hoặc chú thích trực quan | Đã làm |
| 7 | Thiếu thời điểm cập nhật dữ liệu và ý nghĩa chỉ số (P5) | Hiện "cập nhật lúc" và tooltip giải thích chỉ số | Chưa làm |
| 8 | Setup local cần nhiều env (P3) | Rút gọn `.env.example`, ghi bước setup tối thiểu | Chưa làm |
| 9 | Chưa tích hợp ELK và Loki (P2) | Ngoài phạm vi hiện tại; ghi vào backlog | Chưa làm (backlog) |

Mục chưa làm (ghi riêng theo yêu cầu): #5, #7, #8, #9.

## 6. Bằng chứng log sử dụng

Nguồn: access log backend (`kubectl logs`, pod `v2.8.0`, 8.084 dòng, 02:15:37 đến 14:17:25) và bảng `audit_log` trên
Postgres production (85 bản ghi, #108 đến #192, 08:53:50 đến 21:01:16), do G6-1 xuất ngày 06/12. Bản đã ẩn IP của cả
hai nằm ở [assets/06-pilot-logs/](assets/06-pilot-logs/) (G6-8): `06-audit-log-2026-12-06.csv` (đủ 85 bản ghi) và
`06-backend-access-log-2026-12-06.txt` (714 dòng, bỏ `/healthz`, `/health` và `GET /auth/me`). File gốc chưa ẩn IP và
log đầy đủ 8.084 dòng không đưa vào repo. Số liệu ngoài hai file này lấy từ
[01_production_deployment_report.md §4](01_production_deployment_report.md) và
[04_reliability_recovery_report.md §2](04_reliability_recovery_report.md). Giờ trong bảng là giờ Việt Nam (UTC+7), cùng
múi giờ với giờ nộp form.

### 6.1 Hoạt động ghi nhận trong ngày 06/12

| Giờ | Hoạt động | Nguồn |
|---|---|---|
| 08:53 đến 13:26 | 7 lượt `POST /auth/demo-login` (tài khoản `sre1`, `sre2`, `lead1`), 1 lượt `POST /auth/logout` | access log |
| 09:20 | `POST /chat/stream` (Trợ lý AI), 200 | access log |
| 09:24 | `POST /chaos` (tiêm lỗi vào Online Boutique), 202 | access log |
| 13:28 | `POST /chaos` `cart-pod-kill` (13:28:20), 202; `cartservice` tạo lại, Chaos Mesh báo `Recovered` | access log, 01 §3.4 |
| 13:29 | `POST /chat/stream` (Trợ lý AI), 200 | access log |

Toàn bộ 24 giờ: 8.084 dòng, 7.172 × `200`, **0 × `5xx`**. Các luồng được dùng: danh sách incident (292 lượt poll),
trang chẩn đoán của 4 incident (`inc-dea3cdc4fc`, `inc-736454fe6b`, `inc-85fb8fc9e7`, `inc-249779e333`), xem 4 đề
xuất phê duyệt (56 lượt `GET /proposals/<id>`), 1 lượt `commander`, 21 lượt xem Audit log, 2 lượt mở công cụ giám
sát (Grafana, Alertmanager).

Số liệu trên đã đối chiếu lại với file log gốc: tổng dòng, mã trạng thái (7.172 × `200`, 857 × `401`, 3 × `404`) và số
lượt `POST` đều khớp. Log chỉ bắt đầu từ 02:15:37 vì pod `v2.8.0` khởi động lúc đó, nên `--since=24h` không lấy được
phần trước.

### 6.2 Một sự cố thật được ghi lại trọn vòng (audit log và timeline incident)

Giờ gốc trong tài liệu 04 là UTC, đã đổi sang giờ Việt Nam:

| Giờ | Sự kiện |
|---|---|
| 13:28:20 | Chaos `cart-pod-kill` được tiêm |
| 13:29:46 | Incident `inc-dea3cdc4fc` mở (**86 giây** sau khi tiêm lỗi) |
| 13:31:46 | Agent chẩn đoán xong: root cause `cartservice`, độ tin cậy `medium`, **119 giây**, chi phí 0,0101 USD |
| | Agent tạo đề xuất `draft` `rollout_restart cartservice`; hệ thống không tự thực thi |
| 13:34:16 | Kubernetes tự dựng lại pod, alert hết, incident tự `resolved` |
| 13:38:21 | Chaos tự xoá |

Dữ liệu này trả lời phần nào câu hỏi của P6 (thời gian từ lúc gây sự cố đến lúc phát hiện và chẩn đoán): phát hiện
sau 86 giây, chẩn đoán xong sau 119 giây nữa. Nó cũng khớp với F7 (trung bình 4,4, người dùng yên tâm vì AI không tự
thực thi): log ghi đề xuất ở trạng thái `draft`, không có lượt thực thi nào.

Trong khoảng đo 7 ngày của tài liệu 04, pilot bấm 6 lượt chaos (2 × `recommendation-pod-failure`, 1 ×
`cart-pod-kill`, 2 × `productcatalog-delay`, 1 × `currency-cpu-stress`) và Team Lead duyệt 1 lần
`rollout_restart recommendationservice` (04/12 20:49). Hai con số này nằm ngoài 24 giờ của access log.

### 6.3 Đối chiếu phiên hoạt động với giờ nộp form

Phiên hoạt động là chuỗi request liên tiếp (ngắt khi im lặng quá 10 phút) trong access log đã bỏ probe và poll phiên.
Từ 14:17 trở đi chỉ còn audit log.

| Phiên trong log | Nội dung chính | Giờ nộp form liền sau |
|---|---|---|
| 09:18 đến 09:39 (184 request) | `sre1` đăng nhập 09:18, Trợ lý AI 09:20, tiêm lỗi `currency-cpu-stress` 09:24, xem và nhận incident `inc-85fb8fc9e7` 09:33 đến 09:34, `sre2` đăng nhập 09:38 | P1 (09:40), P2 (09:50) |
| 10:21 đến 10:30, 10:56, 11:08, 11:29 đến 11:44 (tổng 67 request) | `sre2` đăng nhập 10:29, `sre1` đăng nhập 11:29, chủ yếu poll danh sách incident | P3 (12:12), P4 (12:48) |
| 13:26 đến 13:57 (310 request) | `lead1` đăng nhập 13:26 (2 lần), tiêm lỗi `cart-pod-kill` 13:28, Trợ lý AI 13:29, xem incident `inc-dea3cdc4fc` | P5 (14:45), P6 (14:48), P7 (15:20) |
| 14:20 (audit) | `sre1` đăng nhập, không có thao tác nào ghi trong audit sau đó đến 19:12 | P5, P6, P7 |
| 20:00 đến 21:01 (audit, 61 bản ghi) | 3 tài khoản đăng nhập xen kẽ, tiêm lỗi, gửi duyệt, duyệt, thực thi | P8 (20:31), P9 (20:38), P10 (20:39) |

Giờ nộp form không cho biết người đó dùng lúc nào, và 3 tài khoản dùng chung nên không gắn được thao tác với từng
người. Bảng chỉ cho biết phiên gần nhất trước mỗi giờ nộp. Có ba điểm đáng chú ý:

- P3 và P4 nộp form (12:12, 12:48) trong khoảng 11:44 đến 13:26 không có request nào, nên phiên của họ nếu có là các
  phiên sáng.
- Từ 14:17 đến 19:12, audit chỉ có 1 lượt đăng nhập (14:20) và 2 webhook bị chặn; audit không ghi chat, poll hay
  các request `GET`, nên không loại trừ việc P5 đến P7 có xem trang trong thời gian này.
- Đợt 20:00 đến 21:01 trùng giờ nộp form của P8, P9, P10, nhưng log không ghi người thao tác.

### 6.4 Giới hạn của bằng chứng log

- **Dùng chung tài khoản:** 10 người dùng 3 tài khoản cố định (`sre1`, `sre2`, `lead1`), nên log không gắn được hành
  động với từng mã P1 đến P10. Access log có 7 lượt `demo-login` (08:53 đến 13:26) và audit có 21 lượt `auth.login`
  trong ngày, không khớp 10 người (có người dùng chung phiên, và log còn gồm phiên của nhóm phát triển).
- **Access log chỉ phủ đến 14:17**, trước giờ nộp form của P5 đến P10 (14:45 đến 20:39). Từ đó chỉ có audit log (§6.5).
- **Chat ít:** chỉ 2 lượt `POST /chat/stream` (09:20 và 13:29) trong toàn bộ log, trong khi F5 (Trợ lý AI) có 10
  điểm. Điểm F5 không dựa trên mức dùng tương ứng ở log này.
- **Audit log không ghi chat, poll hay các request `GET` thông thường.** Ngày 06/12 chưa kết thúc lúc xuất (21:17),
  nên bản xuất chưa đủ cả ngày.
- **Phỏng vấn:** có video (link ở §1). Phần định tính trong §3 và §4 lấy từ feedback form.

### 6.5 Audit log ngày 06/12

Nguồn: bảng `audit_log` trên Postgres production, xuất bằng truy vấn chỉ đọc ở phiên `default_transaction_read_only`.
85 bản ghi (#108 đến #192) từ 08:53:50 đến 21:01:16 giờ Việt Nam. Kết quả trùng với lần đọc qua
`GET /api/v1/audit` (`chain_ok = true`) ở bản ghi #108 đến #189. Bảng dưới chỉ đếm theo hành động; chi
tiết từng bản ghi nằm trong file CSV đã ẩn IP.

| Hành động | Số lần | Ghi chú |
|---|---|---|
| `auth.login` / `auth.logout` | 21 / 7 | tài khoản `sre1`, `sre2`, `lead1` |
| `incident.view` | 21 | |
| `chaos.inject` / `chaos.expire` / `chaos.reset` | 5 / 3 / 2 | `currency-cpu-stress` × 2, `cart-pod-kill`, `payment-memory-leak` × 2 |
| `proposal.create` (do agent) | 9 | |
| `proposal.submit` | 4 | |
| `proposal.approve` | 5 | 3 thành công (`lead1`), **2 bị chặn** `SELF_APPROVAL_FORBIDDEN` (`sre1` tự duyệt đề xuất do chính mình gửi) |
| `executor.run` | 3 | cả 3 lượt đứng ngay sau một `proposal.approve` thành công của `lead1` (cách 12 đến 13 giây) |
| `incident.commander` | 1 | 09:34 |
| `proposal.expire` | 1 | `p_3e559c5a`, 20:30 |
| `alert.webhook` (anonymous, `blocked`) | 3 | request thiếu bearer token từ trong cluster (14:16, 15:59, 16:58), không phải thao tác của người pilot |

**Đối chiếu với access log, trước 14:17:** 7 lượt `auth.login` (08:53, 09:18, 09:38 `sre2`, 10:29, 11:29, 13:26:30 và
13:26:44 `lead1`), 2 lượt tiêm lỗi (09:24:58 và 13:28:20) và 1 lượt `incident.commander` (09:34:08) khớp từng giờ với 7
lượt `POST /auth/demo-login`, 2 lượt `POST /chaos` và 1 lượt `POST /incidents/<id>/commander`.

**Phân bố theo giờ:** 19 bản ghi từ 08:00 đến 14:00, 5 bản ghi từ 14:00 đến 20:00 (3 webhook bị chặn, 1 lượt đăng
nhập 14:20 và 1 lượt 19:12), **58 bản ghi từ 20:00 đến 20:43** và 3 bản ghi lúc 21:00 (đăng xuất, đăng nhập, xem
incident của `lead1`).

**Phiên pilot ban ngày không có lượt gửi duyệt hay duyệt nào.** Trong khung 09:40 đến 15:20, audit chỉ có đăng nhập,
xem incident, tiêm lỗi chaos, 1 lượt nhận incident (`commander`) và đề xuất do agent tạo; mọi lượt `proposal.submit`,
`proposal.approve` và `executor.run` đều rơi vào 20:00 đến 20:40, ngoài khung giờ này. Vì vậy điểm F4 (thông tin trước
khi duyệt) của P1 đến P7 không dựa trên một lần duyệt thật trong log; log chỉ cho thấy luồng duyệt được chạy ở đợt tối.

**Điều audit log chứng minh được về an toàn (liên quan F4 và F7):** trong cả ngày, không có lượt thực thi nào mà
không có người duyệt đứng trước; người gửi đề xuất không tự duyệt được (2 lượt `blocked` lúc 20:03:08 và 20:03:19,
mã `SELF_APPROVAL_FORBIDDEN`, "Người duyệt phải là Team Lead và khác người gửi duyệt"); việc thực thi chỉ xảy ra sau
khi `lead1` duyệt và kiểm lại `policy` và `dry_run` đều `pass`.

**Ảnh chụp trang Audit (giao diện web):** các bản ghi #108 đến #189 lúc chụp. Các bản ghi #132 đến #159 và #190 đến
#192 không có trong ảnh; đủ trong file CSV ở `assets/06-pilot-logs/`.

| Bản ghi | Thời gian | Ảnh |
|---|---|---|
| #189 đến #180 | 20:43:17 đến 20:36:52 | ![Audit #189 đến #180](assets/06-audit-189-180.png) |
| #179 đến #170 | 20:36:39 đến 20:30:18 | ![Audit #179 đến #170](assets/06-audit-179-170.png) |
| #169 đến #160 | 20:22:18 đến 20:12:25 | ![Audit #169 đến #160](assets/06-audit-169-160.png) |
| #131 đến #122 | 19:12:21 đến 13:28:20 | ![Audit #131 đến #122](assets/06-audit-131-122.png) |
| #122 đến #113 | 13:28:20 đến 09:34:08 | ![Audit #122 đến #113](assets/06-audit-122-113.png) |
| #112 đến #108 | 09:33:33 đến 08:53:50 | ![Audit #112 đến #108](assets/06-audit-112-108.png) |
