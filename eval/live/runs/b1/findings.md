# Bench b1 — kết quả và findings

Đợt `b1` (**dev**, 14 case, nhãn `plan.yaml` tạo lúc 05:15:33 UTC theo `created_at`, trước lần tiêm
được chấm đầu tiên 05:28; commit `bc11b86` có author date 05:15:47 UTC, committer date 06:44:39 UTC) chạy 18/11/2026,
05:28–12:03 UTC, trên `k3s-docker` (server test, VM 4 vCPU / 8 GiB). Backend `bench-64f4d45` (develop + MVP-22 +
MVP-24, image build tay), model `gpt-6-luna`, traffic gốc (`USERS=10`, `RATE=1`). Runner MVP-20 và phần phân tích
F1–F8 do Hiếu làm; G3-06 đưa vào repo ngày 25/11.

Đợt dev được dùng để tìm lỗi và tune, **không phải số báo cáo**. Số báo cáo lấy ở đợt b2.

## Dữ liệu trong thư mục này

| File | Nội dung |
|---|---|
| `plan.yaml` | Nhãn, chốt trước khi tiêm |
| `cases/*.json`, `events.jsonl`, `audit.json` | Đúng như runner ghi. `c09.json.prev-*` là lần chạy c09 bị loại (môi trường bẩn), không chấm |
| `recordings/*.json.gz` | 19 lần chẩn đoán (14 incident được chấm + 5 incident phụ hoặc của lần chạy bị loại). Số thẻ, CVV, hạn thẻ trong log paymentservice đã thay bằng `[masked]` (3.224 chỗ: 806 số thẻ, 806 CVV, 1.612 trường hạn thẻ); phần còn lại giữ nguyên |
| `score.json`, `labels.yaml` | Sinh lại bằng `measure.py` |

Không có `quiet.json` và `baseline.json` (bước lấy nền là của G3-04, sau b1). Bản recording có thêm `edge_latency`
(backfill để đo G3-05) không nằm trong repo.

Chạy lại:

```bash
python eval/live/measure.py eval/live/runs/b1 --labels-out eval/live/runs/b1/labels.yaml   # ghi cả eval/results; thêm --no-report --results <thư mục> để không đụng
python eval/live/regroup.py eval/live/runs/b1
python eval/live/regress.py eval/live/runs/b1/recordings --labels eval/live/runs/b1/labels.yaml --mock   # bỏ --mock để gọi LLM
```

## Quiet 8 giờ: không có kết quả

Quiet bắt đầu 12:03:37 UTC. VM khởi động lại lúc 14:39 UTC cùng ngày (khoảng 2 giờ 35 phút sau) nên runner bị ngắt,
chưa ghi `quiet.json`; `events.jsonl` dừng ở `quiet_start`. Giờ khởi động lại đọc ngày 24/11 bằng `uptime -s` trên server
(21:39:01 +07), khớp `startTime` của Prometheus (14:39:22 UTC). `detection.fp_per_8h` của b1 là **MISSING**, không phải PASS.
Bench đã được nhóm hoãn, nên số này chờ lần quiet sau (G3-08 hoặc đợt b2).

## Kết quả (`eval/live/measure.py`)

**Kết luận: FAIL** — 3/15 ngưỡng không đạt, `fp_per_8h` MISSING (quiet bị ngắt).

| Metric | Ngưỡng | b1 | |
|---|---|---|---|
| Đúng 1 incident / lần tiêm | ≥ 0.80 | 0.786 (11/14) | FAIL |
| Bỏ sót | ≤ 0.10 | 0.0 | PASS |
| Phát hiện median | ≤ 120 s | 95 s | PASS |
| Chẩn đoán median / max | ≤ 120 / 180 s | 25 / 38 s | PASS |
| Output hợp lệ | 100% | 100% | PASS |
| Uncertain | ≤ 30% | 7% (1/14) | PASS |
| AC@1 service | ≥ 0.60 | **0.50** (CI95 0.21–0.79) | FAIL |
| AC@1 service + fault | ≥ 0.50 | **0.43** | FAIL |
| BARO AC@3 | ≥ 0.80 | 0.86 | PASS |
| Agent AC@1 − BARO AC@1 | ≥ 0 | +0.14 (BARO AC@1 = 0.36) | PASS |
| Grounding | ≥ 95% | 100% | PASS |
| Chi phí median / max | ≤ 0.10 / 1 USD | 0.0011 / 0.0016 | PASS |

Báo thêm:
- AC@1 chấm nới (redis → cart, partition → payment): **0.79**.
- Tiêm → có RCA median: 120 s.
- Proposal (draft) có ở 8/13 kết luận (đều `medium`).

| Case | Kịch bản | Nhãn | #inc | Phát hiện | Agent | BARO top-1 | Đúng | Nguyên nhân sai |
|---|---|---|---|---|---|---|---|---|
| c01 | checkout-payment-partition | checkoutservice/loss | 1 | 170 s | paymentservice/loss | payment | ✗ (nới ✓) | nhãn tranh cãi |
| c02 | payment-memory-leak | paymentservice/mem | **2** | 143 s | paymentservice/mem | payment | ✓ | F1 |
| c03 | productcatalog-delay | productcatalogservice/delay | 1 | 74 s | productcatalogservice/delay | productcatalog | ✓ | |
| c04 | payment-memory-leak | paymentservice/mem | 1 | 172 s | paymentservice/mem | checkout | ✓ | |
| c05 | checkout-payment-partition | checkoutservice/loss | 1 | 177 s | paymentservice/**mem** | payment | ✗ (nới ✓) | F2, F4 |
| c06 | cart-pod-kill | cartservice/pod_failure | 1 | 87 s | **checkoutservice**/pod_failure | checkout | ✗ | F2 (Error do reboot VM), F6 |
| c07 | currency-cpu-stress | currencyservice/cpu | 1 | 95 s | currencyservice/cpu | checkout | ✓ | |
| c08 | recommendation-pod-failure | recommendationservice/pod_failure | **3** | 34 s | **paymentservice/mem** | recommendation | ✗ | F2, F3 |
| c09 | currency-cpu-stress | currencyservice/cpu | 1 | 96 s | currencyservice/cpu | currency | ✓ | (chạy lại sau reset RAM payment) |
| c10 | recommendation-pod-failure | recommendationservice/pod_failure | 1 | 20 s | recommendationservice/pod_failure | recommendation | ✓ | |
| c11 | redis-network-loss | redis-cart/loss | 1 | 85 s | cartservice/delay | cart | ✗ (nới ✓) | F7 |
| c12 | cart-pod-kill | cartservice/pod_failure | **2** | 99 s | cartservice/**cpu** | checkout | ✓ service | F6, F2 (incident 2) |
| c13 | redis-network-loss | redis-cart/loss | 1 | 99 s | cartservice/delay | cart | ✗ (nới ✓) | F7 |
| c14 | productcatalog-delay | productcatalogservice/delay | 1 | 83 s | uncertain (insufficient_sources) | checkout | ✗ | F8 |

Theo kịch bản:
- **Tốt** (AC@1 + fault 2/2): currency-cpu-stress, payment-memory-leak.
- **Yếu:** redis-network-loss (0/2, F7), checkout-payment-partition (0/2, nhãn), cart-pod-kill (0/2 fault).

---

## F1 — Gom alert tách một sự cố thành nhiều incident

**Thấy ở:** c02 (2 incident), c12 (incident 2 mở 804 s sau khi tiêm, chỉ có `ServiceLatencyP99High` checkout).
c08 có 3 incident nhưng 2 do F3.

**c02:**
- `inc-8231f9d723` mở lúc 06:59:52 với alert pod của paymentservice.
- 07:01:13 alert latency `frontend` + `checkoutservice` đến cùng batch. `frontend` xử lý trước, cách payment 2 bước →
  `related()` False → mở incident mới. `checkoutservice` khớp cả hai, chọn incident mới nhất.
- Alert về sau chia lẫn lộn.

**Nguyên nhân** (`src/evidence/grouping.py`):
- Chỉ xét kề 1 bước.
- Phụ thuộc thứ tự trong batch.
- Không gộp hai incident đang mở.

**Hướng sửa:**
- Liên quan theo chuỗi caller / callee (≤ 3 bước, `ServiceGraph.upstream_closure`).
- Alert khớp ≥ 2 incident → gộp vào incident mở sớm nhất.
- Xử lý batch theo thứ tự ổn định.
- Kiểm offline bằng alert trong `cases/*.json`.

## F2 — Bằng chứng pod không lọc theo thời gian

**Thấy ở:** c05, c06, c08, c12 (incident 2). Ảnh hưởng 4 / 7 case sai.

- `pods()` trả `restarts` tích luỹ cả đời pod + `last_terminated_reason` không có thời điểm.
- c05 / c08: "restart tích luỹ 13, OOMKilled" là OOM của c04 (07:48) → agent kết luận `mem`.
- c06 / c12: "lần kết thúc gần nhất: Error" của checkout là do **reboot VM lúc ~05:00** để tăng RAM → agent kết luận
  `checkoutservice/pod_failure`.
- Lỗi production thật: service restart hôm qua bị nghi oan hôm nay.

**Hướng sửa:**
- `PodStatus` thêm `last_terminated_at`, `started_at`, `created_at`.
- Restart trong cửa sổ = hiệu bộ đếm đầu / cuối cửa sổ.
- Evidence pod chỉ nói restart / OOM / Error khi xảy ra trong cửa sổ; ngoài cửa sổ ghi "trước cửa sổ" hoặc bỏ.

## F3 — paymentservice nằm sát ngưỡng `ContainerMemoryNearLimit` ở nền

**Số đo:**
- Limit 128 Mi, nền thực tế 100–108 Mi (83–85%), alert ở 85%.
- Không còn stressor (chỉ còn process Node.js trong cgroup).

**Hệ quả:**
- Incident thừa (c08).
- Agent bị kéo về payment.
- 09:15–09:45 alert không resolved → incident mở mãi → c09 `dirty`.

**Xử lý tạm:** runner restart deployment > 80% memory limit trước mỗi case (`env_reset`), c09 chạy lại.
Quiet không reset, nhưng không có kết quả (xem trên).

**Hướng sửa (nhóm quyết, đụng kịch bản demo):**
- Nâng limit payment (vd. 192 Mi) và chỉnh stressor để vẫn OOM.
- Hoặc ngưỡng 90–95% + `for:` dài.
- Hoặc alert theo xu hướng.

## F4 — Môi trường chưa về nền giữa hai case

- c05 chạy ngay sau c04: RAM payment còn 80%.
- Runner chỉ chờ không chaos + incident resolved + 5 phút.
- Đã thêm reset RAM > 80%. Còn thiếu: kiểm golden signals / CPU về nền, chờ dài hơn sau `mem` / `cpu`.

## F5 — Thời gian phát hiện

- Median 95 s (PASS). Nhưng 4 / 14 > 120 s (c01, c02, c04, c05): đều là kịch bản payment / checkout, nơi traffic thấp nhất
  (checkout ~0.1 req/s, payment ~0.02 req/s).
- Lúc phân tích 18/11 chưa tách được chặng (Prometheus `for:` / Alertmanager group_wait / webhook). Snapshot có `starts_at`, `received_at` để tính; nay đã tách, xem bảng trạng thái và `eval/results/report.md`.
- User đã chốt chưa tăng traffic.

## F6 — Pod bị kill không để lại tín hiệu pod

- cart-pod-kill (c06, c12): **không có** alert `PodRestarting` / `PodNotReady` của cartservice.
- Kill pod → pod **mới** thay thế, bộ đếm restart không tăng.
- Agent không biết "pod vừa được tạo trong cửa sổ".
- Kết quả:
  - c06 → checkout (BARO top-1, + F2).
  - c12 → cart nhưng fault `cpu` (throttle 35% lúc .NET khởi động).

**Hướng sửa:**
- Evidence "pod mới tạo / container mới start trong cửa sổ" (`creationTimestamp`, `state.running.startedAt`).
- Có thể thêm k8s events (`Killing`, `Scheduled`) nếu rca-reader đọc được.
- Gộp chung ticket với F2 (cùng `pods()` / `collect.py`).

## F7 — Datastore không instrument (redis-cart) không bao giờ được chọn

- redis-network-loss (c11, c13) → `cartservice/delay`. Agent tự ghi "chưa có bằng chứng xác định nguyên nhân sâu hơn như redis-cart".
- cartservice và redis-cart đều không có tracing; không có metric mạng cho redis.
- Hướng:
  - Evidence tài nguyên / mạng của redis-cart (container network errors / retransmit nếu cAdvisor có).
  - Quy tắc: service có latency tăng mà tài nguyên bình thường và callee duy nhất là datastore không trace → nêu datastore như ứng viên.
- Ưu tiên thấp hơn: chấm nới đã tính đúng; known gap trong PRD.

## F8 — Latency khuếch đại ở caller (productcatalog-delay)

- c14: checkout gọi productcatalog nhiều lần / request nên p99 checkout (2415) > productcatalog (974).
  BARO top-1 checkout, agent `uncertain`. c03 cùng kịch bản thì đúng.
- Hướng: cung cấp latency theo cạnh (client span checkout → productcatalog) làm evidence; quy tắc "callee sâu nhất có
  latency tăng giải thích được caller".

---

## Lỗi đã sửa trong lúc chạy

| Ticket | Lỗi | PR |
|---|---|---|
| MVP-24 | Image backend thiếu `infra/manifests/chaos-examples` → `POST /chaos` 500 với mọi kịch bản | #34 merged |
| MVP-25 | Webhook Chaos Mesh kiểm resource `schedule` (số ít), Role chỉ có `schedules` → `payment-memory-leak` 502 | #37 merged; **server team apply RBAC** |
| MVP-19 / 20 | `measure.py` + runner reset RAM / `--redo` kẹt trên `feat/MVP-20` (PR #35 merge sớm) | #42 |

## Can thiệp môi trường trong đợt (phải nêu trong report)

1. Reboot VM ~05:00 UTC để tăng RAM 6 → 8 GiB (mọi pod restart 1 lần → `lastState: Error`, xem F2).
2. Image backend build tay (`bench-64f4d45`).
3. Apply RBAC MVP-25 lúc ~06:51 (c02 lần đầu lỗi 502, chạy lại).
4. 10:01 rollout restart paymentservice (`env_reset`, RAM 85%); c09 chạy lại (`--redo`), snapshot cũ giữ `c09.json.prev-*`.
5. Lần chạy thử c01 đầu tiên (05:16 UTC, image khác, trước `bench-64f4d45`) lỗi; c01 được chấm là lần chạy 05:28.
6. c09 lần đầu bị ghi `dirty` (incident `inc-29fd72cca9` chưa resolved vì RAM payment); chỉ chấm lần chạy lại.
7. VM khởi động lại 14:39 UTC, mất quiet (xem trên).

8. `env_reset` chỉ xảy ra một lần (c09 chạy lại); các case trước đó chạy khi runner chưa có bước này.

## Trạng thái các finding (25/11/2026)

| Finding | Xử lý | Trạng thái |
|---|---|---|
| F1 gom alert | PR #44 (G3-01) | Merged. `regroup.py` trên b1: đúng 1 incident **12/14** (lúc chạy: 11/14); còn c08, c12 |
| F2, F6 bằng chứng pod | PR #43 (G3-02) | Merged |
| F3 RAM payment | PR #45 (G3-03) | Merged, đã áp dụng trên `k3s-docker`. RAM payment cao nhất 56,7 MiB / 192 MiB (Prometheus `max_over_time(container_memory_working_set_bytes[5d])`, chạy 24/11 23:02 +07, dữ liệu giữ khoảng 3 ngày; pod chạy từ 19/11, chưa restart), không có `ContainerMemoryNearLimit`; chưa tiêm lại `payment-memory-leak` (G3-08) |
| F4, F5 về nền, chia chặng | PR #81 (G3-04) | Merged 25/11, b1 đã chấm lại bằng `measure.py` mới (điểm và PASS/FAIL không đổi). "Phát hiện" = tiêm → `startsAt` của alert; chặng `startsAt` → backend nhận có median 10 s ở mọi kịch bản, nên tiêm → mở incident median 105 s. Bốn case > 120 s (c01, c02, c04, c05) đều chậm ở chặng tiêm → `startsAt`. Bước chờ về nền chưa có trong b1 |
| F7 datastore không trace | G3-07 | Chưa làm. 2.192 dòng log cartservice trong recording không có dòng nào nhắc `redis` |
| F8 latency theo cạnh | PR #46 (G3-05) | Merged. c14 đúng 3/3, nhưng **c06 giảm từ 3/3 còn 1/3**; phần lỗi theo cạnh ở G3-07 |

## Regress offline sau khi sửa (LLM thật, Hiếu chạy 18/11)

`regress.py` trên 19 recording b1, 3 lần mỗi phía; số dưới là trên 14 incident có nhãn. Bản PR #46 chạy trên
recording đã backfill `edge_latency`.

| Bản code | AC@1 service (3 lần) | Trung bình | AC@1 service + fault (3 lần) |
|---|---|---|---|
| Trước G3-02 | 0.500 / 0.571 / 0.571 | 0.548 | 0.357 / 0.500 / 0.500 |
| develop sau G3-02 | 0.643 / 0.643 / 0.571 | 0.619 | 0.500 / 0.429 / 0.429 |
| G3-05 bản đầu (nhánh wip, không mở PR) | 0.571 / 0.571 / 0.500 | 0.548 | 0.500 / 0.500 / 0.429 |
| PR #46 (G3-05, bản đã merge) | 0.714 / 0.643 / 0.643 | 0.667 | 0.571 / 0.571 / 0.500 |

Số lần đúng service trên 3 lần chạy, các case có thay đổi:

| Case | Trước G3-02 | Sau G3-02 | PR #46 |
|---|---|---|---|
| c03 productcatalog-delay | 2 | 2 | 3 |
| c06 cart-pod-kill | 1 | 3 | **1** |
| c08 recommendation-pod-failure | 0 | 3 | 3 |
| c14 productcatalog-delay | 2 | 0 | 3 |

c01, c05, c11, c13 đúng 0/3 ở cả ba bản; các case còn lại đúng 3/3 ở cả ba bản.

Cách đọc và giới hạn:
- **G3-05 đã đo hai lần trên cùng 14 case:** bản đầu (0.548) kém develop (0.619), sau đó sửa bằng chứng + prompt dựa trên
  chính kết quả đó mới đạt 0.667. Vì vậy 0.667 lạc quan, không phải kết quả độc lập.
- Cùng 14 case đã dùng để tìm lỗi và sửa, n nhỏ: chênh 1 case = 0.071. Không kết luận được là tốt hơn trên case mới.
- Recording b1 ghi trước G3-02: `pods()` không có mốc thời gian, nên bằng chứng "pod mới tạo trong cửa sổ" không
  hiện khi phát lại. Số của G3-02 trở đi có thể khác khi chạy live.
- Recording b1 chỉ có tổng lỗi theo cạnh của cả cửa sổ, không có chuỗi thời gian, và Prometheus giữ 3 ngày nên không
  backfill lại được. G3-07 phải đo trên recording mới.
- Kết quả thô của các lần regress này không nằm trong repo.
- Kiểm 25/11 trên develop `c8f27d3` (`--mock`, không LLM): 19/19 recording phát lại đúng top-5 BARO lúc live, không
  lời gọi nào thiếu dữ liệu.
