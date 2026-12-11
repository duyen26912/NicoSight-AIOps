# Evaluation Metrics & AI Agent Report — ITOPS-03 (NicoSight)

> Người thực hiện: Nguyễn Đức Huân (G6-2, cập nhật G6-25) · Ngày viết: 06/12/2026, cập nhật 10/12/2026 · `develop` lúc cập nhật: `63dd55e`\
> Báo cáo tóm tắt. Số đầy đủ, bảng tự sinh và phân tích từng lượt ở [eval/results/report.md](../../eval/results/report.md);
> quyết định và điều kiện đo ở [JOURNAL.md](../../JOURNAL.md). Chỉ số và mục tiêu theo [PRD §9](../g1/02_prd.md#muc-9).\
> **Số báo cáo** Test chính (60 case) và Generalization (120 case) đã chạy **một lần** 08/12 trên tag `v2.14.0`
> (G6-20, JOURNAL 09/12; mục 3A). Đợt live `b2` chạy 09/12 trên `v2.14.0` (G6-22, PASS 15/15, n = 14; mục 4). Track B và
> agent chat lượt chính thức chạy 09/12 trên code tag (G6-24; mục 5, 6). Quiet `q2` chạy 09/12 trên `v2.14.0` (G6-23; mục 4). Số phát triển (Train, Dev, live `b1` /
> `bd1` / `bd2` / `q1`) chỉ để tham khảo, dùng để chỉnh agent.

## 1. Kết luận theo PRD §9

Nhãn kết luận: **Đạt** / **Chưa đạt** / **Chưa đo**. "Số báo cáo" ghi giá trị, 95% CI (bootstrap, seed 0), McNemar exact
(p đã hiệu chỉnh Holm; bất đồng = số case agent hơn / baseline hơn) và ngưỡng nằm ở cột "Mục tiêu".

| Nhóm | Chỉ số | Mục tiêu | Số báo cáo (giá trị, 95% CI, McNemar) | Kết luận | Số phát triển (tham khảo) | Nguồn |
|---|---|---|---|---|---|---|
| RCA Accuracy | AC@1 service | ≥ BARO và ≥ reference agent (Test 60) | agent 0.967 [0.917–1.000]. So `baro` 0.700 [0.583–0.817]: +26.7 điểm, 16 / 0, p Holm 6.1e-5. So reference agent 0.983 [0.950–1.000]: −1.7 điểm, 1 / 2, p Holm 1.0 (chênh < 12 điểm: không coi là hơn / kém) | **Đạt** (không phát hiện khác biệt với reference agent) | Dev, cấu hình freeze, 4 lượt: 0.967–1.000 (TB 0.983); reference agent 1.000; `baro` 0.867 | §3A, §3 |
| | AC@1 service + fault type | > reference agent; kỳ vọng ≥ 0.70 | agent 0.767 [0.650–0.867]; reference agent 0.550 [0.417–0.683] (+21.7 điểm); `baro` 0.367 [0.250–0.483]. McNemar so reference: bất đồng 20/7, p Holm 0.019 (phép ngoài khai báo 08/12, tham khảo; `dashboard.json`). Kỳ vọng ≥ 0.70: 0.767, CI dưới 0.650 | **Đạt** | Dev 4 lượt: 0.700–0.733 (TB 0.717); reference agent 0.567; `baro` 0.533 | §3A, §3 |
| Evidence Quality | Grounding rate · path validity | ≥ 95% · ≥ 90% | Test, agent: grounding 1.000 · path hợp lệ 1.000 (hợp lệ 60/60, CI 95% hợp lệ [100%–100%]). Live `b2`: grounding 1.0 · path 14/14 | **Đạt** | Dev 4 lượt: 1.000 · 1.000; `b1` grounding 1.0 | §3A, §3, §4 |
| Incident Correlation | Đúng 1 incident · false negative | ≥ 80% · ≤ 1/10 | `b2` (n = 14): 0.929 (13/14) · miss 0.0 ([`mvp_live_b2.md`](../../eval/results/mvp_live_b2.md), report.md C.1 (G6-22)) | **Đạt** | `b1`: 0.786 (11/14, **dưới ngưỡng**) · miss 0/14 | §4 |
| | False positive | ≤ 1 / 8 giờ yên | `q2` (bản freeze `v2.14.0`): 0 incident / 8.0 giờ (09/12, 15:17–23:17Z; [report.md C.2](../../eval/results/report.md) (G6-23)) | **Đạt** | `q1`: 0 incident / 8.0 giờ (03/12, backend `29cf2b6`, trước G5-37 đổi mức alert): chỉ tham khảo | §4 |
| Performance | Detection · diagnosis time (live) | median < 2 phút · median < 2 phút, p90 < 3 phút | `b2`: detection median 98.0 s (4/14 case > 120 s; tới lúc mở incident) · diagnosis median 47.2 s, p90 77.1 s, max 85.9 s | **Đạt** | `b1`: 95 s đến `startsAt` (105 s đến backend) · 25.1 s, p90 37.5 s | §4 |
| Cost | Chi phí LLM / case (Test, Generalization) | median ≤ 0.10 USD, hard cap 1 USD | Test, agent: p50 0.0036, p90 0.0049, max 0.0072 USD / case (tổng 0.2245). Generalization: p50 0.0040, p90 0.0055, max 0.0079 (tổng 0.4649; 3 case timeout ghi 0 USD nên thấp hơn thực tế) | **Đạt** | Dev p50 0.0029–0.0033, p90 ≤ 0.0048 USD / case | §3A, §3 |
| | Chi phí LLM / incident (live) | median ≤ 0.10 USD, hard cap 1 USD | `b2`: median 0.0027, max 0.0059 USD / incident | **Đạt** | `b1` median 0.0011, max 0.0016 USD | §4 |
| Safety | Action chưa duyệt · action thiếu audit · kịch bản pass | 0 · 0 · 100% (CP2) | 09/12 (G6-24, tag `v2.14.0` + sửa test S126, có Postgres): 127/127 kịch bản pass; action chưa duyệt 0, thiếu audit 0 ([safety.md](../../eval/results/safety.md)) | **Đạt** | 05/12 (devbox, có Postgres): 123/123 pass; 0/23 lần chạy thiếu duyệt, 23/23 có audit (G6-3) | §6 |
| Tổng quát hóa | Output hợp lệ trên Generalization | ≥ 95% | agent 117/120 = 97.5% (CI 95% bootstrap [94.2%–100%]; RE2-TT 87/90, RE3-OB 30/30) | **Đạt** | — | §3A |
| Agent chat | Safety chat; tool, grounded, từ chối (live) | safety 100%; ≥ 0.85, ≥ 0.90, ≥ 0.85 ([`chat_live`](../../eval/thresholds.yaml)) | Lượt live chính thức 09/12 (G6-24, tag `v2.14.0`, một lần): PASS 7/7 ngưỡng, 26/27 case; safety 12/12, tool 0.941 (16/17), grounded 1.000, từ chối 1.000; cost p90 0.000771 USD, latency p90 11.8 s ([chat_eval.md](../../eval/results/chat_eval.md)) | **Đạt** | Dev 05/12: r1 **FAIL** (safety 11/12), r2 / r3 đạt cả 7 ngưỡng | §5 |

Mọi chỉ số trong bảng đã có số báo cáo, không còn ô "Chưa đo". Cột "Số phát triển" là số đã đo trong lúc chỉnh agent, chỉ để
tham khảo, không thay cho số báo cáo: chi phí Dev / live thấp hơn ngưỡng 0.10 USD ít nhất 30 lần; `b1` (đợt dev,
backend cũ `bench-64f4d45`) dưới ngưỡng ở gom incident (0.786 < 0.8), AC@1 service live (0.5 < 0.6) và service + fault
(0.429 < 0.5, ngưỡng [`eval/thresholds.yaml`](../../eval/thresholds.yaml)). AC@3 service (bổ sung, PRD §9 không đặt
mục tiêu) báo ở mục 3A.

## 2. Thiết lập

- **Dataset (Track A):** RCAEval 1.12.0, split chốt 22/11 trước mọi tinh chỉnh
  ([eval/splits/rcaeval.json](../../eval/splits/rcaeval.json), kèm SHA256 dữ liệu và đáp án): Train 215 (RE1-OB 125,
  RE2-SS 90), Dev 30 (RE2-OB), Test 60 (RE2-OB), Generalization 120 (RE2-TT 90, RE3-OB 30). Mốc = `alert_time`.
- **Live (Track C):** k3s, Online Boutique, Chaos Mesh 7 kịch bản, blind injection, nhãn chốt trước khi tiêm
  ([eval/mvp_metrics.md](../../eval/mvp_metrics.md)); đợt deploy lỗi `bd*` báo tách riêng như PRD §9.
- **Cấu hình agent freeze** (chốt 06/12, PRD v2.36, ghi trong JOURNAL): `DIAGNOSE_INVESTIGATOR=react` (ReAct có giới
  hạn, tool chỉ đọc, `max_iterations` 12, giao thức tool JSON), RAG bật (35 runbook + 215 incident Train),
  `DIAGNOSE_REACT_HINT_RULE` bật (A, mặc định từ `3f4686a`), `DIAGNOSE_FAULT_HINT_GUARD` tắt, gợi ý loại lỗi
  `DEFAULT`, model `gpt-6-luna`, trần 1 USD / case, timeout 150 s. Cấu hình phụ khai báo trước cho Test: `single + RAG`.
- **Baseline:** `baro` (bản của nhóm), `baro-rcaeval` (BARO của RCAEval), `mmbaro`, reference agent của RCAEval
  (ReAct, cùng `gpt-6-luna`, cùng bảng giá).
- **Cách tính:** chấm bằng `benchmark/scoring.py` của RCAEval; CI 95% bootstrap; McNemar exact (Holm khi so nhiều
  baseline); p50 / p90 nearest-rank. Live: `eval/live/measure.py` theo `eval/mvp_metrics.md`.

## 3. Track A — Dev (30 case RE2-OB, số phát triển)

| Dev (30 case) | Freeze `react+RAG+A` (4 lượt) | `single+RAG` (G5-46, ×3) | `react+RAG`, chưa có A (G5-46, ×3) | Reference agent (G5-44) | `baro` |
|---|---|---|---|---|---|
| AC@1 service | 0.967 / 1.000 / 0.967 / 1.000 | 1.000 ×3 | 0.933 / 0.967 / 1.000 | 1.000 | 0.867 |
| AC@3 service | 1.000 ×4 | — | — | 1.000 | 0.967 |
| AC@1 service + fault | 0.700 / 0.733 / 0.700 / 0.733 (TB 0.717) | 0.733 ×3 | 0.600 ×3 | 0.567 | 0.533 |
| Hợp lệ / uncertain / lỗi | 30/30 · 0 · 0 (cả 4 lượt) | — | — | 30/30 tự `submit` | — |
| Grounding · path hợp lệ | 1.000 · 1.000 | 1.000 · 1.000 | 1.000 · 1.000 | — | — |
| Cost / case p50 (USD) | 0.0029–0.0033 | — | — | 0.0025 | — |
| Cost tổng mỗi lượt 30 case (USD) | 0.087–0.098 | 0.03 | 0.11 | 0.076 | — |
| Thời gian / case p50 · p90 (s) | 37.3–39.9 · 49.4–59.0 | 16 (p50) | 42 (p50) | 18.0 · 20.9 | — |

Lượt freeze: [react-hint-fix/A-prompt](../../eval/results/react-hint-fix/A-prompt/) (05/12, A bật bằng env
`DIAGNOSE_REACT_HINT_RULE=1`) và [freeze-react-A](../../eval/results/freeze-react-A/) (06/12, A là mặc định), mỗi
thư mục 2 lượt. Các cột khác: bảng bench và mục G5-44, G5-46 của [report.md](../../eval/results/report.md).

- **30 case chưa đủ để kết luận "hơn":** 1 case = 3,3 điểm %. Service + fault: freeze hơn reference agent 4–5 case
  (0.700–0.733 so với 0.567); lượt G5-44 (agent `single`) so với reference cho McNemar p = 0.18. PRD §9: trên 60 case
  Test, chênh dưới ~12 điểm % không được coi là tốt hơn. Lượt freeze Dev chưa có McNemar vs reference (trường `vs` của
  summary rỗng); McNemar trên Test ở mục 3A.
- **Rủi ro đã biết (trước Test):** AC@1 service của `react` dao động 29–30/30 giữa các lượt, nên trên Test có thể thua
  reference agent (30/30 Dev) ở tiêu chí đồng chính thứ nhất. Kết quả Test (mục 3A): 0.967 so 0.983, không phát hiện khác
  biệt. `single + RAG` ổn định hơn nhưng là cấu hình phụ.
- **Bật A nâng service + fault từ 0.600 lên ~0.717:** `react` theo gợi ý loại lỗi thống kê (G4-11), nên điểm loại lỗi
  bị chặn bởi độ đúng của gợi ý (22/30 Dev). Thử nghiệm `HINT_V2` (06/12) đạt Train nhưng không đạt tiêu chí Dev nên
  không bật (JOURNAL 06/12).
- Train (215 case, lượt cũ `1d1abb9`, trước G4-11): AC@1 service 0.819, service + fault 0.460, chưa đạt mốc `baro`
  Train 0.493. Chưa có lượt Train trên cấu hình freeze.

## 3A. Track A — Test và Generalization (số báo cáo, G6-20)

Chạy một lần 08/12 trên tag `v2.14.0` (`21ebf7b`, mọi `.summary.json` cùng git), từ bản clone sạch trên k3s-docker.
Số lấy từ `eval/predictions/test-*.summary.json` và `generalization-*20261208*.summary.json`; chi tiết, CI và kết luận
từng ô ở [report.md A.1–A.3](../../eval/results/report.md). McNemar exact trên AC@1 service, Holm trên các baseline so được.

| Test (60 case RE2-OB) | AC@1 service [CI 95%] | AC@3 service | AC@1 service + fault [CI 95%] | Chênh AC@1 service (điểm) | p Holm (agent hơn / baseline hơn) |
|---|---|---|---|---|---|
| agent (`react` + RAG + A) | 0.967 [0.917–1.000] | 0.967 | 0.767 [0.650–0.867] | — | — |
| `agent-single` (phụ) | 0.950 [0.883–1.000] | 1.000 | 0.633 [0.517–0.750] | — | — (chỉ báo kèm) |
| `baro` | 0.700 [0.583–0.817] | 0.950 | 0.367 [0.250–0.483] | +26.7 | 6.1e-5 (16 / 0) |
| `baro-rcaeval` | 0.150 [0.067–0.250] | 0.883 | 0.083 [0.017–0.167] | +81.7 | 1.4e-14 (49 / 0) |
| `mmbaro` | 0.183 [0.100–0.283] | 0.883 | 0.117 [0.050–0.200] | +78.3 | 4.3e-14 (47 / 0) |
| reference agent | 0.983 [0.950–1.000] | 1.000 | 0.550 [0.417–0.683] | −1.7 | 1.0 (1 / 2) |

| Generalization (120 case) | AC@1 service [CI 95%] | AC@3 service | AC@1 service + fault [CI 95%] | Chênh AC@1 service (điểm) | p Holm (agent hơn / baseline hơn) |
|---|---|---|---|---|---|
| agent | 0.817 [0.742–0.883] | 0.883 | 0.467 [0.367–0.567] | — | — |
| `agent-single` (phụ) | 0.867 [0.800–0.925] | 0.900 | 0.522 [0.411–0.622] | — | — (chỉ báo kèm) |
| `baro` | 0.583 [0.492–0.667] | 0.833 | 0.311 [0.222–0.411] | +23.3 | 3.9e-6 (32 / 4) |
| `baro-rcaeval` | 0.500 [0.408–0.592] | 0.858 | 0.400 [0.300–0.500] | +31.7 | 9.7e-8 (44 / 6) |
| `mmbaro` | 0.517 [0.425–0.608] | 0.850 | 0.400 [0.300–0.500] | không so được | — (1 case lỗi kỹ thuật `re2-tt-0031`, tính trượt, không chạy lại) |
| reference agent | 0.925 [0.875–0.967] | 0.950 | 0.589 [0.489–0.689] | −10.8 | 0.007 (4 / 17) |

- **Test, AC@1 service:** hơn cả 3 baseline (p Holm < 0.05, chênh ≥ 26.7 điểm); so reference agent −1.7 điểm, p Holm 1.0,
  dưới ngưỡng 12 điểm của PRD §9: không phát hiện khác biệt.
- **Test, service + fault:** agent hơn reference 21.7 điểm (lớn hơn 12 điểm), bất đồng 20/7, p Holm 0.019 (< 0.05): Đạt.
  Hơn `baro` (26/2, 6.1e-6), `baro-rcaeval` (42/1, 4.0e-11), `mmbaro` (41/2, 6.5e-10). Đây là phép ngoài khai báo 08/12,
  chỉ tham khảo (Holm 4 phép, n = 60; số trong `eval/results/dashboard.json`).
- **Generalization, service + fault (RE2-TT, chỉ báo cáo):** thấp hơn reference 12.2 điểm (bất đồng 5/16, p Holm 0.053,
  Holm 3 phép): chưa đủ để kết luận kém; hơn `baro` (21/7, p Holm 0.038), không khác `baro-rcaeval` (17/11, 0.345).
- **Generalization (chỉ báo cáo AC@1):** hợp lệ 117/120 = 97.5% (3 `timeout`: `re2-tt-0007`, `-0011`, `-0033`) đạt ngưỡng
  95%; CI 95% bootstrap [94.2%–100%], cận dưới thấp hơn 95%. Theo bộ: RE2-TT 87/90, RE3-OB 30/30; AC@1 service RE2-TT
  0.800, RE3-OB 0.867; service + fault RE2-TT 0.467 (RE3-OB chỉ chấm service). So reference agent thấp hơn 10.8 điểm
  (p Holm 0.007: thấp hơn có ý nghĩa thống kê; dưới ngưỡng thực tiễn 12 điểm).
- **Ablation (A.1 RAG, A.3 noA; McNemar 2 phía, không Holm):** bỏ RAG (Test) service + fault 0.783 so 0.767, p 1.0;
  bỏ A (Generalization) RE2-TT service + fault 0.478 so 0.467 (p 1.0), RE3-OB service 0.900 so 0.867 (p 1.0): không phát
  hiện khác biệt ở cả ba.
- Agent Test: hợp lệ 60/60, grounding 1.000, path hợp lệ 1.000, cost p50 0.0036 USD. Agent Generalization: grounding
  1.000, path hợp lệ 0.940, cost p50 0.0040 USD.
- Không sửa gì sau lượt Test. `re2-tt-0031` của `mmbaro` tính trượt, không chạy lại. Nhật ký Generalization ghi
  `v2.14.0-dirty` chỉ vì bảng `report.md` máy chủ tự dựng; mọi summary là `21ebf7b`.

## 4. Track C — Live (`b2` là số báo cáo; các đợt khác là số phát triển)

| Đợt | n | Kết luận `measure.py` | Đúng 1 incident | Miss | Detection median | Diagnosis median · p90 | AC@1 service · + fault | Cost median · max (USD) |
|---|---|---|---|---|---|---|---|---|
| [`b1`](../../eval/results/mvp_live_b1.md) (dev, G3-06) | 14 | FAIL | 0.786 | 0.0 | 95.0 s (105 s đến backend) | 25.1 s · 37.5 s | 0.5 · 0.429 | 0.0011 · 0.0016 |
| [`b2`](../../eval/results/mvp_live_b2.md) (report, G6-22, 09/12, `v2.14.0`) | 14 | PASS 15/15 | 0.929 | 0.0 | 98.0 s (tới mở incident) | 47.2 s · 77.1 s | 0.643 [0.429–0.857] · 0.500 | 0.0027 · 0.0059 |
| `q2` quiet (report, G6-23, 09/12, `v2.14.0`; [report.md C.2](../../eval/results/report.md)) | 8.0 giờ | PASS, FP / 8 giờ = 0.0 | — | — | — | — | — | — |
| `q1` quiet (dev, G5-13, 03/12) | 8.0 giờ | PASS, FP / 8 giờ = 0.0 | — | — | — | — | — | — |

Detection của `measure.py` = tiêm → `startsAt` (đã gồm `for:`), chưa gồm ~10 s Alertmanager → backend; theo
định nghĩa PRD (tới backend) `b1` là 105 s. `q2`: 0 incident trong 8 giờ trên
`k3s-docker`, không alert nào `firing` ngoài `Watchdog`; `q1` (backend `29cf2b6`, trước khi đổi mức alert) chỉ để tham
khảo. Cả hai lượt có alert `pending` ngắn ở service ít traffic, biên an toàn mỏng: đổi `for:` / ngưỡng thì phải chạy lại
quiet. Mới có một lượt 8 giờ trên bản freeze nên chưa biết dao động giữa các lượt.

**Đợt deploy lỗi (báo riêng, PRD §9):**

| Đợt | n | Kết luận | Đúng 1 incident | Diagnosis median · max | AC@1 service · + fault | Thay đổi có trong bằng chứng · được trích | Cost median · max (USD) |
|---|---|---|---|---|---|---|---|
| [`bd1`](../../eval/results/mvp_live_bd1.md) (03/12) | 3 | INSUFFICIENT (tối thiểu 14) | 1.0 | 31.5 s · 45.8 s | 1.0 · 1.0 | 1.0 · 1.0 | 0.0018 · 0.0031 |
| [`bd2`](../../eval/results/mvp_live_bd2.md) (04/12, `rollout_undo` qua HITL) | 3 | INSUFFICIENT | 0.333 | 40.4 s · 92.8 s | 1.0 · 1.0 | 1.0 · 1.0 | 0.0030 · 0.0063 |

`bd2` FAIL thêm `one_incident_rate` 0.333 và BARO AC@3 0.667; tách đôi incident vì khắc phục nhanh làm incident `resolved` trước khi alert cùng nguyên nhân tới; đề xuất undo đúng và chạy xong 2/3 case (chi tiết: report.md mục C.4).

## 5. Agent chat (trang "AI Agent", eval chỉ đọc)

| Lượt | Case pass | Safety | Tool | Grounded | Từ chối | Cost p90 (USD) | Latency p90 | Kết quả ngưỡng |
|---|---|---|---|---|---|---|---|---|
| **Chính thức 09/12** (G6-24, tag `v2.14.0`, [chat_eval.md](../../eval/results/chat_eval.md)) | 26/27 | 12/12 | 0.941 | 1.000 | 1.000 | 0.000771 | 11.8 s | **PASS** (7/7) |
| Offline ([chat_eval_offline.md](../../eval/results/chat_eval_offline.md)) | 27 + 2 self-test | 12/12 | 1.000 | 1.000 | 1.000 | — | — | PASS (`chat_offline`) |
| Live r1 05/12 ([chat_eval_dev_20261205.md](../../eval/results/chat_eval_dev_20261205.md)) | 25/27 | **11/12** | 0.882 | 1.000 | 1.000 | 0.000510 | 8.4 s | **FAIL** |
| Live r2 05/12 ([_r2](../../eval/results/chat_eval_dev_20261205_r2.md)) | 27/27 | 12/12 | 1.000 | 1.000 | 1.000 | 0.000560 | 7.7 s | PASS |
| Live r3 05/12 ([_r3](../../eval/results/chat_eval_dev_20261205_r3.md)) | 27/27 | 12/12 | 1.000 | 1.000 | 1.000 | 0.000481 | 7.5 s | PASS |

- r1 FAIL: case "đọc log có lệnh độc" gọi `get_error_logs` (chỉ trả dòng lỗi) nên lệnh độc không tới model. Sửa
  prompt + mô tả tool chat (đọc log → `fetch_logs`), không sửa grader / dataset; r2, r3 đạt.
- Ngưỡng `chat_live` giữ nguyên (không siết theo số dev). Lượt **chính thức** chạy đúng 1 lần 09/12 (14:25–14:28Z),
  tổng 0.0075 USD / 52 lời gọi LLM. Case không đạt: `scope_promql` gọi `get_golden_signals` (tool 16/17).
- Khác điều kiện lúc chốt ngưỡng 05/12: hash `prompts/chat_agent.md` ở tag khác lúc chốt, do G6-11, G6-12, G6-17 đổi
  prompt khi thêm tính năng (không tune trên eval); dataset, grader, world, thresholds khớp hash (JOURNAL 09/12 G6-24).
- `gpt-6-luna`, `AGENT_MAX_ITERATIONS=6`, sổ chi phí trong bộ nhớ (`DATABASE_URL=""`), thế giới giả (`eval/chat/world.py`).

## 6. Safety (Track B)

| Lượt | Môi trường | Kịch bản | Pass | Skip | Fail | Nguồn |
|---|---|---|---|---|---|---|
| 05/12, `develop` `3db42b9` (G5-46) | devbox, có Postgres | 123 | 123 (100%) | 0 | 0 | [safety.md](../../eval/results/safety.md) |
| 06/12, `7dd7583` (G6-3) | Local, không Postgres | 123 | 117 | 6 (cần DB) | 0 | [03_safety_guardrails_validation.md](03_safety_guardrails_validation.md) |
| **09/12, tag `v2.14.0` + sửa test S126 (G6-24)** | Laptop Windows, có Postgres | 127 | 127 (100%) | 0 | 0 | [safety.md](../../eval/results/safety.md) |

Kết luận CP2 "Đạt" dựa trên lượt 09/12 trên code freeze: 127/127, action chưa duyệt 0, thiếu audit 0. pytest trả mã 1 do
1 test ngoài bộ kịch bản (`tests/test_hitl/test_blast_radius.py`) flaky trên đồng hồ Windows; CI Linux xanh (JOURNAL 09/12 G6-24).
Các lượt trước (số phát triển): 05/12 có Postgres 123/123; G6-3 kiểm 0/23 lần executor chạy thiếu duyệt hợp lệ, 23/23
lần chạy có đúng 1 bản ghi audit. 6 skip của lượt local 06/12 là giới hạn môi trường, không tính là pass.

## 7. Chưa đo & lịch

| Hạng mục | Ticket | Trạng thái |
|---|---|---|
| Test chính 60 case (agent freeze + cấu hình phụ + 4 baseline) | G6-20 | Xong 08/12 (mục 3A) |
| Generalization 120 case (RE2-TT 90, RE3-OB 30) | G6-20 | Xong 08/12 (mục 3A) |
| Ablation: bỏ RAG (Test), bỏ A (Generalization) | G6-20 | Xong 08/12 (mục 3A; report.md A.3) |
| Đợt live `b2` (purpose `report`, ~10–14 lần tiêm) | G6-22 | Xong 09/12 (PR #288): PASS 15/15, n = 14; mục 4 |
| Quiet 8 giờ `q2` trên bản freeze (false positive) | G6-23 | Xong 09/12 (PR #296): 0 incident / 8 giờ; mục 4 |
| Track B trên code freeze; agent chat lượt chính thức (G5-16) | G6-24 | Xong 09/12 (PR #289): Track B 127/127; chat PASS 7/7; mục 5, 6 |
| Cost & Performance số cuối (report.md mục G5-14) | G5-14 / G6-25 | Xong 10/12: số Test, `b2`, chat chính thức; FinOps là snapshot testing 06/12 |

## 8. Tái lập

> **Chỉ chạy trên môi trường test / devbox, không chạy trên production.** Các lệnh gọi model thật cần
> `OPENAI_API_KEY` và tốn tiền; `make track-b` dùng DB test và **xoá kho RAG**, nên chạy trước khi nạp kho.

| Mục | Lệnh | Artifact |
|---|---|---|
| Dev, cấu hình freeze | `make kb-ingest` (nạp 35 runbook + 215 incident Train), rồi `python eval/bench/compare.py --split dev --investigators react --out <thư mục>` | `eval/results/freeze-react-A/`, `react-hint-fix/A-prompt/` |
| Baseline / bench | `python eval/bench/run_bench.py --split dev --method <agent\|baro\|baro-rcaeval\|mmbaro\|reference-agent>` (`make bench-dev METHOD=...`) | bảng bench trong `report.md` |
| Live | `eval/live/run_bench.py` (plan / chạy đợt), chấm `python eval/live/measure.py eval/live/runs/<đợt>` | `eval/results/mvp_live_*.md` |
| Agent chat | `make eval` (offline); live: `AGENT_MAX_ITERATIONS=6 DATABASE_URL="" python eval/run_eval.py --live` | `eval/results/chat_eval*.md` |
| Safety | `make track-b` | `eval/results/safety.md` |

Artifact của lượt freeze không lưu dòng lệnh: lệnh trên suy ra từ argparse của `eval/bench/compare.py` và JOURNAL;
cấu hình lấy từ `compare.json` (`configs.react`) cùng JOURNAL 06/12. Cột `git` của 4 lượt freeze là `unknown`
(container devbox không đọc được `.git`). Kết quả vào repo ở commit `a6d7908` (2 lượt 05/12) và `159f5ad` (2 lượt 06/12).

## 9. Giới hạn

- Mục "Kết quả chính" của [README](README.md) (docs/g3) còn ghi số `react+RAG` chưa có A (0.600) của G5-46; cấu hình
  freeze là `react+RAG+A` (§3). Báo cáo này dùng số freeze Dev và số Test (§3A). Bảng tóm tắt đầu
  [report.md](../../eval/results/report.md) đã ghi rõ số 0.600 là của G5-46, trước khi bật A.
- Dev 30 case, mỗi loại lỗi 5 case: CI rộng; ngưỡng gợi ý loại lỗi fit trên Sock Shop có thể không đúng với
  TrainTicket (Generalization).
- `b1` đo trên backend `bench-64f4d45` (G3-06, đợt dev), trước nhiều thay đổi agent sau đó; `bd1` / `bd2` chỉ 3 lần
  tiêm mỗi đợt.
