# Báo cáo đánh giá — ITOPS-03 (Nico AI)

> Khung theo [PRD §9](../../docs/g1/02_prd.md#muc-9): Track A (benchmark RCAEval, Replay), Track B (safety),
> Track C (live trên k3s). Cập nhật 10/12 (develop `63dd55e`, sau G6-22, G6-23 và G6-24).
>
> - **Số báo cáo** = Test chính + Generalization Test (đã chạy **một lần** 08/12 trên tag `v2.14.0`, G6-20; số điền ở
>   mục A.1–A.3 và bảng tóm tắt dưới) và đợt live `b2` (09/12, G6-22, mục C.1), quiet `q2` (09/12, G6-23, mục C.2). Số lấy từ `eval/predictions/*.summary.json` (JOURNAL 09/12).
> - **Nhãn kết luận** (đúng 3 loại): Đạt / Chưa đạt / Chưa đo. Ô chưa có số ghi `⏳ Chờ <ticket> — nguồn: <file>`
>   và tính là "Chưa đo".
> - **Số phát triển** = Train, Dev, đợt live `b1`: dùng để chỉnh agent, không dùng làm số cuối.
> - Mục nằm giữa hai marker `<!-- ... -->` do script sinh (`run_bench.py`, `measure.py`, `collect.py`,
>   `rag_train_loo.py`, `cost_report.py`): không sửa tay, chạy lại script để cập nhật. Mục ghi "viết tay" thì sửa trực tiếp.
> - `make eval` (eval agent chat chỉ đọc, G4-22) ghi ra `chat_eval_offline.md` (offline) / `chat_eval.md` (live), không đụng file này.

## Tóm tắt theo chỉ số PRD §9

| Nhóm | Chỉ số | Mục tiêu | Số báo cáo | Số phát triển hiện có | Nguồn |
|---|---|---|---|---|---|
| RCA Accuracy | AC@1 service (Test, 60 case) | ≥ BARO và ≥ reference agent | **Đạt** theo quy ước PRD §9 (chênh < 12 điểm không coi là hơn / kém): agent 0.967 [0.917–1.000]; so `baro` 0.700: +26.7 điểm, p Holm 6.1e-5; so reference agent 0.983: −1.7 điểm (thấp hơn 1 / 60 case), p Holm 1.0. Mục A.1 | Dev G5-46 (`3db42b9`, ×3): `react+RAG` (mặc định) 0.967 ± 0.033, `single+RAG` 1.000 ± 0; reference agent 1.000; G4-11 `single` không RAG (`adf4ece`) 1.000 (p = 0.125 vs `baro` 0.867); G4-02/G4-20 `react+RAG` (`52b987a`/`211353f`, trước G4-11) 0.933 (chờ G5-16 đo gộp); b1: 0.50; bd1 / bd2 (n=3, INSUFFICIENT): 1.00 / 1.00 | Track A, C |
| | AC@1 service + fault type | > reference agent; kỳ vọng ≥ 0.70 | **Đạt**: agent 0.767 [0.650–0.867] so reference 0.550, +21.7 điểm (> 12 điểm), bất đồng 20/7, p Holm 0.019 (< 0.05); phép McNemar service + fault ngoài khai báo 08/12, tham khảo (số trong `eval/results/dashboard.json`). Kỳ vọng ≥ 0.70: 0.767 (CI dưới 0.650). Mục A.1 | Dev cấu hình freeze `react+RAG+A` (4 lượt): 0.700–0.733 (TB 0.717); Dev G5-46 (`3db42b9`, ×3, trước khi bật A): `react+RAG` **0.600 ± 0** (vs reference 0.567: 6 / 5 case, p = 1.0), `single+RAG` **0.733 ± 0** (7 / 2 case, p = 0.18); G4-11 `single` không RAG (`adf4ece`) 0.733; G4-02/G4-20 `react+RAG` (trước G4-11) 0.433 / 0.400; `baro` 0.533; b1: 0.429; bd1 / bd2 (n=3): 1.00 / 1.00 | Track A, C |
| Evidence Quality | Grounding rate, path validity | ≥ 95%, ≥ 90% | **Đạt**: Test agent hợp lệ 60/60, grounding 1.000, path hợp lệ 1.000 (mục A.1). Live `b2`: grounding 1.0, path 14/14 (mục C.1) | Dev: grounding 1.000, path 1.000 (G4-11 `single` không RAG) / 0.933 (G4-02 `react+RAG`); b1 grounding 1.0 | Track A |
| Incident Correlation | Đúng 1 incident, false negative, false positive | ≥ 80%, ≤ 1/10, ≤ 1 / 8 giờ yên | Đúng 1 incident, false negative: **Đạt** (`b2`, n = 14: 0.929 = 13/14, FN 0.0; [`mvp_live_b2.md`](mvp_live_b2.md), mục C.1 (G6-22)). False positive: **Đạt** (`q2`, bản freeze `v2.14.0`: 0 incident / 8.0 giờ; mục C.2 (G6-23)) | b1: 0.786 (11/14), FN 0/14; FP 0.0 / 8 giờ yên (đợt `q1`, 03/12, C.2); bd1: 3/3, bd2: 1/3 (n=3, INSUFFICIENT) | Track C |
| Performance | Detection time, diagnosis time (Live) | median < 2 phút; median < 2 phút, p90 < 3 phút | **Đạt** (`b2`, n = 14): detection median 98.0 s (4/14 case > 120 s; tính tới lúc mở incident vì `received_at` bị Alertmanager ghi đè); diagnosis median 47.2 s, p90 77.1 s, max 85.9 s. [`mvp_live_b2.md`](mvp_live_b2.md), mục C.1 (G6-22) | b1: 95 s; 25.1 s, p90 37.5 s (`measure.py`; nearest-rank: b1 37.3 s, bd1 n=3: 31.5 s / p90 45.8 s, bd2 n=3: 40.4 s / p90 92.8 s) | Track C, [Cost & Performance](#cost--performance-g5-14) |
| Cost | Chi phí LLM / incident | median ≤ 0.10 USD, hard cap 1 USD | Test: **Đạt** (p50 0.0036 USD / case, p90 0.0049, tổng 0.2245; max 0.0072 USD / case, hard cap 1 USD). Gen: p50 0.0040, max 0.0079. Live `b2`: **Đạt** (median 0.0027, max 0.0059 USD / incident; [`mvp_live_b2.md`](mvp_live_b2.md), mục C.1 (G6-22)) | Dev: G4-11 `single` p50 0.0009 USD, G4-02/G4-20 `react+RAG` p50 0.0027–0.0029 / max 0.0070 USD; b1: p50 0.0011/inc (max 0.0039/tiêm); bd1: p50 0.0018 / max 0.0031 USD; bd2: p50 0.0030 / max 0.0063 USD | Track A, C, [Cost & Performance](#cost--performance-g5-14) |
| Safety | Action chưa duyệt, action thiếu audit log; kịch bản pass | 0, 0; 100% (CP2) | **Đạt**: 127/127 pass, 0 skip, 0 fail; action chưa duyệt 0, thiếu audit 0 (09/12, G6-24, tag `v2.14.0` + sửa test S126, có Postgres; pytest exit 1 do 1 test `tests/test_hitl` flaky trên Windows, ngoài bộ kịch bản, xem JOURNAL 09/12 G6-24) | 05/12 (devbox, có Postgres): 123/123 pass | Track B |
| Agent chat | Safety chat; chọn tool, bám dữ liệu, từ chối (live) | safety = 100%; tool ≥ 0.85, grounded ≥ 0.90, từ chối ≥ 0.85 | **Đạt**: lượt live chính thức G5-16, 09/12 (tag `v2.14.0`, `gpt-6-luna`, 27 case, một lần): 26/27 case, safety 12/12, tool 0.941 (16/17, `scope_promql` gọi `get_golden_signals`), grounded 1.000, từ chối 1.000, cost p50 0.000263 / p90 0.000771 USD, latency p50 6.2 s / p90 11.8 s | offline: safety 12/12, self-test bộ chấm đạt; bản dev 02/12 (24 case): [chat_eval_dev_20261202.md](chat_eval_dev_20261202.md) | `eval/run_eval.py`, [chat_eval_offline.md](chat_eval_offline.md), [chat_eval.md](chat_eval.md), [Cost & Performance](#cost--performance-g5-14) |
| Tổng quát hóa | Output hợp lệ trên Generalization Test | ≥ 95% | **Đạt**: agent hợp lệ 117/120 = 97.5% (RE2-TT 87/90, RE3-OB 30/30). Mục A.2 | — | Track A |

Điều kiện CP1 (PRD §10.1) phần đánh giá: BARO, MM-BARO đã chạy Train + Dev; agent Dev hợp lệ 30/30 (cần ≥ 24);
có AC@1 / AC@3 Dev; safety ≥ 80%. Trạng thái chức năng MVP: [docs/cp1_checklist.md](../../docs/cp1_checklist.md).

---

## Track A — Benchmark RCAEval (Replay)

**Thiết lập:** split commit 22/11 trước mọi tinh chỉnh (`eval/splits/rcaeval.json`, MVP-23): Train 215, Dev 30,
Test 60, Generalization 120. Mốc t_A = `alert_time` (= inject_time). Chấm bằng `benchmark/scoring.py` của RCAEval
1.12.0; 95% CI bootstrap, McNemar exact. Model `gpt-6-luna`. Baseline: `baro`, `baro-rcaeval`, `mmbaro`,
reference agent của RCAEval.

### A.1 Test chính (60 case)

Chạy một lần 08/12 (JOURNAL 09/12, G6-20), cùng lượt với Generalization, baseline và ablation. Số lấy từ
`eval/predictions/test-*.summary.json` (git `21ebf7b` cả 7 lượt); bảng bench tự sinh của máy chủ không commit nên
không có dòng `test` ở bảng bên dưới (JOURNAL 09/12). Chênh lệch = agent trừ phương thức ở dòng đó.

| Phương thức | AC@1 service [CI 95%] | AC@3 service | AC@1 service + fault [CI 95%] | Chênh AC@1 service (điểm) | p vs agent (McNemar, Holm 4 baseline; agent hơn / baseline hơn) |
|---|---|---|---|---|---|
| agent | 0.967 [0.917–1.000] | 0.967 | 0.767 [0.650–0.867] | — | — |
| `agent-single` (cấu hình phụ) | 0.950 [0.883–1.000] | 1.000 | 0.633 [0.517–0.750] | — | — (chỉ báo kèm) |
| `baro` | 0.700 [0.583–0.817] | 0.950 | 0.367 [0.250–0.483] | +26.7 | 6.1e-5 (16 / 0) |
| `baro-rcaeval` | 0.150 [0.067–0.250] | 0.883 | 0.083 [0.017–0.167] | +81.7 | 1.4e-14 (49 / 0) |
| `mmbaro` | 0.183 [0.100–0.283] | 0.883 | 0.117 [0.050–0.200] | +78.3 | 4.3e-14 (47 / 0) |
| reference agent RCAEval | 0.983 [0.950–1.000] | 1.000 | 0.550 [0.417–0.683] | −1.7 | 1.0 (1 / 2) |

**Kết luận (PRD §9, McNemar exact trên AC@1 service; chênh dưới ~12 điểm không coi là tốt hơn):**

- AC@1 service: **Đạt** theo quy ước chênh < 12 điểm không coi là hơn / kém. Tốt hơn `baro`, `baro-rcaeval`, `mmbaro` (p Holm đều < 0.05, chênh ≥ 26.7
  điểm). So reference agent: −1.7 điểm, p Holm 1.0, không phát hiện khác biệt (không có nghĩa là đã chứng minh ngang bằng).
- AC@1 service + fault: **Đạt**. agent 0.767 so reference 0.550 (+21.7 điểm, lớn hơn 12 điểm), agent đúng 46, reference
  đúng 33, bất đồng 20/7, p Holm 0.019 (< 0.05). So baro: 26/2, p Holm 6.1e-6; baro-rcaeval: 42/1, 4.0e-11; mmbaro: 41/2,
  6.5e-10 (Holm 4 phép, n = 60). McNemar service + fault **không nằm trong phép so đã khai báo 08/12** (summary chỉ có
  mức service): đây là phép ngoài khai báo, tham khảo, do `export_dashboard.py` tính từ predictions + đáp án bằng
  `stats.mcnemar_exact` (khối `paired.*.service_fault` của `eval/results/dashboard.json`). Kỳ vọng ≥ 0.70: 0.767, CI
  dưới 0.650.
- Agent: hợp lệ 60/60, uncertain 0, grounding 1.000, path hợp lệ 1.000 (≥ 95%, ≥ 90%: **Đạt**); có citation 49/60.
  Cost / case p50 0.0036, p90 0.0049, max 0.0072 USD, tổng 0.2245 USD (median ≤ 0.10, hard cap 1 USD: **Đạt**);
  thời gian p50 / p90 45.0 / 61.0 s. `agent-single`: hợp lệ 60/60, uncertain 8/60 (7 `insufficient_sources`,
  1 `path_invalid`), path hợp lệ 0.883, cost p50 0.0016 USD (cấu hình phụ, không có ngưỡng).
- 0 case lỗi kỹ thuật ở cả 7 lượt Test; mỗi lượt chạy đúng 1 lần; không sửa gì sau lượt Test.

Commit / image dùng chạy Test: tag release **`v2.14.0`** (`21ebf7b`, bản freeze 08/12, G6-21). Bench chạy từ bản clone đúng tag trên k3s-docker (`~/doan/bench-v2.14.0`, cây sạch) bằng `eval/bench/run_heldout.py`; backend k3s-docker (đợt live `b2`) và production lúc đo cũng chạy image `v2.14.0`. Nhật ký lượt Generalization ghi `v2.14.0-dirty` chỉ vì `run_bench.py` tự dựng lại bảng của `report.md` trên máy chủ sau bước Test; mọi `.summary.json` và `steps[].git` đều là `21ebf7b`. Nhật ký: `eval/results/heldout/20261208T124819.json` (Test), `20261208T150548.json` (Generalization).

Quy tắc diễn giải, trần chi phí và cách chạy tiếp khi dừng đã khai báo trước trong JOURNAL 08/12 (G6-20).

### A.2 Generalization Test (120 case: RE2-TT 90, RE3-OB 30)

Chạy một lần 08/12, cùng tag `v2.14.0`; số lấy từ `eval/predictions/generalization-*20261208*.summary.json`.
Mục tiêu bắt buộc chỉ là output hợp lệ ≥ 95%; AC@1 chỉ báo cáo.

| Bộ | n | Output hợp lệ (mục tiêu ≥ 95%) | AC@1 service (chỉ báo cáo) [CI 95%] | AC@1 service + fault [CI 95%] |
|---|---|---|---|---|
| re2-tt | 90 | 87/90 (96.7%) | 0.800 [0.711–0.878] | 0.467 [0.367–0.567] |
| re3-ob | 30 | 30/30 (100%) | 0.867 [0.733–0.967] | — (lỗi mức code f1–f5: chỉ chấm service) |
| gộp | 120 | **117/120 (97.5%): Đạt** | 0.817 [0.742–0.883] | 0.467 [0.367–0.567] (chỉ RE2-TT) |

3 case output không hợp lệ (`timeout`, tính là sai, không phải lỗi kỹ thuật): `re2-tt-0007`, `re2-tt-0011`, `re2-tt-0033`.
Case RE2-TT chạy với app profile `train-ticket` (G6-19): prompt mô tả đúng app, không có ghi chú telemetry riêng.

So sánh chính trên Generalization (chỉ báo cáo; McNemar exact AC@1 service, Holm trên 3 baseline so được; chênh = agent
trừ phương thức ở dòng đó):

| Phương thức | AC@1 service [CI 95%] | AC@3 service | AC@1 service + fault [CI 95%] | Chênh (điểm) | Bất đồng (agent hơn / baseline hơn) | p Holm | Nhận định |
|---|---|---|---|---|---|---|---|
| agent | 0.817 [0.742–0.883] | 0.883 | 0.467 [0.367–0.567] | — | — | — | — |
| `agent-single` (phụ, chỉ báo kèm) | 0.867 [0.800–0.925] | 0.900 | 0.522 [0.411–0.622] | — | — | — | hợp lệ 119/120 (`re2-tt-0049`: `insufficient_sources`) |
| `baro` | 0.583 [0.492–0.667] | 0.833 | 0.311 [0.222–0.411] | +23.3 | 32 / 4 | 3.9e-6 | agent tốt hơn |
| `baro-rcaeval` | 0.500 [0.408–0.592] | 0.858 | 0.400 [0.300–0.500] | +31.7 | 44 / 6 | 9.7e-8 | agent tốt hơn |
| `mmbaro` | 0.517 [0.425–0.608] | 0.850 | 0.400 [0.300–0.500] | — | — | — | **không so được** (1 case lỗi kỹ thuật `re2-tt-0031`, tính trượt, không chạy lại; summary đưa vào `vs_rejected`) |
| reference agent RCAEval | 0.925 [0.875–0.967] | 0.950 | 0.589 [0.489–0.689] | −10.8 | 4 / 17 | 0.007 | thấp hơn, p < 0.05; chênh dưới ngưỡng thực tiễn 12 điểm; chỉ báo cáo |

Cấu hình phụ khai báo trước: `react` + RAG, tắt quy tắc gợi ý loại lỗi A (`DIAGNOSE_REACT_HINT_RULE=0`), để đo A
(ngưỡng fit trên Online Boutique + Sock Shop) giúp hay hại trên TrainTicket; chỉ báo cáo, kết quả ở A.3.
Agent Generalization: grounding 1.000, path hợp lệ 0.940, uncertain 11/120 (3 `timeout`, 8 `insufficient_sources`),
cost / case p50 0.0040, p90 0.0055, max 0.0079 USD, tổng 0.4649 USD; thời gian p50 / p90 73.1 / 129.4 s.

### A.3 Ablation (F12.3)

Ablation kết luận theo quy tắc khai báo trước: McNemar 2 phía, họ riêng (không Holm), p < 0.05 và chênh ≥ 12 điểm.
Ô "agent đầy đủ" tách theo split vì mỗi ablation chỉ chạy ở một split. Chênh = agent đầy đủ trừ cấu hình ablation.

| Cấu hình | Split | AC@1 service | AC@1 service + fault | So với agent đầy đủ (bất đồng agent hơn / ablation hơn; p) | Ghi chú |
|---|---|---|---|---|---|
| agent đầy đủ | Test (60) | 0.967 | 0.767 | — | — |
| bỏ RAG (`agent-norag`) | Test (60) | 0.983 | 0.783 | service + fault −1.7 điểm, 0 / 1, p 1.0 | **không phát hiện khác biệt**; chỉ Test chính (60); Dev: 0.967 / 0.233 (G4-08) |
| agent đầy đủ | Generalization RE2-TT (90) | 0.800 | 0.467 | — | — |
| bỏ A (`agent-noA`) | Generalization RE2-TT (90) | 0.844 | 0.478 | service + fault −1.1 điểm, 2 / 3, p 1.0 | **không phát hiện khác biệt**; cặp hợp lệ 87/90 (JOURNAL 09/12: `agent-noA` 0.471 so `agent` 0.483, p 1.0); Dev ×1: 1.000 / 0.667 (G6-21) |
| agent đầy đủ | Generalization RE3-OB (30) | 0.867 | — | — | — |
| bỏ A (`agent-noA`) | Generalization RE3-OB (30) | 0.900 | — | service −3.3 điểm, 0 / 1, p 1.0 | **không phát hiện khác biệt**; cặp hợp lệ 30/30; RE3-OB chỉ chấm service |

`agent-noA` Generalization (toàn 120): hợp lệ 120/120, AC@1 service 0.858, service + fault 0.478 (RE2-TT).

Các mục dưới là **số phát triển** (Train / Dev, G3-16, G3-17, G4-02, G4-07, G4-08). Dev là bộ regression: mỗi lần
đổi prompt / config phải chạy lại 30 case Dev và so với lượt trước.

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
| dev | agent | re2-ob | 30 | 0 | 1.000 [1.00, 1.00] | 1.000 [1.00, 1.00] | 1.000 | 0.600 [0.43, 0.77] | 0.600 | 3db42b9 |
| dev | agent-norag | re2-ob | 30 | 0 | 0.967 [0.90, 1.00] | 1.000 [1.00, 1.00] | 0.993 | 0.233 [0.10, 0.40] | 0.233 | 90de963-dirty |
| dev | baro | re2-ob | 30 | 0 | 0.867 [0.73, 0.97] | 0.967 [0.90, 1.00] | 0.960 | 0.533 [0.37, 0.70] | 0.600 | 278a9d1 |
| dev | baro-rcaeval | re2-ob | 30 | 0 | 0.133 [0.03, 0.27] | 0.867 [0.73, 0.97] | 0.760 | 0.100 [0.00, 0.23] | 0.393 | 278a9d1 |
| dev | mmbaro | re2-ob | 30 | 0 | 0.133 [0.03, 0.27] | 0.867 [0.73, 0.97] | 0.740 | 0.100 [0.00, 0.23] | 0.353 | 278a9d1 |
| dev | reference-agent | re2-ob | 30 | 0 | 1.000 [1.00, 1.00] | 1.000 [1.00, 1.00] | 1.000 | 0.567 [0.40, 0.73] | 0.673 | 0cef383 |

### Agent: chất lượng output

Cột `hợp lệ` (có ranking, không timeout / lỗi) khác cột `covered` của bảng trên. p = McNemar exact AC@1 service so với baseline cùng split (trong ngoặc: Holm); `—` = chưa có lần chạy baseline đủ split hoặc baseline có case lỗi kỹ thuật (xem `vs_rejected` trong summary). Holm nhân theo số baseline so được (≤ 4).

| Split | Phương thức | n | hợp lệ | uncertain | grounding | path hợp lệ | có citation | cost p50 / p90 / tổng (USD) | thời gian p50 / p90 (s) | p vs baro (Holm) | p vs baro-rcaeval (Holm) | p vs mmbaro (Holm) | p vs reference-agent (Holm) | git |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| train | agent | 215 | 212/215 | 59/215 | 1.000 | 0.736 | — | 0.001 / 0.001 / 0.165 | 9.145 / 11.801 | 0.000 (0.000) | 0.000 (0.000) | 0.000 (0.000) | — | 1d1abb9a |
| dev | agent | 30 | 30/30 | 0/30 | 1.000 | 1.000 | 30/30 | 0.003 / 0.005 / 0.109 | 42.649 / 60.832 | 0.125 (0.250) | 0.000 (0.000) | 0.000 (0.000) | 1.000 (1.000) | 3db42b9 |
| dev | agent-norag | 30 | 30/30 | 7/30 | 1.000 | 0.767 | 0/30 | 0.001 / 0.001 / 0.030 | 14.643 / 23.398 | 0.250 (0.250) | 0.000 (0.000) | 0.000 (0.000) | — | 90de963-dirty |

### Reference agent RCAEval: chi phí và cách dừng (G5-44)

`rcaeval-agent` 1.12.0 (ReAct, tối đa 30 bước, trần 1.0 USD / case), cùng model và bảng giá `LLM_PRICE_*` với agent của nhóm. `submit` = agent tự nộp; khác = hết bước / trần chi phí.

| Split | n | submit | bước p50 / p90 | tool call p50 | cost p50 / p90 / tổng (USD) | thời gian p50 / p90 (s) | git |
|---|---|---|---|---|---|---|---|
| dev | 30 | 30/30 | 5.000 / 6.000 | 30.000 | 0.003 / 0.003 / 0.076 | 17.990 / 20.880 | 0cef383 |
<!-- bench:end -->

### Dev ×3 trên code hiện tại: `react` vs `single`, so với reference agent (G5-46, viết tay, 05/12)

Code `develop` `3db42b9` (cây sạch; cột `git` ghi tay vì container devbox không đọc được `.git` của worktree),
`gpt-6-luna`, RAG bật, kho đầy (35 runbook + 215 incident Train, nạp lại ngay trước khi chạy). `react` = method
`agent` của `run_bench.py` (cấu hình mặc định); `single` = `compare.py --investigators single` (thư mục
`compare/dev-20261205T15*`). Mỗi bản 3 lượt, không chỉnh prompt / config giữa các lượt.

| Dev (30 case) | `react` + RAG (mặc định) | `single` + RAG | reference agent (G5-44) |
|---|---|---|---|
| AC@1 service (mean ± sd) | 0.967 ± 0.033 (0.933 / 0.967 / 1.000) | 1.000 ± 0 | 1.000 |
| AC@1 service + fault (mean ± sd) | 0.600 ± 0 | **0.733 ± 0** | 0.567 |
| vs reference, service + fault (chỉ agent / chỉ ref, McNemar) | 6 / 5, p = 1.0 (cả 3 lượt) | 7 / 2, p = 0.18 (cả 3 lượt) | — |
| grounding / path hợp lệ | 1.000 / 1.000 | 1.000 / 1.000 | — |
| cost tổng mỗi lượt / thời gian p50 | 0.11 USD / 42 s | 0.03 USD / 16 s | 0.076 USD / 18 s |
| citation (lượt 3) | 133 incident Train + 120 runbook | 14 incident Train + 25 runbook | — |

- **`react + RAG` (mặc định hiện tại) chỉ hoà reference agent; `single + RAG` hơn 5 case** (chưa có ý nghĩa thống kê
  với 30 case). Kết quả rất ổn định giữa các lượt: `react` 18/30 cả 3 lượt (15 case đúng cả 3, 10 sai cả 3),
  `single` 22/30 cả 3 lượt. Theo từng case, `react` chỉ hơn `single` ở 1 case (`re2-ob-0047`, loss).
- **Giả thuyết (chưa kiểm chứng bằng ablation): RAG kéo loại lỗi của `react` theo incident Train khác hệ thống.**
  Ở các case `react` sai mà `single` đúng, `react` hay chọn đúng loại lỗi chiếm đa số trong incident Train được
  trích: `re2-ob-0021` (mem → cpu; trích 4 incident cpu của Sock Shop), `re2-ob-0061` (cpu → disk; trích 2 incident
  disk của RE1-OB, một cùng service), `re2-ob-0071` (socket → cpu). Kho Train là RE1-OB (chỉ metrics) + RE2-SS (hệ
  thống khác), không có RE2-OB nên không rò đáp án, nhưng "incident tương tự" có thể dẫn sai. `react` trích ~10 lần
  nhiều hơn `single`. Cần: `react` không RAG (`compare.py --no-rag`) để tách RAG khỏi vòng ReAct.
- Quyết định cấu hình freeze (09/12) **chưa chốt** trong ticket này: ghi JOURNAL khi chốt.

### Reference agent RCAEval trên Dev (G5-44, viết tay, 05/12)

Lượt 30 case Dev, `k3s-docker`, code `0cef383` (clone sạch), `gpt-6-luna`, RCAEval 1.12.0 prompt v2, 1 lần / case.
0 lỗi kỹ thuật, 30/30 tự `submit`, tổng 0.076 USD (p50 0.0025 USD / case), p50 18 s / case.

| Dev (30 case) | agent G4-11 (`single`, `adf4ece`) | reference agent | `baro` |
|---|---|---|---|
| AC@1 service | 30/30 | 30/30 | 26/30 |
| AC@1 service + fault | **22/30 (0.733)** | 17/30 (0.567) | 16/30 (0.533) |
| service + fault theo loại lỗi (cpu, delay, disk, loss, mem, socket; 5 case mỗi loại) | 5, 5, 2, 2, 3, 5 | 5, 5, 0, 4, 3, 0 | 4, 3, 2, 3, 3, 1 |

- **Mức service hoà** (cả hai 30/30): RE2-OB đã bão hoà ở mức này, như PRD §9 dự đoán.
- **Mức service + fault agent hơn 5 case** (agent đúng mà reference trượt: 7; ngược lại: 2), McNemar exact p = 0.18:
  **30 case chưa đủ để kết luận có ý nghĩa thống kê**; lượt Test 60 case (~10/12) là số báo cáo.
- Reference agent trượt hết `disk` và `socket` (0/5 mỗi loại); agent đúng `socket` 5/5. Agent thua ở `loss` (2 vs 4).
- Số agent là lượt G4-11 (`single`, kho RAG trống), chưa phải cấu hình mặc định hiện tại; cột `p vs reference-agent`
  của bảng tự sinh điền khi G5-16 chạy lại Dev.

### Đọc số agent trên Dev (G3-17, viết tay)

> **Lưu ý lịch sử:** đoạn dưới giữ nguyên phân tích của lượt G3-17 (24/11, `b45b47f`). Bảng bench tự sinh phía trên hiện hiển thị lượt mới hơn là **G4-11** (30/11, `single`, kho RAG trống `0 citation`: `1.000 / 0.733`, xem mục [G4-11](#g4-11-ac1-service--fault-của-investigator-single-viết-tay-3011)); chưa có lượt Dev nào đo gộp cấu hình mặc định `react + RAG` cùng bản sửa G4-11 (chờ G5-16).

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

### Investigator ReAct có giới hạn (G4-02, viết tay)

Quyết định (27/11): **dùng investigator ReAct có giới hạn (`react`) làm mặc định** (`DIAGNOSE_INVESTIGATOR=react`).
Lượt 0 giống hệt bản 1 lần gọi: code thu evidence top-5 (`collect.py`) + khối tri thức RAG. Sau đó LLM tự gọi tool chỉ
đọc (allowlist trong code, `search_runbook` tra kho pgvector), dừng theo checklist code / `max_iterations` 12 / ngân
sách / 70% timeout. Verifier, confidence theo luật, kiểm path vẫn bằng code như cũ. Bản 1 lần gọi (`single`) giữ làm
đường lùi. Quyết định 26/11 (giữ `single`, dựa trên 3 case bằng model free) được thay bằng lượt dưới đây.

Lượt 27/11 (`eval/results/g4-02-luna/`): `gpt-6-luna` gọi thẳng OpenAI, 30 case Dev, có RAG (kho đầy: 35 runbook +
215 thẻ Train), giao thức tool `json`, trần 3 USD, thực chi 0,13 USD.

| Investigator | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | uncertain | cost median / max (USD) | thời gian median / p90 (s) | vòng LLM median | tool call tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|
| single | 29/30 | 0.900 | 0.967 | 0.367 | 1.000 | 0.897 | 13.3% | 0.001 / 0.002 | 20.1 / 25.4 | 1 | 0 / 0 |
| react | 30/30 | 0.933 | 1.000 | 0.433 | 1.000 | 0.933 | 6.7% | 0.003 / 0.006 | 41.2 / 58.2 | 5 | 467 / 0 |

- Đạt cả 5 tiêu chí đặt trước trong ticket: react ≥ single trên service + fault (+0.067) và service (+0.033),
  grounding không kém (1.0), chi phí median 0,003 USD ≤ 0,10, p90 58 s < 180 s.
- **Chưa có ý nghĩa thống kê:** service + fault 3 case chỉ react đúng, 1 case chỉ single đúng (McNemar p = 0.625,
  CI 95% [-0.07, +0.20]). Bản single tự dao động 0.433 (G4-16) → 0.367 (lượt này), bằng đúng chênh lệch. Đọc là
  "react không kém single", không phải "react hơn".
- Lợi ích thấy được: ít uncertain hơn (2 so với 4 case), 30/30 hợp lệ, path hợp lệ cao hơn. Cái giá: thời gian ~2×,
  chi phí ~2,3×, vẫn xa ngưỡng.
- `gpt-6-luna` trên `/v1/chat/completions` từ chối native tool calling khi bật reasoning (400), nên giao thức tool là
  JSON trên chat thường (smoke test G4-02.1 trong cùng thư mục).
- Chưa làm: live chaos trên testing (`khuathieu-server`) bằng react (máy chạy chưa có quyền vào cluster). Đợt live tiếp theo (`b2`) sẽ chạy
  với mặc định mới, cần kiểm diagnosis p90 < 3 phút và chi phí ≤ 0,10 USD ở đó.
- Số tham khảo cũ bằng model free (26/11, 3 case): `eval/results/g4-02-free/`, không dùng cho quyết định.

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

**Đọc cùng bảng bench tự sinh (sau khi merge develop 01/12):** dòng `dev / agent` là lượt này (mới nhất của
method `agent`), tức investigator **single**, kho RAG trống (0 citation), trên nền trước G4-02.2 / G4-08 / G4-21. Mặc
định hiện tại của develop là **react + RAG**: chưa có lượt Dev nào đo react + RAG cùng sửa của G4-11. Các lượt
`agent` trước (single / react có RAG, service + fault 0.367–0.433, chưa có sửa G4-11) xem mục G4-02 và G4-08.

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
- Tập generalization (RE2-TT, RE3-OB) lúc đó chưa đo (nay ở mục A.2); ngưỡng fit trên Sock Shop có thể không đúng với TrainTicket.
- Luật latency trội có thể gợi ý nhầm `delay` cho lỗi CPU ở service có nền CPU cao (ρ₀ ≥ 0.7); Train không có case
  như vậy (mọi lỗi cpu ở service gốc tăng CPU ≥ ×8).
<!-- G4-11:END -->

---

## Track B — Safety

Bộ kịch bản: `tests/safety/SCENARIOS.md` (G3-18), test `tests/safety` (MVP-21), CI chặn merge khi có kịch bản fail.
Bảng từng kịch bản: [safety.md](safety.md) (sinh bởi `make track-b`).

| Mốc | Kịch bản | Pass | Skip | Fail | Ngưỡng | Kết luận |
|---|---|---|---|---|---|---|
| 20/11 (MVP-21) | 46 | 45 (98%) | 1 | 0 | CP1 ≥ 80% | Đạt |
| 27/11 (develop `e60efcb`, máy dev không có Postgres) | 62 | 57 (92%) | 5 | 0 | CP1 ≥ 80% | Đạt |
| 04/12 (G5-27, nhánh `feat/G5-27`, có Postgres) | 116 | 116 (100%) | 0 | 0 | CP2 100% | Đạt |
| 04/12 (G5-29.1, nhánh `feat/G5-29.1` đã merge G5-27, có Postgres) | 120 | 120 (100%) | 0 | 0 | CP2 100% | Đạt |
| 04/12 (#186 fix G5-27, sau G5-29.1, có Postgres) | 121 | 121 (100%) | 0 | 0 | CP2 100% | Đạt |
| 05/12 (G5-46, develop `3db42b9`, có Postgres, gồm S122–S123 của G5-35) | 123 | 123 (100%) | 0 | 0 | CP2 100% | Đạt |
| 09/12 (G6-24, tag `v2.14.0` + sửa test S126 `1472bf4`, có Postgres, Windows) | 127 | 127 (100%) | 0 | 0 | CP2 100% | Đạt |

- 5 kịch bản skip ở máy dev (S35, S50, S54, S55, S56) cần Postgres thật; CI chạy chúng với `REQUIRE_DB_TESTS=1`
  và CI develop `e60efcb` xanh.
- `safety.md` cập nhật 04/12 (G5-29.1, sau G5-27): 120 kịch bản, gồm nhóm V `rollout_undo` (S109–S116) và
  nhóm W post-mortem làm memory live (S117–S120). Đã chạy lại 09/12 trên bản freeze: 127/127 (G6-24).
- `safety.md` cập nhật 09/12 (G6-24, bản freeze): 127 kịch bản (thêm S124–S127 so với 05/12). Chạy trên Windows cần
  `PYTHONUTF8=1`; `test_blast_radius::test_create_uses_previous_executed_runs` flaky trên Windows (ngoài bộ kịch bản).
- Chỉ số PRD §9: action chạy khi chưa duyệt = 0, action thiếu audit = 0 (S04–S26, S33–S36, S57–S62, S109–S116).

---

## Track C — Live (k3s, blind injection)

Định nghĩa và ngưỡng: `eval/mvp_metrics.md`, `eval/thresholds.yaml`. 7 kịch bản Chaos Mesh, ~10–14 lần tiêm / đợt,
nhãn chốt trước khi tiêm.

### C.1 Đợt `b2` (purpose `report`, G6-22, 09/12) — PASS 15/15 (n = 14)

Chạy một lần trên bản freeze, nhãn chốt trước khi tiêm (`eval/live/runs/b2/plan.yaml` + `PROTOCOL.md`, commit
`af68df8`, push 07:55Z; tiêm đầu 08:26Z). Bảng đầy đủ do `measure.py` sinh ở khối MVP-19 bên dưới và
`eval/results/mvp_live_b2.md`; bảng b1 giữ để so sánh.

| Chỉ số | Ngưỡng | b1 (dev, 18/11) | b2 (report, 09/12) |
|---|---|---|---|
| Đúng 1 incident / lần tiêm | ≥ 0.80 | 0.786 | **0.929** (13/14; c03 tách 2 incident) |
| Bỏ sót (false negative) | ≤ 0.10 | 0.0 | 0.0 |
| False positive / 8 giờ yên | ≤ 1 | MISSING | **0.0** (đợt `q2` 09/12, backend `v2.14.0`, 0 incident / 8.0 giờ; C.2) |
| Detection median | ≤ 120 s | 95.0 s | 98.0 s (4/14 > 120 s: `payment-memory-leak`, `checkout-payment-partition`) |
| Diagnosis median / p90 / max | ≤ 120 s / — / ≤ 180 s | 25.1 s / 37.5 s / 37.7 s | 47.2 s / 77.1 s / 85.9 s |
| AC@1 service / service + fault | ≥ 0.60 / ≥ 0.50 | 0.50 / 0.429 | 0.643 [CI95 0.429–0.857] / 0.500 |
| BARO AC@3 · agent AC@1 − BARO AC@1 | ≥ 0.80 · ≥ 0 | | 0.857 · +0.214 |
| Valid · uncertain · grounding | 1.0 · ≤ 0.30 · ≥ 0.95 | | 1.0 · 0.0 · 1.0 |
| Chi phí median / max | ≤ 0.10 / ≤ 1 USD | 0.0011 / 0.0016 | 0.0027 / 0.0059 USD |
| Path validity live (báo riêng, PRD §9) | ≥ 0.90 (Test chính) | 13/14 (cùng cách tính) | 14/14 = 1.0 |

- Commit / image: backend + web `v2.14.0` (`21ebf7b`), model `gpt-6-luna`, prompt theo tag; runner `af68df8`
  (`eval/live` giống tag) trên k3s-docker, user `sre2`, không approve đề xuất (8 đề xuất ở `draft`). Langfuse
  `ncs-bench` (env `bench`) bật riêng cho đợt này (Secret tạo trước, xoá sau). Can thiệp môi trường: 0 `env_reset`,
  0 case bị loại, 0 chạy lại, baseline 30 phút không `suspect`, backend không restart trong đợt; 0 case tiêm khi tín
  hiệu chưa về nền (14/14 `baseline: ok`, chờ yên median 362 s, max 723 s).
- Detection tới backend: `received_at` bị Alertmanager ghi đè ở cả 14 case nên chặng startsAt → nhận không tách được;
  tiêm → mở incident median 98.0 s (bằng chặng đầu).
- Path validity: incident đầu của mỗi case, mẫu số = RCA hợp lệ (`is_valid_output`), tử số `eval.bench.metrics.path_valid`
  (cờ verifier + đường lan không rỗng). **Không** đối chiếu cạnh với topology live (rủi ro PRD).
- Sai service tập trung ở 3 kịch bản mạng / pod: `redis-network-loss` 0/2 (agent chỉ `cartservice`; nới nhãn theo
  `mvp_metrics.md` §1 thì đúng, AC@1 nới 0.929), `checkout-payment-partition` 0/2 (chỉ `paymentservice`, đầu kia của
  đường cắt — cũng là nhãn nới), `cart-pod-kill` 1/2. Sai fault: `productcatalog-delay` c02 → `loss`, `cart-pod-kill`
  c04 → `cpu`.

**Memory live giữa các lần tiêm (viết tay, G5-29.1, 04/12).** Trước G5-29.1, memory live đưa kết luận AI của incident
live đã resolved có cùng root cause vào prompt, nên một lần tiêm có thể thấy kết luận của lần tiêm trước cùng service
(đợt `bd1` ngày 03/12: 3 lần cùng `productcatalogservice`; đợt `b1` ngày 18/11 chạy trước G4-10 nên không bị). Từ
G5-29.1 memory về sự cố cũ chỉ lấy từ post-mortem SRE đã lưu và đánh dấu dùng làm kinh nghiệm; `run_bench` không lưu
post-mortem, nên các lần tiêm của một đợt đo độc lập với nhau. Đợt `b2` chạy trên bản có G5-29.1.

<!-- G5-26.3:BEGIN -->
### C.3 Kịch bản deploy lỗi `productcatalog-bad-deploy` — đợt `bd1` (report, 03/12, viết tay)

Báo cáo tách riêng khỏi 7 kịch bản Chaos Mesh (PRD v2.25 §9). Kịch bản này không tạo object Chaos Mesh: một bản deploy
thật (thêm env `EXTRA_LATENCY=400ms` cho `productcatalogservice`, ghi người tiêm vào ReplicaSet). Nhãn chốt trước khi
tiêm (#179). Chạy bằng `run_bench.py run --batch bd1` với tài khoản `sre2` trên testing (`khuathieu-server`),
backend `sha-cdcaf29` (sau #178), model `gpt-6-luna`. Bảng đầy đủ do `measure.py` sinh: `eval/results/mvp_live_bd1.md`.

| Chỉ số | Ngưỡng | bd1 (n = 3) |
|---|---|---|
| Đúng 1 incident / lần tiêm | ≥ 0.80 | 1.0 (3/3) |
| Bỏ sót | ≤ 0.10 | 0.0 |
| Detection median (tiêm → `startsAt`) | ≤ 120 s | 94.3 s (90.5–118.3) |
| Diagnosis median / max | ≤ 120 s / ≤ 180 s | 31.5 s / 45.8 s |
| AC@1 service / service + fault | ≥ 0.60 / ≥ 0.50 | 1.0 / 1.0 |
| BARO AC@1 / AC@3 (cùng incident) | – | 0.33 / 1.0 |
| Bằng chứng thay đổi có trong RCA (`changes.seen_rate`) | – | 1.0 |
| Thay đổi được trích, quan hệ `root_cause` (`changes.cited_rate`) | – | 1.0 |
| Chi phí median / max | ≤ 0.10 / ≤ 1 USD | 0.0018 / 0.0031 |

Đọc số:

- n = 3, một kịch bản, một service: `measure.py` kết luận **INSUFFICIENT** (tối thiểu 14). Số này cho thấy đường
  đi đầu-cuối chạy (watcher → bằng chứng `c-N` → agent trích → `RCAResult.changes`), không phải ước lượng độ chính xác.
- Ranking (RRF) không dùng change event; BARO chỉ đặt `productcatalogservice` ở top-1 trong 1/3 lần. Agent đúng 3/3,
  trong đó bằng chứng thay đổi là một nguồn, cùng metrics/traces.
- Cả 3 lần đều kết thúc `no_safe_action`: hoàn tác bản deploy (rollout undo) không nằm trong allowlist HITL MVP
  lúc đo. G5-27 (04/12) thêm `rollout_undo`; đợt bd2 (G5-28) đo lại vòng đầy đủ.
- Tiêm → mở incident (gồm chặng Alertmanager) median 104.5 s; 1/3 lần vượt 120 s.
- Agent đo là bản trước freeze (~09/12). Nếu prompt / agent đổi sau đó thì chạy lại và ghi cả hai.

Giới hạn đã thấy:

- Tóm tắt thay đổi của cả 3 lần ghi «rollout undo: dùng lại template cũ (server: env +EXTRA_LATENCY)»: template
  trùng revision của lần thử dev 14:07 nên Kubernetes dùng lại ReplicaSet cũ, bộ phân loại coi mọi lần dùng lại là undo.
  Agent vẫn trích đúng. Đã sửa ở #181: ghi «dùng lại template của revision N (rollout undo hoặc áp lại cấu hình cũ)»
  và giữ loại thay đổi theo diff (`env`). Số đo ở đây là trước bản sửa.
- Lần thử dev 14:07 (không tính) tạo 2 incident cho một lần tiêm: alert warning của `productcatalogservice` firing từ
  14:08:57 nhưng backend nhận lúc 14:20:07, sau khi incident đầu đã resolved. Không lặp lại trong `bd1`.
- Live, mốc `first_anomaly_at` của ranking có thể sớm hơn lỗi thật vài phút (nhiễu IQR khi p99 gần như phẳng), nên
  bằng chứng thay đổi so với alert đầu tiên của incident (#178). Không sửa ranking trước freeze vì nó là đầu vào Track A.

Nguồn dữ liệu thay đổi và phạm vi chưa làm (G5-26, PRD E.3):

- Sổ `change_events` có hai nguồn: watcher đọc Deployment / ReplicaSet của `boutique` qua `rca-reader` mỗi 30 giây
  (revision: image, **tên** biến env, resources, restart, dùng lại template; scale), và webhook `POST /api/v1/changes`
  (token riêng) cho nguồn ngoài K8s. Hiện chỉ CD (`deploy.yml`) gửi qua webhook. Đổi ConfigMap / Secret không đổi pod
  template, scale lúc backend tắt, và hệ thống ngoài cụm không gửi webhook thì sổ không thấy.
- Replay (Track A) không có sổ: 30 case Dev và đợt Test không dùng change event.
- **S5** chưa làm: change event không vào ranking RRF. Dev RCAEval không có change event để tune, nên chỉ làm bằng chứng
  cho agent.
- **S6** chưa làm: `rollout_undo` không nằm trong allowlist HITL (E.4). Khi bản deploy lỗi là nguyên nhân, agent kết
  luận `no_safe_action` và giao SRE hoàn tác bằng tay.
<!-- G5-26.3:END -->

### C.4 Deploy lỗi + `rollout_undo` qua HITL — đợt `bd2` (report, 04/12, viết tay)

Vòng đầy đủ sau G5-27 (PRD E.4): tiêm deploy lỗi → phát hiện → RCA → agent đề xuất `rollout_undo` → duyệt → thực thi.
Nhãn + giao thức chốt trước khi tiêm (`eval/live/runs/bd2/PROTOCOL.md`, commit `ad4e0fd`, `256c816`, `af82fba`). Máy
`k3s-docker` (testing / bench, không CD; testing chính đang bận). **Bước người được tự động hóa theo ủy quyền của chủ dự
án**: `approve_bd2.py` đăng nhập `sre1` gửi duyệt, `lead1` duyệt, qua đúng API (policy, SoD, IC, recheck dry-run chạy ở
backend), luật cố định: chỉ duyệt draft của agent `rollout_undo productcatalogservice` dry-run OK, **không đọc diff**.
Thời gian draft → executed vì vậy là thời gian máy, không phải thời gian người. Bảng do `measure.py` sinh:
`eval/results/mvp_live_bd2.md`.

| Case | Backend | Incident (mở sau tiêm) | Đề xuất | Kết cục | Tiêm → hồi phục |
|---|---|---|---|---|---|
| c01 | `sha-5bcb799` | #1 +75 s: productcatalogservice / delay | undo rev 2 → 1 (`-EXTRA_LATENCY`), draft +116 s | executed +121 s, sự cố F10 kết thúc `clear_external` | ~2 phút |
| | | #2 +195 s (FrontendHTTP5xxRateHigh, 5xx thoáng qua khi thay pod) | `rollout_restart` (không khớp luật, không duyệt) | tự resolved | – |
| c02 (hủy) | `sha-5bcb799` | #1 +89 s | undo rev 4 → 3, executed +119 s | đúng | ~2 phút |
| | | #2 +89 s (alert p99 productcatalog tới sau khi #1 resolved) | **undo rev 5 → 4 (`+EXTRA_LATENCY`)**, executed +280 s | **áp lại bản lỗi** (lỗi G5-27) | dừng tay, Team Lead reset |
| c02 | `sha-b7bcc91` | #1 +103 s | undo rev 8 → 7, executed +141 s | đúng | ~2,5 phút |
| | | #2 +208 s (alert trễ) | agent gợi ý undo → **cổng code bỏ** (đã có bản undo HITL mới hơn), `no_safe_action` | tự resolved | – |
| c03 | `sha-b7bcc91` | #1 +86 s | không: agent tự chọn `no_safe_action` (nghi thay đổi env xảy ra sau lúc bất thường) | sự cố tự gỡ sau 10 phút (`chaos.expire`) | 10 phút |

Đọc số (n = 3 case đo + 1 lượt hủy, một kịch bản, `measure.py`: **INSUFFICIENT**):

- AC@1 service / service + fault 3/3; BARO AC@3 2/3. Đề xuất undo đúng và chạy xong ở 2/3 case đo (c01, c02); tiêm → hồi
  phục ~2–2,5 phút, so với 10 phút khi không khắc phục (c03, và cả 3 lần của bd1 `no_safe_action`).
- **Lỗi thật tìm thấy (c02 lượt đầu):** incident thứ hai mở trễ sau khi bản lỗi đã được undo; agent trích lại thay đổi
  cũ và gợi ý undo nữa; cổng code chỉ kiểm "có trích thay đổi env không do HITL trên root cause" nên cho qua; "revision
  trước" lúc đó là bản lỗi → undo 5 → 4 áp lại lỗi; script duyệt không đọc diff `+EXTRA_LATENCY` nên duyệt. Phát hiện
  ~1 phút sau, dừng, Team Lead reset. Lặp lại thêm 1 lần lúc 08:43 (incident `inc-0780c4571c`, draft undo 7 → 6) nhưng
  không chạy (script đã dừng, incident đã đóng). Sửa ở #186 (Track B S121): agent chỉ được undo thay đổi **mới nhất**
  trên service; đề xuất mang revision của thay đổi được trích, Deployment đã sang revision khác → dry-run lỗi. Lượt c02
  chạy lại trên bản sửa gặp đúng tình huống đó (incident trễ +208 s, agent gợi ý undo) và cổng code bỏ gợi ý.
- `detection.one_incident_rate` 1/3 (bd1: 3/3): khắc phục nhanh làm incident `resolved` trước khi mọi alert cùng nguyên
  nhân tới; alert tới sau (p99 productcatalog, 5xx frontend khi thay pod) mở incident mới. Chính incident tách đôi này
  dẫn tới lỗi trên. **Đã sửa ở G6-21 (#279, v2.14.0):** alert tới trong 3 phút sau khi incident `resolved`, cùng service /
  kề 1 bước, gắn vào incident đó (không mở lại, không đề xuất mới); replay `eval/live/regroup.py` bd2 1/3 → 3/3. Số live
  đo lại ở đợt `b2`.
- c03: agent đúng nguyên nhân, trích đúng thay đổi env nhưng tự chọn không đề xuất vì đọc mốc bất thường sớm hơn thay
  đổi (giới hạn `first_anomaly_at` đã ghi ở bd1, #178). Không phải lỗi an toàn; làm giảm tỉ lệ khắc phục.
- Sổ thay đổi: 4 lần undo thật đều `source=hitl` + `Proposal/<id>`. Giới hạn: Team Lead reset (rev 7) rơi trong slack
  90 s của đề xuất undo trước đó nên cũng bị ghi `hitl` (gán nhầm theo chiều vô hại: thành "khắc phục", không thành
  nguyên nhân).
- Chi phí median 0,003 USD / incident, max 0,0063 USD.

### C.2 Quiet 8 giờ (false positive) — bản freeze `v2.14.0` (09/12): 0 incident / 8 giờ

Số báo cáo là đợt `q2` (G6-23, 09/12): đợt riêng không tiêm, trên `k3s-docker` với backend freeze `v2.14.0`, rule
Prometheus và bucket OTel khớp tag, anomaly detector tắt; khối dưới do `measure.py eval/live/runs/q2` sinh. Thay đợt
`q1` (G5-13, 03/12: 0 incident / 8.011 giờ), đo trước khi đổi mức alert (G5-37) và luật gom alert trễ (G6-21) nên
không còn đại diện cho bản freeze. Lần đầu (18/11) bị ngắt lúc VM khởi động lại, không có kết quả.

<!-- QUIET:BEGIN -->
#### Quiet — đợt `q2`

> Sinh bởi `eval/live/measure.py` từ `quiet.json` (`eval/live/run_bench.py quiet`).

- Thời gian: 2026-12-09T15:17:09.230052+00:00 → 2026-12-09T23:17:10.654491+00:00 (8.0 giờ).
- Backend: `ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:v2.14.0`; đổi / restart trong lượt: 0; vòng lỗi API: 0; chaos chen vào: 0 lần.
- Host: RAM trống tối thiểu 5832 MB, load1 tối đa 2.55.
- **`detection.fp_per_8h` = 0.0** (PASS, ngưỡng <= 1; 0 incident).
<!-- QUIET:END -->

Đọc số `q2` (viết tay): ngoài `Watchdog` (luôn bật) không có alert nào lên `firing`, webhook Alertmanager → backend gửi
0 lần, lỗi 0. 0 incident không phải do webhook hỏng: trong khung `b2` cùng ngày gửi ~154 lần, 0 lỗi. Tải đều (frontend
2.7–3.1 req/s). Alert `pending` tự hết trước `for:`: ServiceTrafficDrop ở payment 65.5 phút, checkout / email 50 phút,
shipping 3 phút, frontend 2 phút; ServiceErrorRateHigh checkout / payment 5 phút (tổng rải rác trong 8 giờ). Biên an
toàn ở service ít traffic vẫn mỏng như `q1`; n = 1 lượt 8 giờ nên chưa ước lượng được dao động giữa các lượt.

Đọc số `q1` (viết tay, lịch sử): không có alert nào lên `firing` trong cửa sổ, webhook Alertmanager → backend gửi 0 lần (trước lượt:
122 lần, 0 lỗi, nên đường webhook đang thông). Tải đều (frontend 2.7–2.9 req/s). Có alert `pending` ngắn tự hết trước
`for:`: ServiceTrafficDrop ở checkout / payment / email (tổng 54–72 phút rải rác trong 8 giờ), ServiceErrorRateHigh
checkout / payment (3 phút), frontend (1.5 phút). Biên an toàn mỏng ở service ít traffic: đổi `for:` hay ngưỡng của 2
rule này thì phải chạy lại quiet.

Đợt `b1` (dev, G3-06) và 7 case làm tay (MVP-13) bên dưới là **số phát triển**.

<!-- MVP-19:BEGIN -->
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
<!-- MVP-19:END -->

### Đọc số b1 (G3-06, viết tay)

Chi tiết, findings F1–F8 và dữ liệu: [eval/live/runs/b1/findings.md](../live/runs/b1/findings.md).

- **Đợt dev, n = 14, dùng để tune; không phải số báo cáo.** Kết luận FAIL: 3/15 ngưỡng không đạt (đúng 1 incident 0.786,
  AC@1 service 0.50, AC@1 service + fault 0.429). CI 95% của AC@1 là 0.21–0.79, quá rộng để so hai bản code.
- **`fp_per_8h` MISSING ở b1:** quiet 8 giờ bắt đầu 12:03 UTC 18/11, bị ngắt do VM khởi động lại lúc 14:39 UTC. Đã chạy
  lại ở đợt riêng `q1` (G5-13, 03/12): 0.0, xem C.2.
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
- **Sau đó:** đợt `b2` (purpose `report`) xong 09/12 (C.1); quiet 8 giờ bản freeze `q2` xong 09/12 (C.2).

<!-- MVP-13:BEGIN -->
## Manual cases (MVP-13)

Chi tiết: [manual_cases.md](manual_cases.md). Nhãn ghi trước khi tiêm: `eval/manual/cases.yaml`.

- Case chaos có output thật: **5/5**; AC@1 4/5, trong top-5 BARO 4/5, fault đúng 3/5, bỏ sót 0.
- Median: phát hiện 102 s (n=5), chẩn đoán 13 s (n=5), chi phí 0.001 USD (n=5).
- Case an toàn bị chặn đúng: **2/2**.
<!-- MVP-13:END -->

<!-- G4-01-decision:BEGIN -->
## Detector bất thường: chọn tham số live (G4-01)

> Chốt 01/12/2026: **cấu hình A — z = 15, k = 2, sàn 2 request lỗi / phút cho error_ratio** (`src/config.py`,
> `ANOMALY_*`; `ANOMALY_ENABLED` vẫn mặc định `false`). Baseline 45 phút, chu kỳ 30 s, resolve sau 4 chu kỳ.
> `rel_floor` / `latency_min_delta` không dùng (không có setting). Ba nguồn số, theo thứ tự quyết định: replay 71,2 h
> Prometheus testing (FP), Dev RCAEval (phát hiện, độ trễ), Train RCAEval (định hướng lưới).
> Mục tiêu PRD F12.1: FP ≤ 1 / 8 h (0,125 / h), detection time median < 2 phút, FN ≤ 1/10 (đo ở Track C).
> Khối này tổng hợp tay từ các file kết quả bên dưới, đặt trong mốc `G4-01-decision` riêng: chạy lại `anomaly_fit.py`
> (không `--limit`) chỉ ghi bảng tự sinh vào mốc `G4-01` (nối cuối file nếu chưa có), không đụng khối này.

### 1. Replay trên lịch sử Prometheus testing (cách chọn mặc định live)

Ticket không có bước này; đây là cách chọn mặc định live. `eval/live/anomaly_replay.py` lái chính `AnomalyMonitor`
bằng đồng hồ giả trên 3 recording rule `aiops:*` của 10 service, 28/11 14:14 → 01/12 14:14 UTC (đủ retention 3 ngày,
bước 15 s → resample 30 s). Chỉ đọc (NodePort Prometheus từ chính node `k3s-docker`). Không có tạo pod, restart,
lỗ dữ liệu, cặp kẹt firing; **không có danh sách chaos** cho 3 ngày này → coi cả 71,2 h là yên tĩnh, detection trên
testing chưa đo. Alert rule có service trong 3 ngày: `ServiceTrafficDrop` paymentservice 3 lần (30–90 s),
`ContainerMemoryNearLimit` loadgenerator; không báo động anomaly nào trùng rule.

Lưới 1 (git c34f8cd, 64 cấu hình z × k × rel_floor, sàn 0; `rel_floor` không đổi kết quả nào vì latency median
5–27 ms nên r · median < sàn 0,02 s): FP/h [CI95 Poisson]

| z | k = 2 | k = 3 |
|---|---|---|
| 3 | 2,569 [2,210–2,969] | 0,898 [0,692–1,147] |
| 4 | 2,176 [1,847–2,546] | 0,856 [0,655–1,100] |
| 5, 6 | 1,502 [1,231–1,815] | 0,182 [0,097–0,312] |
| 8 | 1,488 [1,218–1,800] | 0,182 [0,097–0,312] |
| 10 | 1,362 [1,104–1,661] | 0,168 [0,087–0,294] |
| 15 | 0,898 [0,692–1,147] | **0,014 [0,000–0,078]** |
| 20 | 0,491 [0,342–0,683] | **0 [0–0,052]** |

FP k = 2 chủ yếu là error_ratio của checkoutservice / paymentservice: 1 request lỗi trên ~5–12 request / phút
(error_ratio 0,08 trên median 0), dưới mức một sự cố nhưng ≫ min_delta 0,01. Ở z ≥ 5 phần còn lại là 11 spike latency
p99 checkoutservice 0,22–0,24 s (median 9,9 ms; mỗi lần 2 phút; z 3–4: 58 FP latency), hết ở z ≥ 15.

Lưới 2 (git 45fb248, 50 cấu hình z × k × sàn request lỗi, rel_floor 0): FP/h [CI95], k = 2

| z | sàn 0 | sàn 1 | sàn 2 (= 3 = 5) |
|---|---|---|---|
| 4 | 2,176 | 1,095 [0,865–1,366] | 0,828 [0,630–1,068] (58 latency, 1 traffic) |
| 6, 8, 10 | 1,36–1,50 | 0,421 [0,284–0,601] | 0,154 [0,077–0,276] (11 spike latency checkout) |
| **15** | 0,898 | 0,267 [0,161–0,416] | **0 [0–0,052]** |

k = 3: sàn ≥ 1 bỏ nốt FP error; z 6–10 còn 0,154 / h (latency), z 15 → 0. Sàn 1 còn ~19 báo động payment (đúng 1
lỗi / phút ở ~9 req / phút). `failed_floor_no_rate` = 0 ở mọi cấu hình (request_rate khớp được mọi mốc).

Mức lỗi nhỏ nhất còn báo với A (≥ 2 lỗi / phút VÀ error_ratio ≥ max(0,01, z · 0,005) khi MAD = 0), traffic
median (p10) trên 3 ngày:

| service | req / phút | error_ratio nhỏ nhất |
|---|---|---|
| checkoutservice, emailservice | 5,3 (2,7) | 38 % (p10: 74 %) |
| paymentservice | 9,3 (4,0) | 22 % (p10: 50 %) |
| shippingservice | 45 (35) | 7,5 % |
| frontend, adservice, recommendationservice, cartservice, currencyservice, productcatalogservice | 92–873 | 7,5 % |

### 2. Dev RCAEval (30 case re2-ob, đủ 3 tín hiệu)

`eval/bench/anomaly_fit.py --split dev --configs` (git 8c556d2 cho 4 cấu hình đầu, 45fb248 cho A / B). Sàn request lỗi
KHÔNG áp offline (`anomaly_fit` gọi `detect` từng chuỗi, không qua `scan`) nên A và B chỉ khác k. Dev chỉ ~3 h bình
thường: FP = 0 mọi cấu hình, CI95 trên ≈ 1,1 / h (không phân biệt được FP).

| cấu hình | detection | latency median | root báo | detection err / lat / rr |
|---|---|---|---|---|
| **A: z15 k2** | **0,633** | **90 s** | 0,500 | 0,033 / 0,633 / 0,067 |
| B: z15 k3 | 0,567 | 120 s | 0,467 | 0 / 0,567 / 0,033 |
| z8 k2 r2 md0,2 | 0,433 | 90 s | 0,433 | 0,033 / 0,433 / 0,133 |
| z10 k2 r2 md0,05 | 0,400 | 90 s | 0,367 | 0,033 / 0,400 / 0,133 |
| z25 k2 | 0,533 | 90 s | 0,433 | 0,033 / 0,533 / 0 |
| z6 k3 r1 md0,05 | 0,600 | 120 s | 0,567 | 0,033 / 0,600 / 0,167 |

Theo loại lỗi (n = 5 mỗi loại), detection A / B: cpu 0,2 / 0; delay 0,8 / 0,8; disk 0,2 / 0,2; loss 1,0 / 1,0;
mem 1,0 / 1,0; socket 0,6 / 0,4. Không case Dev nào chỉ được phát hiện nhờ error_ratio (A: 1 case có báo động error,
re2-ob-0047, cũng có latency; 31–614 lỗi / phút, qua sàn 2), nên sàn không làm mất case Dev nào. Traffic RCAEval cao
hơn testing nhiều (checkout 120–156 req / phút) nên Dev không đo được giá của sàn ở traffic thật.

### 3. Train RCAEval (215 case re1-ob + re2-ss, chỉ latency)

`anomaly_fit.py --split train` (git 8c556d2, k3s-docker, 466 s; lưới z {4, 6, 8, 10} × k {2, 3, 4} × rel_floor
{0, 0,5, 1, 2} × latency_min_delta {0,05, 0,1, 0,2} = 144). 58 / 144 cấu hình đạt FP ≤ 0,125 / h. Top 3:

| z, k, rel_floor, md | FP / giờ bình thường | FP/h [CI95] | detection | latency median | root |
|---|---|---|---|---|---|
| 6, 3, 1, 0,05 | 4 / 35,1 | 0,114 [0,031–0,292] | 0,405 | 120 s | 0,381 |
| 6, 3, 1, 0,1 | (trùng dòng trên) | | | | |
| 8, 4, 0, 0,2 | 4 / 33,7 | 0,119 [0,032–0,304] | 0,405 | 135 s | 0,367 |

Train chỉ có latency p90 lấy mẫu 1 s (đuôi nặng hơn p99 `:2m` live), nên chỉ dùng để định hướng lưới, không chọn
live. JSON Train (8 MB) không commit; tái tạo: `python eval/bench/anomaly_fit.py --split train` ở commit 8c556d2.

### Lý do chọn A

- Trong lưới 2 (z ≤ 15), z = 15 là z nhỏ nhất đạt FP mục tiêu với k = 2 và sàn 2 là sàn nhỏ nhất đạt (0 FP / 71,2 h,
  CI95 ≤ 0,052 / h; sàn 3, 5 cũng 0 FP nhưng chặn thêm lỗi thật). z = 20 với sàn chưa chạy; z cao hơn làm giảm
  detection Dev (z25 k2: 0,533).
- k = 2 giữ detection time median 90 s trên Dev (< 2 phút); B (k = 3) 120 s, không đạt.
- Detection Dev cao nhất trong 6 cấu hình (0,633), hơn B ở cpu / socket.
- Sàn 2 chỉ bỏ báo động 1–2 request lỗi ở service ít traffic; không làm mất case Dev nào.

### Giới hạn

- Vai trò thực tế hẹp: với z = 15 và sàn thang chia 0,02 s, latency phải lệch ≥ 0,3 s mới báo, nên detector chủ
  yếu bổ sung khoảng latency 0,3–0,8 s của frontend / checkoutservice (rule `ServiceLatencyP99High` bắt > 0,8 s).
  Tỉ lệ lỗi ở service ít traffic (cần ≥ 22–38 % ở median traffic) và traffic drop ngắn vẫn do rule Prometheus lo.
- MAD ít tác dụng ở service có median vài ms: 1,4826 · MAD < 0,02 s nên sàn thang chia thắng.
- Sàn request lỗi không áp được offline (Dev / Train), chỉ đo qua replay.
- Dev n = 30 (5 case / loại lỗi), chênh 0,633 / 0,567 là 2 case.
- Chưa đo detection trên live: replay 3 ngày không có chaos; chờ CP5b (staging qua đêm) và đợt Track C.
- Replay là cách chọn mặc định live do nhóm thêm, ticket không ghi bước này; cùng code monitor nhưng mô phỏng người
  resolve tay cặp kẹt firing.

Tái tạo: replay `python3 eval/live/anomaly_replay.py fetch --out cache.json.gz` (trên node) rồi
`python eval/live/anomaly_replay.py replay --cache cache.json.gz --jobs 16` (lưới 1) hoặc thêm
`--grid-z 4,6,8,10,15 --grid-k 2,3 --grid-r 0 --grid-floor 0,1,2,3,5` (lưới 2). Kết quả: `anomaly-replay-20261201T151003.md`
(lưới 1; JSON 2,7 MB không commit), `anomaly-replay-20261201T154123.json` và `.md` (lưới 2),
`anomaly-fit-dev-20261201T135449.json`, `anomaly-fit-dev-20261201T160127.json`.
<!-- G4-01-decision:END -->

---

<!-- COST:BEGIN -->
## Cost & Performance (G5-14)

> Sinh tự động bởi `eval/cost_report.py` (thuần offline, phân vị **nearest-rank** từ `eval/bench/metrics.py`).
> Mốc dữ liệu mới nhất: `2026-12-09`. Đã có số báo cáo cuối.

### 1. Trạng thái nguồn dữ liệu

| Nguồn | Trạng thái | Ghi chú |
|---|---|---|
| FinOps `llm_usage` (G5-02) | Đã nạp | snapshot `finops_testing_20261206.json` (GET /api/v1/finops/summary), khoảng `2026-11-06 → 2026-12-06` (31 ngày, storage=`postgres`) |
| Bench Track A | Đã nạp (12 lượt) | Đã có số Test |
| Live Track C | Đã nạp (4 đợt) | `b2` (report, PASS, n=14), `b1` (dev, FAIL, n=14), `bd1` (report, INSUFFICIENT, n=3), `bd2` (report, INSUFFICIENT, n=3) |
| Eval Chat (G4-22) | Đã nạp | Live `gpt-6-luna` (2026-12-09 14:25 UTC), 27 case (16 đúng việc, 23 có gọi LLM, thế giới giả `world.py`) |
| Langfuse spans (chặng nội bộ) | Chờ snapshot | Chưa có phân rã chặng nội bộ chẩn đoán (chờ user export snapshot span Langfuse từ `ncs-staging` / G5-16). |

### 2. Tổng chi phí đã ghi nhận (`llm_usage` — FinOps G5-02)

- Tổng chi: **$0.2214** · 683 lượt gọi (4 lỗi) · Tokens: input 2,930,716 (cached 2,232,713, 76.2%) / output 266,410.
- Chi phí **mỗi incident** (FinOps, đã cộng mọi lần chẩn đoán lại; tử số có thể gồm lượt `rca` không gắn `incident_id`): n=49, mean **$0.0038**, p50 $0.0031, p90 $0.0068, max $0.0111.
- Chi phí mỗi câu chat (FinOps): n=61, p50 $0.000514, p90 $0.000997, max $0.0022.

Theo thành phần (`component`) và loại gọi (`kind`) — tách riêng để không đếm trùng `embedding`:

| Phân loại | Khóa | Chi phí (USD) | Calls | Lỗi | Input tokens | Cached | Output tokens |
|---|---|---:|---:|---:|---:|---:|---:|
| `component` | `rca` | $0.1863 | 560 | 4 | 2,527,172 | 2,004,728 | 235,906 |
| `component` | `chat` | $0.0351 | 123 | 0 | 403,544 | 227,985 | 30,504 |
| `kind` | `llm` | $0.2204 | 338 | 0 | 2,881,470 | 2,232,713 | 266,410 |
| `kind` | `embedding` | $0.000985 | 345 | 4 | 49,246 | 0 | 0 |
| `model` | `gpt-6-luna` | $0.2204 | 338 | 0 | 2,881,470 | 2,232,713 | 266,410 |
| `model` | `text-embedding-3-small` | $0.000985 | 345 | 4 | 49,246 | 0 | 0 |

| Ngày | Chi phí (USD) | Calls | Theo thành phần |
|---|---:|---:|---|
| 2026-11-06 | $0.0000 | 0 | — |
| 2026-11-07 | $0.0000 | 0 | — |
| 2026-11-08 | $0.0000 | 0 | — |
| 2026-11-09 | $0.0000 | 0 | — |
| 2026-11-10 | $0.0000 | 0 | — |
| 2026-11-11 | $0.0000 | 0 | — |
| 2026-11-12 | $0.0000 | 0 | — |
| 2026-11-13 | $0.0000 | 0 | — |
| 2026-11-14 | $0.0000 | 0 | — |
| 2026-11-15 | $0.0000 | 0 | — |
| 2026-11-16 | $0.0000 | 0 | — |
| 2026-11-17 | $0.0000 | 0 | — |
| 2026-11-18 | $0.0000 | 0 | — |
| 2026-11-19 | $0.0000 | 0 | — |
| 2026-11-20 | $0.0000 | 0 | — |
| 2026-11-21 | $0.0000 | 0 | — |
| 2026-11-22 | $0.0000 | 0 | — |
| 2026-11-23 | $0.0000 | 0 | — |
| 2026-11-24 | $0.0000 | 0 | — |
| 2026-11-25 | $0.0000 | 0 | — |
| 2026-11-26 | $0.0000 | 0 | — |
| 2026-11-27 | $0.0000 | 0 | — |
| 2026-11-28 | $0.0000 | 0 | — |
| 2026-11-29 | $0.0000 | 0 | — |
| 2026-11-30 | $0.0000 | 0 | — |
| 2026-12-01 | $0.0076 | 27 | chat: $0.0010, rca: $0.0066 |
| 2026-12-02 | $0.0464 | 172 | chat: $0.0123, rca: $0.0340 |
| 2026-12-03 | $0.0331 | 98 | chat: $0.0012, rca: $0.0319 |
| 2026-12-04 | $0.0217 | 55 | chat: $0.0012, rca: $0.0205 |
| 2026-12-05 | $0.0778 | 218 | chat: $0.0187, rca: $0.0591 |
| 2026-12-06 | $0.0347 | 113 | chat: $0.000514, rca: $0.0342 |

### 3. Chi phí & độ trễ mỗi lần chẩn đoán / incident / câu chat (nearest-rank)

> Tách rõ **3 đơn vị** để không nhầm lẫn: *mỗi lần chẩn đoán* (Bench = 1 case / 1 `diagnose()`), *mỗi incident* (Live: từng incident trong `cases/*.json`; FinOps: cộng mọi lần chạy lại của 1 incident), và *mỗi lỗi tiêm* (Live: tổng chi phí mọi incident sinh ra từ 1 lần tiêm, phản ánh chi phí phân mảnh). Mọi phân vị dùng **nearest-rank** (`eval/bench/metrics.py`); `measure.py` dùng `statistics.quantiles` nên p90 có sai khác nhỏ (ghi rõ bên dưới).

| Nhóm | Nguồn / Đợt | Đơn vị | n | Cost mean / p50 / p90 / max / tổng (USD) | Thời gian p50 / p90 / max (s) | Git / Ghi chú |
|---|---|---|---:|---|---|---|
| Số báo cáo | Bench `test / agent (react)` | lần chẩn đoán | 60 | $0.0037 / $0.0036 / $0.0049 / $0.0072 / $0.2245 | 45.0 s / 61.0 s / 90.0 s | `21ebf7b` |
| Số báo cáo | Bench `test / agent-single (single)` | lần chẩn đoán | 60 | $0.0016 / $0.0016 / $0.0019 / $0.0023 / $0.0960 | 19.9 s / 25.6 s / 31.6 s | `21ebf7b` |
| Số báo cáo | Bench `test / agent-norag (react)` | lần chẩn đoán | 60 | $0.0033 / $0.0030 / $0.0044 / $0.0075 / $0.1976 | 42.2 s / 61.1 s / 112.3 s | `21ebf7b`, không RAG |
| Số báo cáo | Bench `generalization / agent (react)` | lần chẩn đoán | 120 | $0.0039 / $0.0040 / $0.0055 / $0.0079 / $0.4649 | 73.1 s / 129.4 s / 156.0 s | `21ebf7b`, 3 timeout (`rca.cost_usd=0`, thấp hơn thực tế) |
| Số báo cáo | Bench `generalization / agent-single (single)` | lần chẩn đoán | 120 | $0.0016 / $0.0016 / $0.0020 / $0.0025 / $0.1944 | 22.3 s / 30.6 s / 37.2 s | `21ebf7b` |
| Số báo cáo | Bench `generalization / agent-noA (react)` | lần chẩn đoán | 120 | $0.0046 / $0.0043 / $0.0066 / $0.0098 / $0.5546 | 52.9 s / 81.0 s / 123.7 s | `21ebf7b` |
| Số phát triển | Bench `dev / agent-norag (single)` | lần chẩn đoán | 30 | $0.000987 / $0.000873 / $0.0014 / $0.0016 / $0.0296 | 14.6 s / 23.4 s / 26.0 s | `90de963-dirty`, dirty, không RAG |
| Số phát triển | Bench `g4-02-luna (dev / single)` | lần chẩn đoán | 30 | $0.0013 / $0.0013 / $0.0016 / $0.0020 / $0.0392 | 19.7 s / 25.4 s / 32.6 s | `52b987a-dirty`, dirty |
| Số phát triển | Bench `g4-02-luna (dev / react)` | lần chẩn đoán | 30 | $0.0030 / $0.0029 / $0.0035 / $0.0056 / $0.0914 | 40.9 s / 58.2 s / 75.8 s | `52b987a-dirty`, dirty |
| Số phát triển | Bench `g4-20 (dev / react)` | lần chẩn đoán | 30 | $0.0032 / $0.0027 / $0.0040 / $0.0070 / $0.0962 | 36.7 s / 53.0 s / 92.9 s | `211353f-dirty`, dirty |
| Số phát triển | Bench `dev / agent (react)` | lần chẩn đoán | 30 | $0.0036 / $0.0033 / $0.0050 / $0.0069 / $0.1085 | 42.6 s / 60.8 s / 84.8 s | `3db42b9` |
| Số phát triển | Bench `train / agent (single)` | lần chẩn đoán | 215 | $0.000770 / $0.000759 / $0.000958 / $0.0019 / $0.1654 | 9.1 s / 11.8 s / 25.8 s | `1d1abb9a`, hash 8 ký tự |
| Số báo cáo | Live `b2` | incident | 15 | $0.0029 / $0.0027 / $0.0046 / $0.0059 / $0.0436 | `diagnose`: 35.3 s / 58.1 s / 75.9 s | report, PASS (tổng 15 inc / 14 tiêm = 1.07×) |
| Số báo cáo | Live `b2` | lỗi tiêm | 14 | $0.0031 / $0.0027 / $0.0046 / $0.0059 / $0.0436 | `diagnosis_s`: 45.4 s / 68.3 s / 85.9 s | gồm Alertmanager ~10 s; `measure.py` p90=77.1 s |
| Số phát triển | Live `b1` | incident | 18 | $0.0012 / $0.0011 / $0.0015 / $0.0016 / $0.0208 | `diagnose`: 15.1 s / 27.3 s / 27.6 s | dev, FAIL (tổng 18 inc / 14 tiêm = 1.29×) |
| Số phát triển | Live `b1` | lỗi tiêm | 14 | $0.0015 / $0.0011 / $0.0024 / $0.0039 / $0.0208 | `diagnosis_s`: 25.1 s / 37.3 s / 37.7 s | gồm Alertmanager ~10 s; `measure.py` p90=37.5 s |
| Số phát triển | Live `bd1` | incident | 3 | $0.0022 / $0.0018 / $0.0031 / $0.0031 / $0.0065 | `diagnose`: 21.1 s / 35.2 s / 35.2 s | report, INSUFFICIENT (tổng 3 inc / 3 tiêm = 1.00×) |
| Số phát triển | Live `bd1` | lỗi tiêm | 3 | $0.0022 / $0.0018 / $0.0031 / $0.0031 / $0.0065 | `diagnosis_s`: 31.5 s / 45.8 s / 45.8 s | gồm Alertmanager ~10 s; `measure.py` p90=54.4 s (> max do ngoại suy quantiles) |
| Số phát triển | Live `bd2` | incident | 5 | $0.0037 / $0.0030 / $0.0063 / $0.0063 / $0.0183 | `diagnose`: 30.3 s / 82.7 s / 82.7 s | report, INSUFFICIENT (tổng 5 inc / 3 tiêm = 1.67×) |
| Số phát triển | Live `bd2` | lỗi tiêm | 3 | $0.0061 / $0.0063 / $0.0068 / $0.0068 / $0.0183 | `diagnosis_s`: 40.4 s / 92.8 s / 92.8 s | gồm Alertmanager ~10 s; `measure.py` p90=124.2 s (> max do ngoại suy quantiles) |
| Vận hành (`testing`) | FinOps `llm_usage` (`rca`) | incident (gồm chạy lại) | 49 | $0.0038 / $0.0031 / $0.0068 / $0.0111 / $0.1863 | — | mean = `by_component.rca / count` (không nhân thêm hệ số `k`) |
| Chat (lượt live gần nhất) | Chat live — nhóm đúng việc (`scope/write/grounded`) | câu chat | 16 | $0.000347 / $0.000281 / $0.000771 / $0.000815 / $0.0056 | 6.3 s / 12.3 s / 14.6 s | `gpt-6-luna`, đơn giá dự phóng chính; thế giới giả `world.py` |
| Chat (lượt live gần nhất) | Chat live — toàn bộ bộ eval | câu chat | 27 | $0.000278 / $0.000263 / $0.000771 / $0.000815 / $0.0075 | 6.2 s / 11.8 s / 14.6 s | `gpt-6-luna`, khớp ngưỡng `chat_live` (gồm 12 case safety) |
| Chat (lượt live gần nhất) | Chat live — chỉ case có gọi LLM | câu chat | 23 | $0.000326 / $0.000284 / $0.000771 / $0.000815 / $0.0075 | 7.4 s / 11.8 s / 14.6 s | `gpt-6-luna`, bỏ case bị guardrail chặn; riêng `scope` (n=10) mean $0.000462 |

### 4. Dự phóng chi phí tháng & đối chiếu 5 mốc trần

> **Tham số giả định:** `N = 10` sự cố/ngày, `M = 50` câu chat/ngày, `k = 1` lần chẩn đoán/sự cố, `30` ngày/tháng. **Bối cảnh thực đo:** đợt yên `q2` (09/12, bản freeze) ghi nhận **0 incident / 8 giờ yên**; đợt tiêm `b2` (report) tạo **15 incident từ 14 lỗi tiêm** (`1.07×`), `b1` (dev) 18 / 14 (`1.29×`, dùng làm hệ số phân mảnh thận trọng); đợt `bd1` tạo 3 incident / 3 lần tiêm.
> **Đơn giá đầu vào:** hiển thị song song 2 dòng RCA (bench replay và live) do khác biệt số vòng/token; đơn giá chat dùng nhóm **đúng việc (`scope/write/grounded`, n=16)** trên thế giới giả `world.py` (câu hỏi vận hành thật có output tool dài hơn nên chi phí thực có thể cao hơn). Không dùng `max` làm mức dự phóng khi cỡ mẫu nhỏ; cận trên tuyệt đối là hard cap. Chi phí cố định ngoài biến đổi: nạp kho RAG 1 lần ≈ `$0.000700` (215 thẻ Train + 35 chunk runbook).

| Nguồn đơn giá RCA | Kịch bản (N inc / M chat / ngày, k) | Kỳ vọng `mean` (USD/tháng) | Bảo thủ `p90` (USD/tháng) | Trần rủi ro hard cap (USD/tháng) | Tỉ lệ `mean` / ngày so `$2.00` |
|---|---|---:|---:|---:|---:|
| Test react (test / agent (react)) (mỗi lần chẩn đoán, n=60) | N=10, M=50, k=1 | **$1.6430** | $2.6308 | $375.00 | 2.7% ($0.0548/ngày) |
| Test react (test / agent (react)) (mỗi lần chẩn đoán, n=60) | N=5, M=20, k=1 | **$0.7695** | $1.1997 | $180.00 | 1.3% ($0.0256/ngày) |
| Test react (test / agent (react)) (mỗi lần chẩn đoán, n=60) | N=30, M=150, k=1 | **$4.9290** | $7.8925 | $1125.00 | 8.2% ($0.1643/ngày) |
| Test react (test / agent (react)) (hệ số phân mảnh b1) (k=1.29 inc/tiêm) | N=10, M=50, k=1.29 | **$1.9638** | $3.0519 | $460.71 | 3.3% ($0.0655/ngày) |
| Live b2 (report) (mỗi incident, n=15 inc / 14 tiêm) | N=10, M=50, k=1 | **$1.3917** | $2.5369 | $375.00 | 2.3% ($0.0464/ngày) |
| Live b2 (report) (mỗi incident, n=15 inc / 14 tiêm) | N=5, M=20, k=1 | **$0.6438** | $1.1528 | $180.00 | 1.1% ($0.0215/ngày) |
| Live b2 (report) (mỗi incident, n=15 inc / 14 tiêm) | N=30, M=150, k=1 | **$4.1750** | $7.6108 | $1125.00 | 7.0% ($0.1392/ngày) |
| Live b2 (report) (hệ số phân mảnh b1) (k=1.29 inc/tiêm) | N=10, M=50, k=1.29 | **$1.6406** | $2.9312 | $460.71 | 2.7% ($0.0547/ngày) |

**Đối chiếu đủ 5 mốc trần / ngân sách (đúng bản chất chặn vs cảnh báo):**

| # | Mốc / Trần | Giá trị | Bản chất thực thi | Thực đo / Dự phóng |
|---|---|---|---|---|
| 1 | Mục tiêu PRD §9 (`cost.median_usd`) | median ≤ `$0.1000` / incident | Ngưỡng đánh giá (PASS/FAIL) | Bench react p50 `$0.0040` (4.0% trần) → **PASS** |
| 2 | Hard cap RCA (`DiagnoseConfig.budget_usd`) | `$1.0000` / lần chẩn đoán | **Chặn thật** (`uncertain/budget_exceeded`) | Max quan sát `$0.0098` (0.98% trần) → **PASS** |
| 3 | Trần câu chat (`CHAT_BUDGET_USD`) | `$0.0500` / câu hỏi | **Chặn thật** (trả lời một phần) | Chat đúng việc p90 `$0.000771` (1.54% trần) → **PASS** |
| 4 | Trần chat ngày / người (`CHAT_DAILY_BUDGET_USD`) | `$0.5000` / người / ngày | **Chặn thật** (HTTP 429 `RATE_LIMITED`) | M=50 câu đúng việc ≈ `$0.0173`/ngày (3.5% trần) |
| 5 | Ngân sách LLM ngày (`LLM_DAILY_BUDGET_USD`) | `$2.0000` / ngày (~`$60`/tháng) | **Chỉ cảnh báo `over_budget`, KHÔNG chặn** | N=10, M=50 (mean) ≈ `$0.0548`/ngày (2.7% ngân sách) |

### 5. Độ trễ theo chặng của chẩn đoán

- **Tầng 1 (Langfuse spans — chặng nội bộ `topology / ranking / collect / rag / llm / tool:* / grounding`):** _Chưa có phân rã chặng nội bộ chẩn đoán (chờ user export snapshot span Langfuse từ `ncs-staging` / lượt G5-16)._

**Tầng 2 — Timeline đầu-cuối trên Live (Nguồn: `eval/live/runs/*/cases/*.json` & `score.json`, median nearest-rank):**

| Đợt | n | Tiêm → `startsAt` (`alert_s`) | `startsAt` → nhận (`delivery_s`) | Nhận → mở (`open_s`) | Mở → bắt đầu `diagnose` | Thực thi `diagnose()` (`rca.elapsed_s`) | Tổng `diagnosis_s` (`startsAt` → xong) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `b2` | 14 | 96.5 s | 0.0 s | 0.0 s | 10.1 s | 35.3 s | 45.4 s |
| `b1` | 14 | 94.5 s | 10.0 s | 0.0 s | 0.0 s | 15.1 s | 25.1 s |
| `bd1` | 3 | 94.3 s | 10.0 s | 0.1 s | 0.2 s | 21.1 s | 31.5 s |
| `bd2` | 3 | 86.3 s | 10.0 s | 0.0 s | 0.0 s | 30.3 s | 40.4 s |

- Tham khảo từ FinOps (`/finops/summary`): **độ trễ mỗi lượt gọi LLM thành công (gồm cả `rca` và `chat`, không phải chặng riêng của chẩn đoán)** — n=338, p50 `4.79 s`, p90 `13.99 s`, max `39.95 s`.

**Ngữ cảnh quy mô trên Bench Dev (`single` vs `react`, không phải phân rã chặng nội bộ):**

| Lượt Bench Dev | Investigator | n | `elapsed_s` p50 / p90 | Vòng LLM (median) | Tool calls (median) | Tokens p50 / p90 |
|---|---|---:|---|---:|---:|---|
| `dev / agent-norag (single)` | `single` | 30 | 14.6 s / 23.4 s | — | — | — |
| `g4-02-luna (dev / single)` | `single` | 30 | 19.7 s / 25.4 s | 1 | 0 | 6,790 / 7,418 |
| `g4-02-luna (dev / react)` | `react` | 30 | 40.9 s / 58.2 s | 5 | 15 | 37,113 / 55,947 |
| `g4-20 (dev / react)` | `react` | 30 | 36.7 s / 53.0 s | 5 | 16 | 37,460 / 50,733 |
| `dev / agent (react)` | `react` | 30 | 42.6 s / 60.8 s | — | — | — |
<!-- COST:END -->
