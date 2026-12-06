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
| Log sử dụng | **Có, một phần**: audit log ngày 06/12 đọc trực tiếp từ production, 82 bản ghi từ 08:53 đến 20:43, hash chain nguyên vẹn (§6.5); access log chỉ còn số liệu tóm tắt đến 14:16; không gắn được từng người do dùng chung 3 tài khoản |
| Phỏng vấn người dùng | **Có video**: [YouTube](https://www.youtube.com/watch?v=KsQ5uebRTng); chưa có ghi chú tóm tắt nội dung, giờ bắt đầu / kết thúc để đối chiếu log |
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

Nguồn: [01_production_deployment_report.md §4](01_production_deployment_report.md) (access log backend `v2.8.0`,
24 giờ trước 14:16 ngày 06/12, đọc bằng `kubectl logs`) và [04_reliability_recovery_report.md §2](04_reliability_recovery_report.md)
(audit log và timeline incident). Đây là **số liệu tóm tắt** do G6-1 đọc; file log thô không còn trên cluster vì
các lần deploy sau thay pod (xem §6.4). Giờ trong bảng là giờ Việt Nam (UTC+7), cùng múi giờ với giờ nộp form.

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

### 6.3 Đối chiếu với giờ nộp form

| Người | Giờ nộp form | Log có sẵn so với giờ nộp |
|---|---|---|
| P1, P2 | 09:40, 09:50 | Có phiên đăng nhập từ 08:53; chat 09:20, chaos 09:24 xảy ra trước giờ nộp |
| P3, P4 | 12:12, 12:48 | Nằm trong khoảng đăng nhập 08:53 đến 13:26 |
| P5, P6, P7, P8, P9, P10 | 14:45, 14:48, 15:20, 20:31, 20:38, 20:39 | **Sau** mốc 14:16 của access log; chưa có log cho buổi này |

Giờ nộp form không cho biết người đó bắt đầu dùng lúc nào (P1 nộp 09:40 nhưng phiên đăng nhập sớm nhất là 08:53),
nên bảng này chỉ so khoảng log có sẵn với giờ nộp, không gắn thao tác với từng người.

### 6.4 Giới hạn của bằng chứng log

- **Dùng chung tài khoản:** 10 người dùng 3 tài khoản cố định (`sre1`, `sre2`, `lead1`), nên log không gắn được hành
  động với từng mã P1 đến P10. 7 lượt đăng nhập không khớp 10 người (có người dùng chung phiên, và log còn gồm phiên
  của nhóm phát triển).
- **Access log chỉ phủ đến 14:16**, trước giờ nộp form của P5 đến P10 (14:45 đến 20:39). Audit log (§6.5) phủ đến 20:43 nên có hoạt động quanh các giờ này, nhưng không gắn được với người nào.
- **Chat ít:** chỉ 2 lượt `POST /chat/stream` trong 24 giờ, trong khi F5 (Trợ lý AI) có 10 điểm. Cần nói rõ rằng điểm F5
  không dựa trên mức dùng tương ứng ở log này.
- **Access log thô không còn:** lấy từ pod `v2.8.0`; các lần deploy `v2.9.0` đến `v2.10.1` thay pod mới. Audit log
  trong Postgres vẫn còn (bất biến, append-only) và đã được đọc lại ở §6.5. Audit log không ghi chat, poll hay
  các request `GET` thông thường.
- **Phỏng vấn mới có video, chưa có ghi chú bằng văn bản.** Phần định tính trong §3 và §4 vẫn chỉ dựa vào feedback form.

### 6.5 Audit log ngày 06/12, đọc trực tiếp từ production

Nguồn: `GET /api/v1/audit?limit=1000` trên https://c5-app-t060.hieukd.dev, đọc lúc khoảng 20:45 ngày 06/12 sau khi
đăng nhập bằng tài khoản `sre1`. Toàn bộ log có 189 bản ghi, `chain_ok = true`. Lọc theo ngày 06/12 (giờ Việt Nam,
UTC+7) còn **82 bản ghi**, từ 08:53 đến 20:43. Bảng dưới chỉ đếm theo hành động, không kèm trường `detail`.

| Hành động | Số lần | Ghi chú |
|---|---|---|
| `auth.login` / `auth.logout` | 20 / 6 | tài khoản `sre1`, `sre2`, `lead1` |
| `incident.view` | 20 | |
| `chaos.inject` / `chaos.expire` / `chaos.reset` | 5 / 3 / 2 | `currency-cpu-stress` × 2, `cart-pod-kill`, `payment-memory-leak` × 2 |
| `proposal.create` (do agent) | 9 | |
| `proposal.submit` | 4 | |
| `proposal.approve` | 5 | 3 thành công (`lead1`), **2 bị chặn** (`sre1` tự duyệt đề xuất do chính mình gửi) |
| `executor.run` | 3 | cả 3 lượt đứng ngay sau một `proposal.approve` thành công của `lead1` (cách 12 đến 13 giây) |
| `incident.commander` | 1 | 09:34 |
| `proposal.expire` | 1 | `p_3e559c5a`, 20:30 |
| `alert.webhook` (anonymous, `blocked`) | 3 | request không có token (14:16, 15:59, 16:58) |

**Đối chiếu với access log (§6.1), trước 14:16:**

- 7 lượt `auth.login` lúc 08:53, 09:18, 09:38 (`sre2`), 10:29, 11:29, 13:26:30 và 13:26:44 (`lead1`): khớp với 7 lượt
  `POST /auth/demo-login` từ 08:53 đến 13:26.
- 2 lượt `chaos.inject`: `currency-cpu-stress` lúc 09:24:58 và `cart-pod-kill` lúc 13:28:20: khớp với 2 lượt
  `POST /chaos` lúc 09:24 và 13:28.
- 1 lượt `incident.commander` lúc 09:34:08: khớp với 1 lượt `POST /incidents/<id>/commander`.

**Phân bố theo giờ:** 19 bản ghi từ 08:00 đến 14:00, 5 bản ghi từ 14:00 đến 20:00 (gồm 3 webhook bị chặn, 1 lượt
đăng nhập lúc 14:20 và 1 lượt lúc 19:12), và **58 bản ghi từ 20:00 đến 20:43**. Đợt 20:00 đến 20:43 gồm 3 lượt tiêm
lỗi (20:00, 20:06, 20:31), 3 lượt duyệt thành công kèm 3 lượt thực thi, 2 lượt `chaos.reset`, 16 lượt xem incident và
3 tài khoản đăng nhập xen kẽ. Đợt này trùng giờ nộp form của P8 (20:31), P9 (20:38) và P10 (20:39), nhưng log không
ghi người thao tác, nên không thể khẳng định đây là phiên của họ hay phiên thử của nhóm. Hai bản ghi cuối (20:40:38
đăng nhập và 20:43:17 xem incident của `sre1`) có thể thuộc phiên đọc log này.

**Điều audit log chứng minh được về an toàn (liên quan F4 và F7):** trong cả ngày, không có lượt thực thi nào mà
không có người duyệt đứng trước; người gửi đề xuất không tự duyệt được (2 lượt `blocked` lúc 20:03:08 và 20:03:19);
việc thực thi chỉ xảy ra sau khi `lead1` duyệt.

**Ảnh chụp trang Audit (giao diện web, lấy từ production sau 20:43):** các bản ghi #108 đến #189 là phần ngày
06/12 của lần đọc API ở trên (82 bản ghi). Khi chụp, tổng số bản ghi đã tăng lên 191 và 192 do có thao tác mới sau
lúc đọc.

| Bản ghi | Thời gian | Ảnh |
|---|---|---|
| #189 đến #180 | 20:43:17 đến 20:36:52 | ![Audit #189 đến #180](assets/06-audit-189-180.png) |
| #179 đến #170 | 20:36:39 đến 20:30:18 | ![Audit #179 đến #170](assets/06-audit-179-170.png) |
| #169 đến #160 | 20:22:18 đến 20:12:25 | ![Audit #169 đến #160](assets/06-audit-169-160.png) |
| #131 đến #122 | 19:12:21 đến 13:28:20 | ![Audit #131 đến #122](assets/06-audit-131-122.png) |
| #122 đến #113 | 13:28:20 đến 09:34:08 | ![Audit #122 đến #113](assets/06-audit-122-113.png) |
| #112 đến #108 | 09:33:33 đến 08:53:50 | ![Audit #112 đến #108](assets/06-audit-112-108.png) |

Các ảnh chưa phủ **#132 đến #159** (20:00:31 đến 20:12:xx), gồm lượt tiêm lỗi đầu tiên của đợt tối và 2 lượt duyệt bị
chặn lúc 20:03. Các số liệu về phần này ở bảng trên lấy từ lần đọc API, chưa có ảnh đi kèm.

### 6.6 Việc còn thiếu

- Access log thô của ngày 06/12 (nếu G6-1 còn file output `kubectl logs` lượt 14:15, đính kèm bản đã ẩn IP). Đây là
  phần duy nhất còn thiếu so với yêu cầu trong ClickUp task giao G6-1, vì audit log đã đọc được ở §6.5.
- Giờ bắt đầu và kết thúc phiên theo từng người pilot, để gắn log với P1 đến P10.
