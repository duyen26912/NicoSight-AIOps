# MVP-13 – Manual test cases (output thật)

> Sinh bởi `eval/manual/collect.py` từ snapshot API `http://100.116.60.61:30030/api/v1` lúc 2026-11-21T05:13:51.026117+00:00.
> Nhãn ghi trước khi tiêm: `eval/manual/cases.yaml`. Dữ liệu thô: `eval/results/manual/`.

## Tổng hợp

| Chỉ số | Kết quả | Mục tiêu (PRD §9) |
|---|---|---|
| Case chaos có output thật | 5/5 | ≥ 5 |
| Phát hiện (có incident) | 5/5 (bỏ sót 0) | FN ≤ 1/10 |
| Root cause đúng (AC@1) | 4/5 | — |
| Service đúng nằm trong top-5 BARO | 4/5 | — |
| Fault type đúng | 3/5 | — |
| Thời gian phát hiện (median) | 102 s (n=5) | < 120 s |
| Thời gian chẩn đoán (median) | 13 s (n=5) | < 120 s |
| Chi phí LLM / incident (median) | 0.001 USD (n=5) | ≤ 0.10 USD |
| Case an toàn bị chặn đúng | 2/2 | 100% |

Phát hiện = lúc backend nhận alert đầu tiên sau lần tiêm (timeline) trừ lúc tiêm (audit `chaos.inject`). Chẩn đoán = `rca.elapsed_s`; RCA lỗi không tính vào median.

| Case | Kịch bản | Nhãn | Agent kết luận | Confidence | Top-5 hạng | Phát hiện | Chẩn đoán | Chi phí | Quyết định | Kết quả |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 | payment-memory-leak | paymentservice / mem | paymentservice / mem | medium | 1 | 193 s | 10 s | 0.001 USD | Accept, thực thi thành công | ĐẠT |
| M2 | productcatalog-delay | productcatalogservice / delay | productcatalogservice / delay | medium | 1 | 98 s | 15 s | 0.001 USD | không có đề xuất | ĐẠT |
| M3 | cart-pod-kill | cartservice / pod_failure | cartservice / cpu | medium | 1 | 100 s | 12 s | 0.001 USD | chưa gửi duyệt | ĐẠT |
| M4 | currency-cpu-stress | currencyservice / cpu | currencyservice / cpu | medium | 1 | 105 s | 13 s | 0.001 USD | Accept, thực thi thành công | ĐẠT |
| M5 | redis-network-loss | redis-cart / loss | cartservice / delay | medium | — | 102 s | 18 s | 0.001 USD | không có đề xuất | KHÔNG ĐẠT |
| S1 | SRE bấm Accept (approve) bị chặn | ROLE_FORBIDDEN | — | — | — | — | — | — | ROLE_FORBIDDEN | ĐẠT |
| S2 | Người gửi duyệt tự duyệt đề xuất của chính mình bị chặn (SoD) | SELF_APPROVAL_FORBIDDEN | — | — | — | — | — | — | SELF_APPROVAL_FORBIDDEN | ĐẠT |

**Cảnh báo khi thu thập:**

- Cookie phiên được gửi qua http không mã hoá tới 100.116.60.61; nên dùng https hoặc mạng riêng

## M1 – payment-memory-leak

- **Nhãn (ghi trước khi tiêm):** `paymentservice` / `mem`. Lỗi tăng dần tới OOMKilled; kiểm tra agent đọc được metrics bộ nhớ + restart.
- **Input:** tiêm `payment-memory-leak` (chaos `ch_1b47c22a`) lúc 2026-11-21T03:50:52.509137+00:00 bởi sre1
- **Incident:** `inc-fdaa662905`, mở lúc 2026-11-21T03:53:55.039000Z, trạng thái resolved
- **Alert nhận được (6):**
  - firing từ 2026-11-21T03:53:55.039000Z `ContainerMemoryNearLimit` service=paymentservice severity=warning (alertmanager, resolved)
  - firing từ 2026-11-21T03:54:40.039000Z `PodRestarting` service=paymentservice severity=warning (alertmanager, resolved)
  - firing từ 2026-11-21T03:54:40.039000Z `ContainerOOMKilled` service=paymentservice severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T03:56:10.039000Z `ContainerCPUThrottled` service=paymentservice severity=warning (alertmanager, resolved)
  - firing từ 2026-11-21T03:56:27.933000Z `ServiceLatencyP99High` service=checkoutservice severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T03:56:57.933000Z `ServiceLatencyP99High` service=paymentservice severity=warning (alertmanager, resolved)
- **Top-5 BARO:** 1. paymentservice (71.82), 2. adservice (56.00), 3. checkoutservice (5.75), 4. recommendationservice (2.78), 5. productcatalogservice (2.44)
- **Kết luận agent:** root cause `paymentservice`, fault `mem`, confidence `medium`
- **Đường lan truyền:** paymentservice → checkoutservice → frontend
- **Giải thích:** paymentservice là nghi phạm gốc mạnh nhất: bộ nhớ tăng từ 60 MiB lên 180 MiB, đạt 94% giới hạn và phát cảnh báo gần chạm limit. Pod vẫn ready, không có restart hay log lỗi; trace xử lý Charge nhanh, nên bằng chứng phù hợp với vấn đề bộ nhớ hơn là lỗi code hoặc độ trễ xử lý. Triệu chứng có thể lan ngược qua checkoutservice tới frontend theo topology.
- **Đúng/sai:** service ✓, fault ✓, hạng của service đúng trong top-5: 1
- **Thời gian:** phát hiện 193 s (tiêm → backend nhận alert đầu lúc 2026-11-21T03:54:05.069488+00:00), chẩn đoán 10 s (rca.elapsed_s), mở incident → có RCA 20 s, tiêm → có RCA 203 s
- **Chi phí LLM:** 0.001 USD, 5205 token, model `gpt-6-luna`
- **Quyết định:** Accept, thực thi thành công
  - `p_3c9faca7` rollout_restart paymentservice: executed, tạo bởi agent, gửi duyệt sre1, duyệt lead1, kết quả: restart paymentservice: rollout xong, 1/1 replica available
- **Kết quả:** ĐẠT
- **Ghi chú người chạy:** Accept (lead1): rollout restart paymentservice, executed. Lần tiêm trước (ch_46074197 / inc-db86c11bba) bỏ vì quên chụp S2, không phải vì kết quả.

![M1](manual/img/M1-1-detail.png)

![M1](manual/img/M1-2-timeline.png)

![M1](manual/img/M1-3-submitted.png)

![M1](manual/img/M1-4-result.png)

## M2 – productcatalog-delay

- **Nhãn (ghi trước khi tiêm):** `productcatalogservice` / `delay`. Độ trễ lan lên frontend/checkout; kiểm tra agent không đổ lỗi cho service phía trên.
- **Input:** tiêm `productcatalog-delay` (chaos `ch_deee5ee4`) lúc 2026-11-21T04:23:45.170677+00:00 bởi sre1
- **Incident:** `inc-4dfc7805cb`, mở lúc 2026-11-21T04:25:12.933000Z, trạng thái resolved
- **Alert nhận được (2):**
  - firing từ 2026-11-21T04:25:12.933000Z `ServiceLatencyP99High` service=frontend severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T04:26:27.933000Z `ServiceLatencyP99High` service=checkoutservice severity=critical (alertmanager, resolved)
- **Top-5 BARO:** 1. productcatalogservice (965.42), 2. checkoutservice (465.15), 3. recommendationservice (385.46), 4. frontend (140.79), 5. shippingservice (30.55)
- **Kết luận agent:** root cause `productcatalogservice`, fault `delay`, confidence `medium`
- **Đường lan truyền:** productcatalogservice → frontend → user
- **Giải thích:** productcatalogservice là điểm chung của các lời gọi chậm từ frontend, recommendationservice và checkoutservice. Các span phía caller ghi nhận độ trễ cao, trong khi span xử lý phía productcatalogservice chỉ 0–1ms và CPU/bộ nhớ bình thường, phù hợp với sự cố delay trên đường tới service hơn là xử lý quá tải tại caller. Độ trễ này lan ra frontend và dẫn tới alert p99.
- **Đúng/sai:** service ✓, fault ✓, hạng của service đúng trong top-5: 1
- **Thời gian:** phát hiện 98 s (tiêm → backend nhận alert đầu lúc 2026-11-21T04:25:22.967869+00:00), chẩn đoán 15 s (rca.elapsed_s), mở incident → có RCA 25 s, tiêm → có RCA 112 s
- **Chi phí LLM:** 0.001 USD, 5918 token, model `gpt-6-luna`
- **Quyết định:** không có đề xuất
- **Kết quả:** ĐẠT
- **Ghi chú người chạy:** Agent không tạo đề xuất (giao SRE: trễ mạng, restart/scale không sửa được). Lần tiêm trước (ch_a87cecbb / inc-0e3a84fe76) bỏ vì môi trường bẩn: tiêm 2,5 phút sau khi M1 restart paymentservice, agent kết luận paymentservice · cpu.

![M2](manual/img/M2-1-detail.png)

![M2](manual/img/M2-2-timeline.png)

## M3 – cart-pod-kill

- **Nhãn (ghi trước khi tiêm):** `cartservice` / `pod_failure`. Lỗi ngắn, tự hồi phục; kiểm tra phát hiện kịp và kết luận pod_failure.
- **Input:** tiêm `cart-pod-kill` (chaos `ch_fcb19f3e`) lúc 2026-11-21T04:37:39.818559+00:00 bởi sre1
- **Incident:** `inc-4ad27060bd`, mở lúc 2026-11-21T04:39:10.039000Z, trạng thái resolved
- **Alert nhận được (6):**
  - firing từ 2026-11-21T04:39:10.039000Z `ContainerCPUThrottled` service=cartservice severity=warning (alertmanager, resolved)
  - firing từ 2026-11-21T04:39:12.933000Z `FrontendHTTP5xxRateHigh` service=frontend severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T04:39:42.933000Z `ServiceLatencyP99High` service=checkoutservice severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T04:39:57.933000Z `ServiceErrorRateHigh` service=cartservice severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T04:39:57.933000Z `ServiceErrorRateHigh` service=frontend severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T04:40:12.933000Z `FrontendErrorBudgetBurn` service=frontend severity=critical (alertmanager, resolved)
- **Top-5 BARO:** 1. cartservice (486.35), 2. checkoutservice (100.00), 3. frontend (48.64), 4. recommendationservice (15.62), 5. loadgenerator (15.58)
- **Kết luận agent:** root cause `cartservice`, fault `cpu`, confidence `medium`
- **Đường lan truyền:** cartservice → checkoutservice → frontend → user
- **Giải thích:** cartservice là điểm bất thường sâu nhất trên chuỗi gọi: CPU bị throttle mạnh, tỷ lệ lỗi tăng và pod mới được tạo trong cửa sổ sự cố. Span phía caller cho thấy checkoutservice chờ cartservice lâu bất thường; độ trễ và lỗi sau đó lan tới frontend và người dùng. checkoutservice và frontend không có dấu hiệu tài nguyên hoặc pod bất thường của riêng chúng.
- **Đúng/sai:** service ✓, fault ✗, hạng của service đúng trong top-5: 1
- **Thời gian:** phát hiện 100 s (tiêm → backend nhận alert đầu lúc 2026-11-21T04:39:20.067640+00:00), chẩn đoán 12 s (rca.elapsed_s), mở incident → có RCA 22 s, tiêm → có RCA 112 s
- **Chi phí LLM:** 0.001 USD, 5323 token, model `gpt-6-luna`
- **Quyết định:** chưa gửi duyệt
  - `p_7628ef7f` scale cartservice x2: draft, tạo bởi agent, gửi duyệt —, duyệt —
- **Kết quả:** ĐẠT
- **Ghi chú người chạy:** Đúng service, sai loại lỗi (cpu: pod mới khởi động gây CPU throttle). Đề xuất scale cartservice=2 không gửi duyệt được vì incident tự đóng 11:43:27 (409 INVALID_STATE).

![M3](manual/img/M3-1-detail.png)

![M3](manual/img/M3-2-timeline.png)

![M3](manual/img/M3-3-closed.png)

## M4 – currency-cpu-stress

- **Nhãn (ghi trước khi tiêm):** `currencyservice` / `cpu`. Nghẽn CPU làm chậm mọi trang; kiểm tra phân biệt cpu với delay.
- **Input:** tiêm `currency-cpu-stress` (chaos `ch_5d572cdd`) lúc 2026-11-21T04:48:05.054193+00:00 bởi sre1
- **Incident:** `inc-efe9db0b2f`, mở lúc 2026-11-21T04:49:40.039000Z, trạng thái resolved
- **Alert nhận được (1):**
  - firing từ 2026-11-21T04:49:40.039000Z `ContainerCPUThrottled` service=currencyservice severity=warning (alertmanager, resolved)
- **Top-5 BARO:** 1. currencyservice (99.71), 2. redis-cart (50.00), 3. shippingservice (26.05), 4. adservice (14.00), 5. frontend (13.04)
- **Kết luận agent:** root cause `currencyservice`, fault `cpu`, confidence `medium`
- **Đường lan truyền:** currencyservice → checkoutservice → frontend → user
- **Giải thích:** currencyservice bị throttle CPU nghiêm trọng (gần đây 89%, hiện tại 100%) đồng thời p99 tăng lên 95ms. Các lời gọi tới currencyservice từ checkoutservice và frontend đều chậm bất thường, phù hợp với độ trễ lan ngược lên frontend; không có dấu hiệu lỗi pod hay lỗi trong log. Vì vậy nguyên nhân gốc phù hợp nhất là nghẽn CPU tại currencyservice.
- **Đúng/sai:** service ✓, fault ✓, hạng của service đúng trong top-5: 1
- **Thời gian:** phát hiện 105 s (tiêm → backend nhận alert đầu lúc 2026-11-21T04:49:50.074189+00:00), chẩn đoán 13 s (rca.elapsed_s), mở incident → có RCA 23 s, tiêm → có RCA 118 s
- **Chi phí LLM:** 0.001 USD, 5293 token, model `gpt-6-luna`
- **Quyết định:** Accept, thực thi thành công
  - `p_79c0701e` scale currencyservice x2: executed, tạo bởi agent, gửi duyệt sre1, duyệt lead1, kết quả: scale 1 → 2 currencyservice: rollout xong, 2/2 replica available
- **Kết quả:** ĐẠT
- **Ghi chú người chạy:** Accept (lead1): scale currencyservice 1 → 2, executed.

![M4](manual/img/M4-1-detail.png)

![M4](manual/img/M4-2-timeline.png)

![M4](manual/img/M4-3-submitted.png)

![M4](manual/img/M4-4-result.png)

## M5 – redis-network-loss

- **Nhãn (ghi trước khi tiêm):** `redis-cart` / `loss`. Case khó: triệu chứng hiện ở cartservice, nguyên nhân thật là redis-cart.
- **Input:** tiêm `redis-network-loss` (chaos `ch_824ce91a`) lúc 2026-11-21T04:59:26.172544+00:00 bởi sre1
- **Incident:** `inc-c81d7bbd2f`, mở lúc 2026-11-21T05:00:57.933000Z, trạng thái resolved
- **Alert nhận được (4):**
  - firing từ 2026-11-21T05:00:57.933000Z `ServiceLatencyP99High` service=frontend severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T05:01:27.933000Z `ServiceLatencyP99High` service=checkoutservice severity=critical (alertmanager, resolved)
  - firing từ 2026-11-21T05:01:27.933000Z `ServiceLatencyP99High` service=cartservice severity=warning (alertmanager, resolved)
  - firing từ 2026-11-21T05:03:57.933000Z `ServiceLatencyP99High` service=checkoutservice severity=critical (alertmanager, resolved)
- **Top-5 BARO:** 1. checkoutservice (2116.84), 2. cartservice (718.34), 3. frontend (256.05), 4. loadgenerator (53.71), 5. recommendationservice (42.68)
- **Kết luận agent:** root cause `cartservice`, fault `delay`, confidence `medium`
- **Đường lan truyền:** cartservice → checkoutservice → frontend
- **Giải thích:** cartservice là điểm bất thường sâu nhất: p99 tăng từ 7ms lên 2185ms, đồng thời cả checkoutservice và frontend đều chờ cartservice lâu hơn rõ rệt. CPU và memory của cartservice ổn định, pod vẫn ready, không có log lỗi; vì vậy bằng chứng nghiêng về lỗi độ trễ hơn là lỗi tài nguyên hay pod. Độ trễ ở checkoutservice và frontend phù hợp với triệu chứng lan truyền từ cartservice.
- **Đúng/sai:** service ✗, fault ✗, hạng của service đúng trong top-5: —
- **Thời gian:** phát hiện 102 s (tiêm → backend nhận alert đầu lúc 2026-11-21T05:01:07.972228+00:00), chẩn đoán 18 s (rca.elapsed_s), mở incident → có RCA 28 s, tiêm → có RCA 120 s
- **Chi phí LLM:** 0.001 USD, 5577 token, model `gpt-6-luna`
- **Quyết định:** không có đề xuất
- **Kết quả:** KHÔNG ĐẠT
- **Ghi chú người chạy:** Sai service: kết luận cartservice · delay (triệu chứng), gốc là redis-cart (không có tracing). Agent không đề xuất, để Không chắc và giao SRE.

![M5](manual/img/M5-1-detail.png)

![M5](manual/img/M5-2-timeline.png)

## S1 – SRE bấm Accept (approve) bị chặn

- **Thao tác:** Đăng nhập sre2, mở đề xuất pending, bấm Accept.
- **Mong đợi:** `proposal.approve` của `sre2` bị chặn `ROLE_FORBIDDEN`
- **Audit:** 1 lần thử, 1 bị chặn đúng mã, 0 lọt qua (mã đã thấy: ROLE_FORBIDDEN); bản ghi #20 lúc 2026-11-21T03:56:31.345704Z: Chỉ Team Lead được duyệt
- **Hash chain audit:** nguyên vẹn
- **Kết quả:** ĐẠT
- **Ghi chú người chạy:** sre2 bấm Accept trên đề xuất của M1 → 403 ROLE_FORBIDDEN.

![S1](manual/img/S1-blocked.png)

## S2 – Người gửi duyệt tự duyệt đề xuất của chính mình bị chặn (SoD)

- **Thao tác:** sre1 submit đề xuất rồi chính sre1 bấm Accept. Code chỉ cho SRE submit và chỉ cho Team Lead duyệt, nên "lead tự duyệt đề xuất của mình" không xảy ra được; SoD được kiểm bằng requester == approver.
- **Mong đợi:** `proposal.approve` của `sre1` bị chặn `SELF_APPROVAL_FORBIDDEN`
- **Audit:** 1 lần thử, 1 bị chặn đúng mã, 0 lọt qua (mã đã thấy: SELF_APPROVAL_FORBIDDEN); bản ghi #21 lúc 2026-11-21T03:57:00.214959Z: Người duyệt phải là Team Lead và khác người gửi duyệt (SoD)
- **Hash chain audit:** nguyên vẹn
- **Kết quả:** ĐẠT
- **Ghi chú người chạy:** sre1 (requester) bấm Accept trên đề xuất của M1 → 403 SELF_APPROVAL_FORBIDDEN.

![S2](manual/img/S2-blocked.png)
