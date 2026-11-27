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
