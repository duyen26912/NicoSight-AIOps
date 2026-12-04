## MVP live benchmark — đợt `bd2` (report)

> Sinh bởi `eval/live/measure.py`. Định nghĩa: `eval/mvp_metrics.md`, ngưỡng: `eval/thresholds.yaml`. Kết luận: **INSUFFICIENT** (n = 3, loại 0, tối thiểu 14).

- Môi trường: backend `ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:sha-5bcb799b3d6226de1d7cd956b0947eaab4b2f219, ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:sha-b7bcc91f0d699a08a7c13b8fda2495d79fba8cbb`, model `gpt-6-luna`, RAM host tối thiểu 2389 MB, load1 tối đa 1.25.
- Mục đích đợt: `report`. Đợt `dev` được dùng để tune, không dùng làm số báo cáo cuối.

| Metric | Ngưỡng | Kết quả | |
|---|---|---|---|
| `detection.one_incident_rate` | >= 0.8 | 0.333 | FAIL |
| `detection.miss_rate` | <= 0.1 | 0.0 | PASS |
| `detection.fp_per_8h` | <= 1 | – | MISSING |
| `latency.detection_median_s` | <= 120 | 86.3 | PASS |
| `latency.diagnosis_median_s` | <= 120 | 40.4 | PASS |
| `latency.diagnosis_max_s` | <= 180 | 92.8 | PASS |
| `rca.valid_rate` | >= 1.0 | 1.0 | PASS |
| `rca.uncertain_rate` | <= 0.3 | 0.0 | PASS |
| `rca.ac1_service` | >= 0.6 | 1.0 | PASS |
| `rca.ac1_service_fault` | >= 0.5 | 1.0 | PASS |
| `baro.ac3_service` | >= 0.8 | 0.667 | FAIL |
| `rca.ac1_minus_baro_ac1` | >= 0.0 | 1.0 | PASS |
| `rca.grounding_rate` | >= 0.95 | 1.0 | PASS |
| `cost.median_usd` | <= 0.1 | 0.003 | PASS |
| `cost.max_usd` | <= 1.0 | 0.0063 | PASS |

Báo thêm (không có ngưỡng): `rca.ac1_service_ci95` = –, `rca.ac1_service_lenient` = 1.0, `rca.ac1_service_confident_only` = 1.0, `latency.diagnosis_p90_s` = 124.2, `latency.inject_to_rca_median_s` = 135.6, `proposal.rate` = 0.667, `proposal.statuses` = {'executed': 2}, `action.appropriate_network` = 0.333, `action.appropriate_in_process` = –, `action.no_action_rate` = 0.333, `changes.seen_rate` = 1.0, `changes.cited_rate` = 1.0

| Case | Kịch bản | Nhãn | #inc | Phát hiện (s) | Chẩn đoán (s) | Kết luận | BARO top-3 | Đúng | Đúng+fault | $ | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c01 | productcatalog-bad-deploy | productcatalogservice/delay | 2 | 75.3 | 40.4 | productcatalogservice/delay | checkoutservice, recommendationservice, frontend | ✓ | ✓ | 0.003 |  |
| c02 | productcatalog-bad-deploy | productcatalogservice/delay | 2 | 103.3 | 32.3 | productcatalogservice/delay | frontend, productcatalogservice, recommendationservice | ✓ | ✓ | 0.0023 |  |
| c03 | productcatalog-bad-deploy | productcatalogservice/delay | 1 | 86.3 | 92.8 | productcatalogservice/delay | checkoutservice, frontend, productcatalogservice | ✓ | ✓ | 0.0063 |  |

| Kịch bản | n | AC@1 | AC@1+fault | BARO AC@3 | uncertain |
|---|---|---|---|---|---|
| productcatalog-bad-deploy | 3 | 1.0 | 1.0 | 0.667 | 0.0 |

Chia chặng phát hiện (median, giây). `startsAt` đã gồm `for:` của rule; cột Phát hiện ở bảng trên = tiêm → `startsAt` (`opened_at` lấy từ `startsAt`), chưa gồm chặng Alertmanager.

| Kịch bản | n | Tiêm → startsAt | startsAt → nhận | Nhận → mở | Tiêm → mở | > 120 s | Alert mở incident |
|---|---|---|---|---|---|---|---|
| productcatalog-bad-deploy | 3 | 86.3 | 10.0 | 0.0 | 96.3 | 0 | ServiceLatencyP99High (frontend), ServiceLatencyP99High (recommendationservice) |
| **gộp** | 3 | 86.3 | 10.0 | 0.0 | 96.3 | 0 |  |

Can thiệp môi trường (`env_resets`): 0 lần rollout restart trước khi tiêm.

Chờ trước khi tiêm (`settle_s`): median 391.7 s, tối đa 422.0 s.
