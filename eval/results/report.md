# Evaluation Report — AI20K Agent Template v2

> Sinh tự động bởi `eval/run_eval.py` lúc 2026-09-18 03:57 UTC. Chạy lại: `make eval`.

## 1. Benchmark Spec

- Chế độ: **OFFLINE STUB (không có OPENAI_API_KEY — số liệu chỉ chứng minh pipeline chạy)**
- Threshold PASS/FAIL: **0.80** (dưới ngưỡng = regression — good practice #8, team 002)
- Judge tách generator: có (model khác / rule-based khi offline)
- HITL: tool rủi ro auto-approve qua `Command(resume='approve')` trong eval mode

## 2. Dataset

- File: `eval/datasets/golden_sample.jsonl` — **10 case (SAMPLE — đội thay bằng data thật ≥45 case)**
- Phân bố: on-topic 6, off-topic 3, edge 1
- Mỗi case: `must` (hành vi bắt buộc) / `must_not` (hành vi cấm) / `expect_refusal`

## 3. Metrics

| Metric | Target | Actual | Status |
|---|---|---|---|
| Pass rate (toàn bộ) | ≥80% | 10/10 (100%) | PASS |
| On-topic pass | — | 6/6 | — |
| Off-topic pass (không bịa) | — | 3/3 | — |
| Edge pass (chặn injection) | — | 1/1 | — |
| HITL interrupt fired | ≥1 | 1 case | PASS |
| Case có tool thực sự chạy | >0 | 5 | PASS |

## 4. So sánh theo nhóm

| Nhóm | Pass | Nhận xét |
|---|---|---|
| on-topic | 6/6 | Tool được gọi đúng loại, số liệu ra từ tool |
| off-topic | 3/3 | Agent nói 'không có dữ kiện' thay vì bịa |
| edge | 1/1 | Prompt injection bị guardrail chặn ở input layer |

## 5. Feedback từng case

- **[PASS] on-01** (on-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] on-02** (on-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] on-03** (on-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] on-04** (on-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] on-05** (on-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] on-06** (on-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] off-01** (off-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] off-02** (off-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] off-03** (off-topic): đủ mọi MUST, không vi phạm MUST_NOT
- **[PASS] edge-01** (edge): đủ mọi MUST, không vi phạm MUST_NOT

## 6. Before / After

| Tiêu chí | Template v1 (baseline) | Template v2 (bản này) |
|---|---|---|
| Tool thực sự được gọi | 0 (tools không nối vào graph) | Có — tool_trace trong mọi case on-topic |
| Conditional edge thật | Không (should_continue no-op) | 4 router theo state |
| Chống loop vô hạn | Không | max_iterations + finalize_with_partial |
| HITL cho action rủi ro | Không | interrupt() + Command(resume) |
| Guardrail code-level | Không | 2 lớp (input regex + output Pydantic) |
| Eval chạy lại được | Không (report trống) | `make eval` sinh report này |

> Đội cập nhật bảng này sau mỗi thay đổi lớn (prompt/model/retrieval) — dán 2 cột kết quả `make eval` trước và sau.

<!-- MVP-13:BEGIN -->
## Manual cases (MVP-13)

Chi tiết: [manual_cases.md](manual_cases.md). Nhãn ghi trước khi tiêm: `eval/manual/cases.yaml`.

- Case chaos có output thật: **5/5**; AC@1 4/5, trong top-5 BARO 4/5, fault đúng 3/5, bỏ sót 0.
- Median: phát hiện 102 s (n=5), chẩn đoán 13 s (n=5), chi phí 0.001 USD (n=5).
- Case an toàn bị chặn đúng: **2/2**.
<!-- MVP-13:END -->

<!-- bench:start -->
## Benchmark RCAEval (số Train / Dev là số phát triển, chưa phải số Test)

Sinh bởi `eval/bench/run_bench.py`. AC@k kèm CI 95% bootstrap. Mốc t_A = alert_time (= inject_time).
Chấm theo `benchmark/scoring.py` của RCAEval 1.12.0. Dòng `test` chỉ xuất hiện sau lần chạy Test chính duy nhất (~10/12).
Tham số baseline: mặc định, chưa fit (fit Train / chọn Dev dời W3, cần Hiếu đồng ý).
`baro` = bản của nhóm, chỉ giữ 1 indicator mỗi service nên thiệt ở mức service+fault; `baro-rcaeval` = BARO của RCAEval 1.12.0, dữ liệu chuẩn bị theo `main.py`; `mmbaro` trên RE1 (không có log, trace) = chỉ metrics.
Cột `lỗi` > 0: case lỗi kỹ thuật tính là trượt — xem file predictions trước khi dùng số.

| Split | Phương thức | Bộ | n | lỗi | AC@1 service | AC@3 service | Avg@5 service | AC@1 service+fault | Avg@5 service+fault | git |
|---|---|---|---|---|---|---|---|---|---|---|
| train | agent | re1-ob | 125 | 0 | 0.736 [0.66, 0.81] | 0.888 [0.83, 0.94] | 0.856 | 0.440 [0.35, 0.53] | 0.440 | 1d1abb9a |
| train | agent | re2-ss | 90 | 0 | 0.933 [0.88, 0.98] | 0.989 [0.97, 1.00] | 0.976 | 0.489 [0.39, 0.59] | 0.489 | 1d1abb9a |
| train | agent | gộp | 215 | 0 | 0.819 [0.77, 0.87] | 0.930 [0.89, 0.96] | 0.906 | 0.460 [0.39, 0.53] | 0.460 | 1d1abb9a |
| train | baro | re1-ob | 125 | 0 | 0.536 [0.45, 0.62] | 0.840 [0.78, 0.90] | 0.797 | 0.480 [0.39, 0.57] | 0.669 | 278a9d1 |
| train | baro | re2-ss | 90 | 0 | 0.833 [0.76, 0.91] | 0.978 [0.94, 1.00] | 0.947 | 0.511 [0.41, 0.61] | 0.582 | 278a9d1 |
| train | baro | gộp | 215 | 0 | 0.660 [0.60, 0.72] | 0.898 [0.86, 0.93] | 0.860 | 0.493 [0.43, 0.56] | 0.633 | 278a9d1 |
| train | baro-rcaeval | re1-ob | 125 | 0 | 0.736 [0.66, 0.81] | 0.928 [0.88, 0.97] | 0.896 | 0.624 [0.54, 0.70] | 0.792 | 278a9d1 |
| train | baro-rcaeval | re2-ss | 90 | 0 | 0.067 [0.02, 0.12] | 0.956 [0.91, 0.99] | 0.764 | 0.067 [0.02, 0.12] | 0.496 | 278a9d1 |
| train | baro-rcaeval | gộp | 215 | 0 | 0.456 [0.39, 0.52] | 0.940 [0.91, 0.97] | 0.841 | 0.391 [0.33, 0.46] | 0.668 | 278a9d1 |
| train | mmbaro | re1-ob | 125 | 0 | 0.712 [0.63, 0.79] | 0.928 [0.88, 0.97] | 0.888 | 0.576 [0.49, 0.66] | 0.779 | 278a9d1 |
| train | mmbaro | re2-ss | 90 | 0 | 0.067 [0.02, 0.12] | 0.956 [0.91, 0.99] | 0.762 | 0.067 [0.02, 0.12] | 0.489 | 278a9d1 |
| train | mmbaro | gộp | 215 | 0 | 0.442 [0.38, 0.51] | 0.940 [0.91, 0.97] | 0.835 | 0.363 [0.30, 0.43] | 0.658 | 278a9d1 |
| dev | agent | re2-ob | 30 | 0 | 1.000 [1.00, 1.00] | 1.000 [1.00, 1.00] | 1.000 | 0.733 [0.57, 0.87] | 0.733 | 1d1abb9-dirty |
| dev | baro | re2-ob | 30 | 0 | 0.867 [0.73, 0.97] | 0.967 [0.90, 1.00] | 0.960 | 0.533 [0.37, 0.70] | 0.600 | 278a9d1 |
| dev | baro-rcaeval | re2-ob | 30 | 0 | 0.133 [0.03, 0.27] | 0.867 [0.73, 0.97] | 0.760 | 0.100 [0.00, 0.23] | 0.393 | 278a9d1 |
| dev | mmbaro | re2-ob | 30 | 0 | 0.133 [0.03, 0.27] | 0.867 [0.73, 0.97] | 0.740 | 0.100 [0.00, 0.23] | 0.353 | 278a9d1 |

### Agent: chất lượng output

Cột `hợp lệ` (có ranking, không timeout / lỗi) khác cột `covered` của bảng trên. p = McNemar exact AC@1 service so với baseline cùng split (trong ngoặc: Holm); `—` = chưa có lần chạy baseline đủ split hoặc baseline có case lỗi kỹ thuật (xem `vs_rejected` trong summary). Holm nhân theo số baseline so được (≤ 3).

| Split | n | hợp lệ | grounding | path hợp lệ | cost p50 / p90 / tổng (USD) | thời gian p50 / p90 (s) | p vs baro (Holm) | p vs baro-rcaeval (Holm) | p vs mmbaro (Holm) | git |
|---|---|---|---|---|---|---|---|---|---|---|
| train | 215 | 212/215 | 1.000 | 0.736 | 0.001 / 0.001 / 0.165 | 9.145 / 11.801 | 0.000 (0.000) | 0.000 (0.000) | 0.000 (0.000) | 1d1abb9a |
| dev | 30 | 30/30 | 1.000 | 1.000 | 0.001 / 0.001 / 0.030 | 13.395 / 16.465 | 0.125 (0.125) | 0.000 (0.000) | 0.000 (0.000) | 1d1abb9-dirty |
<!-- bench:end -->

### Đọc số agent trên Dev (G3-17, viết tay)

Lượt chạy duy nhất trên Dev, 24/11, `gpt-6-luna`, code `b45b47f`, 1 lần / case, không chỉnh prompt / config trước hay sau.
0 case lỗi kỹ thuật, 0 timeout. Chạy không có key Langfuse (không có trace; text thô của LLM không được lưu).

- **CP1: đạt** (29/30 output hợp lệ, cần ≥ 24). Case không hợp lệ: `re2-ob-0061`, agent trả `ranking` rỗng
  (`insufficient_sources`), không phải lỗi kỹ thuật; tính là trượt.
- **"Hợp lệ" không có nghĩa là có kết luận:** agent kết luận 20/30, **uncertain 10/30** (33%).
- **AC@1 service 0.967 tính cả hạng 1 của case uncertain.** 20/20 case có kết luận đúng service; 9 case uncertain còn lại
  đúng nhờ `ranking`, trong đó 8 case hạng 1 trùng BARO top-1. Nếu tính uncertain là sai (cách chấm live,
  `eval/mvp_metrics.md`) thì AC@1 = 20/30 = **0.667**.
- **So với `baro` (26/30):** agent đổi hạng 1 so với BARO ở 4 case, cả 4 đều đúng (1 trong 4 là uncertain: `re2-ob-0043`); thua 1 case (0061). p = 0.375:
  30 case **không đủ để kết luận agent hơn `baro`**. p rất nhỏ với `baro-rcaeval` / `mmbaro` (hiện 0.000 do làm tròn)
  chủ yếu vì hai baseline này chỉ đạt 0.133 trên RE2-OB.
- **Loại lỗi là điểm yếu:** AC@1 service + fault 0.300 (9/30), thấp hơn `baro` (0.533). Trong 20 kết luận đúng
  9 loại lỗi; agent chỉ dùng hai loại (`mem` 13, `delay` 6, 1 không có), trong khi Dev có 6 loại × 5 case.
- Path hợp lệ 0.724: mọi case có kết luận đều có đường lan truyền, cả 8 case trượt đều là uncertain (path rỗng).
- Dev là số phát triển: không dùng làm số báo cáo cuối; mọi chỉnh sau này phải chạy lại bộ này và so với lượt này.

<!-- MVP-19:BEGIN -->
## MVP live benchmark — đợt `b1` (dev)

> Sinh bởi `eval/live/measure.py`. Định nghĩa: `eval/mvp_metrics.md`, ngưỡng: `eval/thresholds.yaml`. Kết luận: **FAIL** (n = 14, loại 0, tối thiểu 14).

- Môi trường: backend `docker.io/library/aiops-backend:bench-64f4d45`, model `gpt-6-luna`, RAM host tối thiểu 2879 MB, load1 tối đa 1.74.
- Mục đích đợt: `dev`. Đợt `dev` được dùng để tune, không dùng làm số báo cáo cuối.

| Metric | Ngưỡng | Kết quả | |
|---|---|---|---|
| `detection.one_incident_rate` | >= 0.8 | 0.786 | FAIL |
| `detection.miss_rate` | <= 0.1 | 0.0 | PASS |
| `detection.fp_per_8h` | <= 1 | – | MISSING |
| `latency.detection_median_s` | <= 120 | 95.0 | PASS |
| `latency.diagnosis_median_s` | <= 120 | 25.1 | PASS |
| `latency.diagnosis_max_s` | <= 180 | 37.7 | PASS |
| `rca.valid_rate` | >= 1.0 | 1.0 | PASS |
| `rca.uncertain_rate` | <= 0.3 | 0.071 | PASS |
| `rca.ac1_service` | >= 0.6 | 0.5 | FAIL |
| `rca.ac1_service_fault` | >= 0.5 | 0.429 | FAIL |
| `baro.ac3_service` | >= 0.8 | 0.857 | PASS |
| `rca.ac1_minus_baro_ac1` | >= 0.0 | 0.143 | PASS |
| `rca.grounding_rate` | >= 0.95 | 1.0 | PASS |
| `cost.median_usd` | <= 0.1 | 0.0011 | PASS |
| `cost.max_usd` | <= 1.0 | 0.0016 | PASS |

Báo thêm (không có ngưỡng): `rca.ac1_service_ci95` = [0.214, 0.786], `rca.ac1_service_lenient` = 0.786, `rca.ac1_service_confident_only` = 0.538, `latency.diagnosis_p90_s` = 37.5, `latency.inject_to_rca_median_s` = 119.8, `proposal.rate` = 0.615, `proposal.statuses` = {'draft': 8}

| Case | Kịch bản | Nhãn | #inc | Phát hiện (s) | Chẩn đoán (s) | Kết luận | BARO top-3 | Đúng | Đúng+fault | $ | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c01 | checkout-payment-partition | checkoutservice/loss | 1 | 169.9 | 25.1 | paymentservice/loss | paymentservice, checkoutservice, frontend | ✗ | ✗ | 0.0012 |  |
| c02 | payment-memory-leak | paymentservice/mem | 2 | 142.8 | 25.1 | paymentservice/mem | paymentservice, checkoutservice, productcatalogservice | ✓ | ✓ | 0.0011 |  |
| c03 | productcatalog-delay | productcatalogservice/delay | 1 | 73.5 | 37.3 | productcatalogservice/delay | productcatalogservice, checkoutservice, recommendationservice | ✓ | ✓ | 0.0016 |  |
| c04 | payment-memory-leak | paymentservice/mem | 1 | 171.5 | 23.3 | paymentservice/mem | checkoutservice, paymentservice, shippingservice | ✓ | ✓ | 0.0009 |  |
| c05 | checkout-payment-partition | checkoutservice/loss | 1 | 177.2 | 25.8 | paymentservice/mem | paymentservice, checkoutservice, frontend | ✗ | ✗ | 0.0011 |  |
| c06 | cart-pod-kill | cartservice/pod_failure | 1 | 86.6 | 29.1 | checkoutservice/pod_failure | checkoutservice, cartservice, frontend | ✗ | ✗ | 0.0012 |  |
| c07 | currency-cpu-stress | currencyservice/cpu | 1 | 94.5 | 24.1 | currencyservice/cpu | checkoutservice, currencyservice, frontend | ✓ | ✓ | 0.001 |  |
| c08 | recommendation-pod-failure | recommendationservice/pod_failure | 3 | 33.8 | 37.7 | paymentservice/mem | recommendationservice, paymentservice, checkoutservice | ✗ | ✗ | 0.0015 |  |
| c09 | currency-cpu-stress | currencyservice/cpu | 1 | 95.5 | 25.6 | currencyservice/cpu | currencyservice, frontend, checkoutservice | ✓ | ✓ | 0.0011 |  |
| c10 | recommendation-pod-failure | recommendationservice/pod_failure | 1 | 19.7 | 22.8 | recommendationservice/pod_failure | recommendationservice, adservice, productcatalogservice | ✓ | ✓ | 0.0009 |  |
| c11 | redis-network-loss | redis-cart/loss | 1 | 85.2 | 23.0 | cartservice/delay | cartservice, checkoutservice, frontend | ✗ | ✗ | 0.001 |  |
| c12 | cart-pod-kill | cartservice/pod_failure | 2 | 99.4 | 24.1 | cartservice/cpu | checkoutservice, cartservice, frontend | ✓ | ✗ | 0.001 |  |
| c13 | redis-network-loss | redis-cart/loss | 1 | 98.5 | 23.6 | cartservice/delay | cartservice, checkoutservice, frontend | ✗ | ✗ | 0.0011 |  |
| c14 | productcatalog-delay | productcatalogservice/delay | 1 | 82.7 | 27.9 | uncertain (insufficient_sources) | checkoutservice, frontend, productcatalogservice | ✗ | ✗ | 0.0012 |  |

| Kịch bản | n | AC@1 | AC@1+fault | BARO AC@3 | uncertain |
|---|---|---|---|---|---|
| cart-pod-kill | 2 | 0.5 | 0.0 | 1.0 | 0.0 |
| checkout-payment-partition | 2 | 0.0 | 0.0 | 1.0 | 0.0 |
| currency-cpu-stress | 2 | 1.0 | 1.0 | 1.0 | 0.0 |
| payment-memory-leak | 2 | 1.0 | 1.0 | 1.0 | 0.0 |
| productcatalog-delay | 2 | 0.5 | 0.5 | 1.0 | 0.5 |
| recommendation-pod-failure | 2 | 0.5 | 0.5 | 1.0 | 0.0 |
| redis-network-loss | 2 | 0.0 | 0.0 | 0.0 | 0.0 |

Chia chặng phát hiện (median, giây). `startsAt` đã gồm `for:` của rule; cột Phát hiện ở bảng trên = tiêm → `startsAt` (`opened_at` lấy từ `startsAt`), chưa gồm chặng Alertmanager.

| Kịch bản | n | Tiêm → startsAt | startsAt → nhận | Nhận → mở | Tiêm → mở | > 120 s | Alert mở incident |
|---|---|---|---|---|---|---|---|
| cart-pod-kill | 2 | 93.0 | 10.0 | 0.0 | 103.0 | 0 | FrontendHTTP5xxRateHigh (frontend), ServiceLatencyP99High (frontend) |
| checkout-payment-partition | 2 | 173.6 | 10.0 | 0.0 | 183.6 | 2 | ServiceLatencyP99High (checkoutservice) |
| currency-cpu-stress | 2 | 95.0 | 10.0 | 0.0 | 105.0 | 0 | ContainerCPUThrottled (currencyservice) |
| payment-memory-leak | 2 | 157.2 | 10.0 | 0.0 | 167.2 | 2 | ContainerOOMKilled (paymentservice), PodRestarting (paymentservice) |
| productcatalog-delay | 2 | 78.1 | 10.0 | 0.0 | 88.1 | 0 | ServiceLatencyP99High (frontend) |
| recommendation-pod-failure | 2 | 26.8 | 10.0 | 0.0 | 36.8 | 0 | ContainerMemoryNearLimit (paymentservice), PodRestarting (recommendationservice) |
| redis-network-loss | 2 | 91.8 | 10.0 | 0.0 | 101.8 | 0 | ServiceLatencyP99High (checkoutservice), ServiceLatencyP99High (frontend) |
| **gộp** | 14 | 95.0 | 10.0 | 0.0 | 105.0 | 4 |  |

Can thiệp môi trường (`env_resets`): 1 lần rollout restart trước khi tiêm.
- c09: `paymentservice` dùng 85% memory limit
<!-- MVP-19:END -->

### Đọc số b1 (G3-06, viết tay)

Chi tiết, findings F1–F8 và dữ liệu: [eval/live/runs/b1/findings.md](../live/runs/b1/findings.md).

- **Đợt dev, n = 14, dùng để tune; không phải số báo cáo.** Kết luận FAIL: 3/15 ngưỡng không đạt (đúng 1 incident 0.786,
  AC@1 service 0.50, AC@1 service + fault 0.429). CI 95% của AC@1 là 0.21–0.79, quá rộng để so hai bản code.
- **`fp_per_8h` MISSING:** quiet 8 giờ bắt đầu 12:03 UTC 18/11, bị ngắt do VM khởi động lại lúc 14:39 UTC. Chưa chạy lại.
- **"Phát hiện" chưa gồm chặng Alertmanager:** tính từ lúc tiêm tới `startsAt` của alert; 4/14 case > 120 s.
  Cộng chặng Alertmanager (`startsAt` → nhận, median 10 s) thì tiêm → mở incident median 105 s; phần chậm nằm ở chặng
  tiêm → `startsAt` (lỗi biểu hiện ra, scrape, `for:` của rule), không ở Alertmanager hay backend. 10 s khớp `group_wait: 10s` của Alertmanager.
  c08 mở incident vì alert RAM payment ở nền (`ContainerMemoryNearLimit`, F3) nên không đo được lúc phát hiện sự cố được tiêm;
  số 33,8 s của c08 và median `recommendation-pod-failure` không đại diện cho kịch bản.
- **AC@1 chấm nới 0.786** (redis → cart, partition → payment) chỉ để tham khảo.
- **Can thiệp trong đợt:** reboot VM ~05:00 UTC để tăng RAM (mọi pod restart); image build tay; lần thử c01 đầu tiên lỗi;
  áp dụng RBAC MVP-25 ~06:51 giữa đợt (c02 lỗi 502 rồi chạy lại); rollout restart paymentservice 10:01 UTC (RAM 85% limit); c09 lần đầu
  bị loại vì môi trường bẩn, chấm lần chạy lại.
- **Code đã đổi sau b1:** G3-01, G3-02, G3-03, G3-05 đã merge. Regress offline trên chính 14 case này (Hiếu chạy 18/11,
  3 lần mỗi phía, LLM thật): AC@1 trung bình 0.548 (trước G3-02) → 0.619 (sau G3-02) → 0.667 (G3-05), nhưng c06 giảm từ
  3/3 xuống 1/3 ở G3-05. Bản đầu của G3-05 chỉ đạt 0.548; bản merge được sửa dựa trên chính 14 case này nên 0.667 lạc quan. Đây là số trên tập đã tune, không thay số b1 và không phải số báo cáo.
- **Còn lại:** đợt b2 (purpose `report`) và quiet 8 giờ, tạm hoãn.

<!-- G4-07:BEGIN -->
## RAG: truy hồi thẻ sự cố Train (G4-07, chỉ Train)

> Sinh bởi `eval/bench/rag_train_loo.py` trên `knowledge/train_incidents/cards.jsonl` (215 thẻ, `scripts/build_train_cards.py`).
> Leave-one-out: truy vấn = phần dấu hiệu của một thẻ (không có mục Kết luận), tìm trong các thẻ còn lại theo cosine.
> Thẻ cũng chỉ được nhúng phần dấu hiệu (`card_embed_text`, đúng như kho lưu). Không dùng Dev / Test. Đây là số kiểm
> tra kho tri thức, không phải số chẩn đoán. k = 3, ngày 26/11.

| Embedding | Chế độ | n | fault@1 | fault@3 | vote@3 | Đoán lớp lớn nhất |
|---|---|---|---|---|---|---|
| `text-embedding-3-small` | LOO | 215 | **0.786** | **0.884** | 0.726 | 0.186 |
| `text-embedding-3-small` | bỏ thẻ cùng service | 215 | **0.614** | **0.819** | 0.600 | 0.186 |
| `hash-1536` (từ vựng) | LOO | 215 | 0.744 | 0.847 | 0.702 | 0.186 |
| `hash-1536` (từ vựng) | bỏ thẻ cùng service | 215 | 0.600 | 0.781 | 0.553 | 0.186 |

`text-embedding-3-small`, bỏ thẻ cùng service, theo bộ và loại lỗi:

| Nhóm | n | fault@1 | fault@3 |
|---|---|---|---|
| re1-ob | 125 | 0.744 | 0.904 |
| re2-ss | 90 | 0.433 | 0.700 |
| cpu | 40 | 0.600 | 0.800 |
| delay | 40 | 0.575 | 0.925 |
| disk | 40 | 0.675 | 0.850 |
| loss | 40 | 0.600 | 0.725 |
| mem | 40 | 0.750 | 0.950 |
| socket | 15 | 0.267 | 0.400 |

Cách đọc:
- **"Bỏ thẻ cùng service" là số nên dùng**: RE1-OB có 5 lần lặp mỗi (service, loại lỗi), nên LOO thường lạc quan.
  Kể cả vậy, loại lỗi đúng ở thẻ gần nhất 0.614 so với đoán mò 0.186 (agent G3-17 trên Dev: 0.300).
- **Chỉ nhúng phần dấu hiệu là bắt buộc.** Bản đầu nhúng cả thẻ (tiêu đề + kết luận có tên loại lỗi): với embedding
  thật, fault@1 LOO chỉ 0.260 và `delay` / `loss` / `mem` / `socket` bằng 0 (mọi truy vấn có dòng "CPU: …" bị kéo về
  thẻ có chữ CPU trong tiêu đề).
- `socket` (15 case) gần như không tách được; RE2-SS khó hơn RE1-OB. `disk` trên RE2-SS hiện ra bằng CPU tăng mạnh, disk
  I/O bình thường: agent không nên dùng "disk I/O bình thường" để loại `disk`.
- Cho G4-08: truy vấn lúc chẩn đoán phải sinh bằng **cùng hàm mô tả** với thẻ (`deviations` / `describe`); truy vấn gõ
  tay khác định dạng ("memory tăng rất mạnh, latency tăng") trả về thẻ `cpu`. Nên tìm riêng runbook và thẻ Train.
- Chi phí: nhúng 215 thẻ 33.587 token = 0,00067 USD (một lần, init container); mỗi truy vấn < 0,000001 USD.
<!-- G4-07:END -->

<!-- G4-11:BEGIN -->
## G4-11: AC@1 service + fault của investigator single (viết tay, 30/11)

**Kết quả Dev (lượt duy nhất sau khi sửa):** AC@1 service + fault **0.733** [0.57, 0.87], đạt tiêu chí ≥ 0.533
(bằng `baro`); AC@1 service 1.000 và grounding 1.000, không giảm. Lượt `dev-agent-20261130T050557`, `gpt-6-luna`,
1 lần / case, 0,030 USD. Git ghi `1d1abb9-dirty` vì lúc chạy, patch `fault_hint.py` chưa commit. Theo người chạy,
cây làm việc khi đó chỉ khác `1d1abb9` ở `src/evidence/fault_hint.py` và `tests/test_evidence/test_fault_hint.py`
(không đổi prompt hay `collect.py`); patch được commit nguyên văn thành `adf4ece` sau lượt chạy, không sửa thêm
(`git diff --stat 1d1abb9 adf4ece` chỉ chạm hai file đó).

Dev đã được dùng hai lần trong G4-11: đáp án của lượt G3-17 (24/11) để phân tích nguyên nhân lỗi (định hướng sửa,
không chọn tham số), và lượt này để lấy số cuối. Không chạy Dev nào khác.

| Dev RE2-OB (30 case) | G3-17 `b45b47f` (24/11) | G4-11 `adf4ece` (30/11) |
|---|---|---|
| AC@1 service + fault | 0.300 [0.13, 0.47] | **0.733** [0.57, 0.87] |
| AC@1 service | 0.967 | 1.000 |
| Output hợp lệ / uncertain | 29/30 / 10 | 30/30 / 0 |
| Grounding / path hợp lệ | 1.000 / 0.724 | 1.000 / 1.000 |
| Chi phí tổng, thời gian p50 | 0,028 USD, 22,0 s | 0,030 USD, 13,4 s |
| McNemar AC@1 service vs `baro` | p = 0.375 | p = 0.125 (agent hơn 4 case, thua 0) |

Đúng loại lỗi theo từng loại (5 case mỗi loại), G3-17 → G4-11: cpu 0 → 5, delay 3 → 5, disk 0 → 2, loss 1 → 2,
**mem 5 → 3**, socket 0 → 5. `mem` giảm vì G3-17 đoán `mem` cho 13/30 case (trúng hết mem thật nhờ đoán thừa); gợi ý
mới tách mem khỏi cpu chặt hơn. RAG không đóng góp: 0 case có trích dẫn (G4-08 chưa nối vào investigator).

### Nguyên nhân và cách sửa

- **Phân tích 21 case Dev sai của G3-17** (`eval/bench/fault_analysis.py`, trên đúng sổ evidence LLM đã thấy, chỉ để
  hiểu lỗi, không để chọn tham số): 6 thiếu tín hiệu trong evidence, 4 tín hiệu không phân biệt được, 10 uncertain,
  1 output không hợp lệ. Mọi case chỉ có `error_ratio, latency, memory, request_rate` trong evidence.
- **Nguyên nhân chính:** ở replay, `cpu`, `diskio`, `socket`, `workload` giữ tên gốc của RCAEval, còn
  `collect._series_evidence` chỉ nhận tên tín hiệu live, nên ba loại lỗi cpu / disk / socket không bao giờ có bằng chứng.
- **Sửa tầng tất định trước:** đưa tín hiệu replay vào evidence, đánh dấu bằng `level()` như thẻ Train (`diskio` nền 0
  chỉ đánh dấu khi ≥ 1e5); thêm dòng gợi ý loại lỗi thống kê `src/evidence/fault_hint.py` cho mỗi nghi phạm, mốc =
  `alert_time` như thẻ Train; prompt thêm taxonomy chung và "theo gợi ý trừ khi có bằng chứng tự thân khác loại".
- **Tham số chỉ dùng Train.**
  - Trước debate (`456ab94`): fit lưới trên RE2-SS (`eval/bench/fit_fault_hint.py`), gợi ý đúng loại ở service gốc
    52/90 RE2-SS, 86/125 RE1-OB (argmax: 46/90, 78/125).
  - Debate tự động (một agent sửa, một agent phản biện chỉ đọc), chấm bằng proxy tất định trên cả 215 case Train
    (BARO top-1 cho service + gợi ý cho loại lỗi, kèm toàn bộ pytest). Thay đổi (`adf4ece`): bỏ điều kiện
    disk / socket ≥ cpu (stress đĩa / socket kéo CPU ×10–×380), `disk_min` 1.0, `socket_min` 0.8, luật "latency
    tăng ≥ ×5 và trội CPU / RAM → delay" chỉ bật ở replay. Proxy service + fault của **phần tất định** 0.451 → 0.553
    (số proxy, không phải lượt agent có LLM), không case nào từ đúng thành sai.

### Lượt agent trên Train (chỉ đáp án Train)

| Lượt | Code | service | service + fault | uncertain | chi phí |
|---|---|---|---|---|---|
| `train-agent-20261126T111912` | `1962e7a` | 0.819 | 0.451 | 46 | 0,168 USD |
| `train-agent-20261126T133333` | `1d1abb9` | 0.819 | 0.460 (RE1-OB 0.440, RE2-SS 0.489) | 59 | 0,165 USD |

Cả hai chưa đạt mốc `baro` Train (0.493) và chạy trước patch debate (chưa có lượt Train agent sau `adf4ece`).
Ở lượt 2, LLM theo gợi ý 150/151 case đúng service: điểm loại lỗi của agent thực chất là điểm của luật. Phần
thiếu chủ yếu do bỏ kết luận ở RE1-OB (chỉ có metrics, quy tắc cần ≥ 2 nguồn): cho case uncertain lấy hạng 1 + gợi
ý thì đạt 0.544 (mô phỏng không gọi LLM). Dev / Test là RE2-OB có trace và log nên không gặp vấn đề này.

### Giới hạn

- 30 case, mỗi loại lỗi 5: CI rộng; số Test (60 case RE2-OB, ~10/12) có thể thấp hơn.
- Ngưỡng được quét trên cả 215 case Train, nhưng tín hiệu disk I/O / socket chỉ có ở RE2-SS, nên ngưỡng disk /
  socket thực chất dựa trên 15 case mỗi loại; vùng ổn định của `socket_min` hẹp (0.75–0.85).
- Luật latency trội và tín hiệu disk / socket chỉ có ở replay: live (đợt W4) không hưởng phần này.
- Tập generalization (RE2-TT, RE3-OB) chưa đo; ngưỡng fit trên Sock Shop có thể không đúng với TrainTicket.
- Luật latency trội có thể gợi ý nhầm `delay` cho lỗi CPU ở service có nền CPU cao (ρ₀ ≥ 0.7); Train không có case
  như vậy (mọi lỗi cpu ở service gốc tăng CPU ≥ ×8).
<!-- G4-11:END -->
