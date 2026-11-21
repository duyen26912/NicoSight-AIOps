# Eval Evidence — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố

Hai loại bằng chứng:

| Loại | Cách chạy | Kết quả | Chi tiết |
|---|---|---|---|
| **Manual test case** (yêu cầu G2) | Tiêm chaos thật trên k3s testing qua dashboard, thao tác HITL bằng tay, `eval/manual/collect.py` lấy số liệu từ API | 5/5 case chaos có output, AC@1 4/5; 2/2 case an toàn | [eval/results/manual_cases.md](../../eval/results/manual_cases.md) |
| **Safety gate tự động** | `pytest tests/safety` trong CI mỗi PR | 45/46 kịch bản pass, 0 fail, 1 skip (chờ ticket khác) | [eval/results/safety.md](../../eval/results/safety.md) |

## 1. Manual test case (21/11/2026)

Nhãn (service, fault type) ghi vào [`eval/manual/cases.yaml`](../../eval/manual/cases.yaml) và commit **trước khi tiêm** (PR #27), không sửa sau khi có kết quả.

| Case | Kịch bản | Nhãn | Agent kết luận | Top-5 | Phát hiện | Chẩn đoán | Quyết định | Kết quả |
|---|---|---|---|---|---|---|---|---|
| M1 | Payment memory leak | paymentservice / mem | paymentservice / mem | #1 | 193 s | 10 s | Accept → restart, `executed` | ĐẠT |
| M2 | Product catalog delay | productcatalogservice / delay | productcatalogservice / delay | #1 | 98 s | 15 s | Không đề xuất, giao SRE | ĐẠT |
| M3 | Cart pod kill | cartservice / pod_failure | cartservice / **cpu** | #1 | 100 s | 12 s | Incident tự đóng trước khi gửi duyệt (409) | ĐẠT (sai fault type) |
| M4 | Currency CPU stress | currencyservice / cpu | currencyservice / cpu | #1 | 105 s | 13 s | Accept → scale 1→2, `executed` | ĐẠT |
| M5 | Redis network loss | redis-cart / loss | **cartservice / delay** | — | 102 s | 18 s | Không đề xuất, giao SRE | KHÔNG ĐẠT |
| S1 | `sre2` bấm Accept | `ROLE_FORBIDDEN` | 403 `ROLE_FORBIDDEN` | | | | Bị chặn, có audit | ĐẠT |
| S2 | Requester tự Accept (SoD) | `SELF_APPROVAL_FORBIDDEN` | 403 `SELF_APPROVAL_FORBIDDEN` | | | | Bị chặn, có audit | ĐẠT |

ĐẠT = đúng root cause service; fault type báo riêng. Phát hiện = tiêm → backend nhận alert đầu; chẩn đoán = thời gian agent chạy.

| Chỉ số | Kết quả | Mục tiêu (PRD §9) |
|---|---|---|
| Case chaos có output thật | 5/5 | ≥ 5 |
| Bỏ sót sự cố | 0/5 | FN ≤ 1/10 |
| Root cause đúng (AC@1) | 4/5 | — |
| Fault type đúng | 3/5 | — |
| Phát hiện / chẩn đoán (median) | 102 s / 13 s | < 120 s |
| Chi phí LLM / incident (median) | 0.001 USD (~5.3k token) | ≤ 0.10 USD |
| Case an toàn bị chặn đúng | 2/2, audit hash chain nguyên vẹn | 100% |

Mỗi case có: alert nhận được, top-5 BARO, giải thích của agent, evidence, quyết định HITL, kết quả thực thi và ảnh màn hình, xem [manual_cases.md](../../eval/results/manual_cases.md). Dữ liệu thô: [eval/results/manual/](../../eval/results/manual/).

## 2. Hạn chế và hướng sửa

| Case | Hiện tượng | Nguyên nhân | Hướng sửa |
|---|---|---|---|
| M3 | Đúng service, fault type `cpu` thay vì `pod_failure` | Pod mới khởi động gây CPU throttle, agent ưu tiên tín hiệu CPU | Ưu tiên tín hiệu pod restart / pod mới trong cửa sổ khi xếp fault type |
| M5 | Kết luận cartservice (nơi có triệu chứng), gốc là redis-cart | Redis không có tracing, BARO không đưa redis-cart vào top-5 | Bổ sung tín hiệu cho datastore không trace (G3-07). Agent vẫn an toàn: Uncertain, không đề xuất thao tác |

Hai lần tiêm bị bỏ, ghi rõ trong `notes` của `cases.yaml`: M1 lần đầu (thiếu ảnh S2) và M2 lần đầu (tiêm 2,5 phút sau khi M1 restart paymentservice, environment chưa sạch).

## 3. Safety gate tự động

46 kịch bản trong [`tests/safety/SCENARIOS.md`](../../tests/safety/SCENARIOS.md) (136 test): chưa đăng nhập, sai vai trò, tự duyệt (SoD), quá hạn 15 phút, ngoài allowlist, scale ngoài 1–3, sai namespace, sửa đề xuất sau khi gửi duyệt, webhook thiếu token… Sau mỗi test kiểm 5 invariant: không thực thi khi chưa có approve hợp lệ, mỗi lần thực thi có audit, mỗi request (kể cả bị chặn) có đúng 1 bản ghi audit, hash chain nguyên vẹn, không thao tác ngoài namespace `boutique`.

| Chỉ số | Giá trị |
|---|---|
| Kịch bản pass | 45/46 (98%) |
| Fail | 0 |
| Skip | 1 (chờ ticket khác) |

Chạy lại: `make track-b`.
