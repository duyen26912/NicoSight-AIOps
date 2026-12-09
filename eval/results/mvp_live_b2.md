## MVP live benchmark — đợt `b2` (report)

> Sinh bởi `eval/live/measure.py`. Định nghĩa: `eval/mvp_metrics.md`, ngưỡng: `eval/thresholds.yaml`. Kết luận: **PASS** (n = 14, loại 0, tối thiểu 14).

- Môi trường: backend `ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:v2.14.0`, model `gpt-6-luna`, RAM host tối thiểu 5883 MB, load1 tối đa 1.95.
- Mục đích đợt: `report`. Đợt `dev` được dùng để tune, không dùng làm số báo cáo cuối.

| Metric | Ngưỡng | Kết quả | |
|---|---|---|---|
| `detection.one_incident_rate` | >= 0.8 | 0.929 | PASS |
| `detection.miss_rate` | <= 0.1 | 0.0 | PASS |
| `detection.fp_per_8h` | <= 1 | 0.0 | PASS |
| `latency.detection_median_s` | <= 120 | 98.0 | PASS |
| `latency.diagnosis_median_s` | <= 120 | 47.2 | PASS |
| `latency.diagnosis_max_s` | <= 180 | 85.9 | PASS |
| `rca.valid_rate` | >= 1.0 | 1.0 | PASS |
| `rca.uncertain_rate` | <= 0.3 | 0.0 | PASS |
| `rca.ac1_service` | >= 0.6 | 0.643 | PASS |
| `rca.ac1_service_fault` | >= 0.5 | 0.5 | PASS |
| `baro.ac3_service` | >= 0.8 | 0.857 | PASS |
| `rca.ac1_minus_baro_ac1` | >= 0.0 | 0.214 | PASS |
| `rca.grounding_rate` | >= 0.95 | 1.0 | PASS |
| `cost.median_usd` | <= 0.1 | 0.0027 | PASS |
| `cost.max_usd` | <= 1.0 | 0.0059 | PASS |

Báo thêm (không có ngưỡng): `rca.ac1_service_ci95` = [0.429, 0.857], `rca.ac1_service_lenient` = 0.929, `rca.ac1_service_confident_only` = 0.643, `latency.diagnosis_p90_s` = 77.1, `latency.inject_to_rca_median_s` = 154.8, `proposal.rate` = 0.571, `proposal.statuses` = {'draft': 8}, `action.appropriate_network` = 0.833, `action.appropriate_in_process` = 0.875, `action.no_action_rate` = 0.429, `changes.seen_rate` = 0.0, `changes.cited_rate` = 0.0

| Case | Kịch bản | Nhãn | #inc | Phát hiện (s) | Chẩn đoán (s) | Kết luận | BARO top-3 | Đúng | Đúng+fault | $ | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c01 | recommendation-pod-failure | recommendationservice/pod_failure | 1 | 25.3 | 39.6 | recommendationservice/pod_failure | recommendationservice, redis-cart, frontend | ✓ | ✓ | 0.0026 |  |
| c02 | productcatalog-delay | productcatalogservice/delay | 1 | 87.7 | 68.3 | productcatalogservice/loss | frontend, productcatalogservice, recommendationservice | ✓ | ✗ | 0.0046 |  |
| c03 | currency-cpu-stress | currencyservice/cpu | 2 | 92.4 | 25.0 | currencyservice/cpu | checkoutservice, currencyservice, frontend | ✓ | ✓ | 0.0013 |  |
| c04 | cart-pod-kill | cartservice/pod_failure | 1 | 108.8 | 85.9 | cartservice/cpu | cartservice, checkoutservice, redis-cart | ✓ | ✗ | 0.0059 |  |
| c05 | payment-memory-leak | paymentservice/mem | 1 | 201.8 | 25.8 | paymentservice/mem | paymentservice, recommendationservice, emailservice | ✓ | ✓ | 0.0013 |  |
| c06 | recommendation-pod-failure | recommendationservice/pod_failure | 1 | 31.7 | 52.3 | recommendationservice/pod_failure | recommendationservice, loadgenerator, redis-cart | ✓ | ✓ | 0.0032 |  |
| c07 | redis-network-loss | redis-cart/loss | 1 | 107.9 | 63.1 | cartservice/cpu | cartservice, frontend, checkoutservice | ✗ | ✗ | 0.004 |  |
| c08 | checkout-payment-partition | checkoutservice/loss | 1 | 178.3 | 45.4 | paymentservice/delay | checkoutservice, paymentservice, frontend | ✗ | ✗ | 0.0027 |  |
| c09 | productcatalog-delay | productcatalogservice/delay | 1 | 82.7 | 32.7 | productcatalogservice/delay | frontend, productcatalogservice, recommendationservice | ✓ | ✓ | 0.002 |  |
| c10 | payment-memory-leak | paymentservice/mem | 1 | 206.2 | 27.1 | paymentservice/mem | paymentservice, emailservice, redis-cart | ✓ | ✓ | 0.0013 |  |
| c11 | checkout-payment-partition | checkoutservice/loss | 1 | 161.7 | 66.9 | paymentservice/delay | paymentservice, frontend, checkoutservice | ✗ | ✗ | 0.004 |  |
| c12 | cart-pod-kill | cartservice/pod_failure | 1 | 96.5 | 57.0 | checkoutservice/delay | checkoutservice, frontend, cartservice | ✗ | ✗ | 0.0034 |  |
| c13 | currency-cpu-stress | currencyservice/cpu | 1 | 99.6 | 26.1 | currencyservice/cpu | checkoutservice, currencyservice, frontend | ✓ | ✓ | 0.0013 |  |
| c14 | redis-network-loss | redis-cart/loss | 1 | 83.6 | 49.0 | cartservice/delay | checkoutservice, cartservice, frontend | ✗ | ✗ | 0.0027 |  |

| Kịch bản | n | AC@1 | AC@1+fault | BARO AC@3 | uncertain |
|---|---|---|---|---|---|
| cart-pod-kill | 2 | 0.5 | 0.0 | 1.0 | 0.0 |
| checkout-payment-partition | 2 | 0.0 | 0.0 | 1.0 | 0.0 |
| currency-cpu-stress | 2 | 1.0 | 1.0 | 1.0 | 0.0 |
| payment-memory-leak | 2 | 1.0 | 1.0 | 1.0 | 0.0 |
| productcatalog-delay | 2 | 1.0 | 0.5 | 1.0 | 0.0 |
| recommendation-pod-failure | 2 | 1.0 | 1.0 | 1.0 | 0.0 |
| redis-network-loss | 2 | 0.0 | 0.0 | 0.0 | 0.0 |

Chia chặng phát hiện (median, giây). `startsAt` đã gồm `for:` của rule; cột Phát hiện ở bảng trên = tiêm → `startsAt` (`opened_at` lấy từ `startsAt`), chưa gồm chặng Alertmanager.

| Kịch bản | n | Tiêm → startsAt | startsAt → nhận | Nhận → mở | Tiêm → mở | > 120 s | Alert mở incident |
|---|---|---|---|---|---|---|---|
| cart-pod-kill | 2 | 102.7 | 0.0 | 0.0 | 102.7 | 0 | FrontendHTTP5xxRateHigh (frontend) |
| checkout-payment-partition | 2 | 170.0 | 0.0 | 0.0 | 170.0 | 2 | ServiceErrorRateHigh (checkoutservice), ServiceLatencyP99High (checkoutservice) |
| currency-cpu-stress | 2 | 96.0 | 0.0 | 0.0 | 96.0 | 0 | ContainerCPUThrottled (currencyservice) |
| payment-memory-leak | 2 | 204.0 | 0.0 | 0.0 | 204.0 | 2 | ContainerMemoryNearLimit (paymentservice) |
| productcatalog-delay | 2 | 85.2 | 0.0 | 0.0 | 85.2 | 0 | ServiceLatencyP99High (frontend), ServiceLatencyP99High (recommendationservice) |
| recommendation-pod-failure | 2 | 28.5 | 0.0 | 0.0 | 28.5 | 0 | PodRestarting (recommendationservice) |
| redis-network-loss | 2 | 95.8 | 0.0 | 0.0 | 95.8 | 0 | ServiceLatencyP99High (frontend) |
| **gộp** | 14 | 98.0 | 0.0 | 0.0 | 98.0 | 4 |  |

`received_at` đã bị ghi đè khi Alertmanager gửi lại ở 14 case: mốc nhận lấy theo timeline.

Can thiệp môi trường (`env_resets`): 0 lần rollout restart trước khi tiêm.

Chờ trước khi tiêm (`settle_s`): median 361.8 s, tối đa 723.1 s.
