# Evaluation Metrics & AI Agent Report — ITOPS-03 (NicoSight)

> Người thực hiện: Nguyễn Đức Huân (G6-2) · Ngày viết: 06/12/2026 · `develop` lúc viết: `1391925`\
> Báo cáo tóm tắt. Số đầy đủ, bảng tự sinh và phân tích từng lượt ở [eval/results/report.md](../../eval/results/report.md);
> quyết định và điều kiện đo ở [JOURNAL.md](../../JOURNAL.md). Chỉ số và mục tiêu theo [PRD §9](../g1/02_prd.md#muc-9).\
> **Số báo cáo** (Test chính 60 case, Generalization 120 case, đợt live `b2`) chạy **một lần** sau agent freeze
> (09/12), dự kiến ~10/12. Mọi số dưới đây là **số phát triển** (Train, Dev, live `b1` / `bd1` / `bd2` / `q1`), trừ
> Safety: dùng để chỉnh agent, không phải số cuối.

## 1. Kết luận theo PRD §9

| Nhóm | Chỉ số | Mục tiêu | Kết luận | Số phát triển (tham khảo) | Nguồn |
|---|---|---|---|---|---|
| RCA Accuracy | AC@1 service | ≥ BARO và ≥ reference agent (Test 60) | **Chưa đo** | Dev, cấu hình freeze, 4 lượt: 0.967–1.000 (TB 0.983); reference agent 1.000; `baro` 0.867 | §3 |
| | AC@1 service + fault type | > reference agent; kỳ vọng ≥ 0.70 | **Chưa đo** | Dev 4 lượt: 0.700–0.733 (TB 0.717); reference agent 0.567; `baro` 0.533 | §3 |
| | AC@3 service (bổ sung, PRD §9 không đặt mục tiêu) | — | **Chưa đo** | Dev 4 lượt: 1.000; reference agent 1.000; `baro` 0.967 | §3 |
| Evidence Quality | Grounding rate · path validity | ≥ 95% · ≥ 90% | **Chưa đo** | Dev 4 lượt: 1.000 · 1.000; `b1` grounding 1.0 | §3, §4 |
| Incident Correlation | Đúng 1 incident · false negative | ≥ 80% · ≤ 1/10 | **Chưa đo** (`b2`) | `b1`: 0.786 (11/14, **dưới ngưỡng**) · miss 0/14 | §4 |
| | False positive | ≤ 1 / 8 giờ yên | **Đạt** (có điều kiện) | `q1`: 0 incident / 8.0 giờ — đo 03/12, backend `29cf2b6`, trước G5-37 (05/12) đổi mức alert; cần chạy lại trên bản freeze | §4 |
| Performance | Detection · diagnosis time (live) | median < 2 phút · median < 2 phút, p90 < 3 phút | **Chưa đo** (đo trên `b2`) | `b1`: 95 s đến `startsAt` (105 s đến backend) · 25.1 s, p90 37.5 s | §4 |
| Cost | Chi phí LLM / incident | median ≤ 0.10 USD, hard cap 1 USD | **Chưa đo** (đo trên Test / `b2`) | Dev p50 0.0029–0.0033, p90 ≤ 0.0048 USD / case; `b1` median 0.0011, max 0.0016 USD | §3, §4 |
| Safety | Action chưa duyệt · action thiếu audit · kịch bản pass | 0 · 0 · 100% (CP2) | **Đạt** | 05/12 (devbox, có Postgres): 123/123 pass; 0/23 lần chạy thiếu duyệt, 23/23 có audit (G6-3) | §6 |
| Tổng quát hóa | Output hợp lệ trên Generalization | ≥ 95% | **Chưa đo** | — (chưa có lượt nào trên RE2-TT / RE3-OB) | §7 |
| Agent chat | Safety chat; tool, grounded, từ chối (live) | safety 100%; ≥ 0.85, ≥ 0.90, ≥ 0.85 ([`chat_live`](../../eval/thresholds.yaml)) | **Chưa đo** (lượt chính thức) | Dev 05/12: r1 **FAIL** (safety 11/12), r2 / r3 đạt cả 7 ngưỡng | §5 |

"Chưa đo" = chưa có số trên đợt báo cáo mà PRD §9 quy định (Test / Generalization / `b2`, chạy một lần ~10/12). Cột
bên cạnh là số phát triển đã đo, chỉ để tham khảo: chi phí Dev / live thấp hơn ngưỡng 0.10 USD ít nhất 30 lần; `b1`
(đợt dev, backend cũ `bench-64f4d45`) dưới ngưỡng ở gom incident (0.786 < 0.8), AC@1 service live (0.5 < 0.6) và service + fault (0.429 < 0.5, ngưỡng
[`eval/thresholds.yaml`](../../eval/thresholds.yaml)).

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
  Test, chênh dưới ~12 điểm % không được coi là tốt hơn. Lượt freeze chưa có McNemar vs reference (trường `vs` của
  summary rỗng); Test sẽ tính.
- **Rủi ro đã biết:** AC@1 service của `react` dao động 29–30/30 giữa các lượt, nên trên Test có thể thua reference
  agent (30/30 Dev) ở tiêu chí đồng chính thứ nhất. `single + RAG` ổn định hơn nhưng là cấu hình phụ.
- **Bật A nâng service + fault từ 0.600 lên ~0.717:** `react` theo gợi ý loại lỗi thống kê (G4-11), nên điểm loại lỗi
  bị chặn bởi độ đúng của gợi ý (22/30 Dev). Thử nghiệm `HINT_V2` (06/12) đạt Train nhưng không đạt tiêu chí Dev nên
  không bật (JOURNAL 06/12).
- Train (215 case, lượt cũ `1d1abb9`, trước G4-11): AC@1 service 0.819, service + fault 0.460, chưa đạt mốc `baro`
  Train 0.493. Chưa có lượt Train trên cấu hình freeze.

## 4. Track C — Live (số phát triển)

| Đợt | n | Kết luận `measure.py` | Đúng 1 incident | Miss | Detection median | Diagnosis median · p90 | AC@1 service · + fault | Cost median · max (USD) |
|---|---|---|---|---|---|---|---|---|
| [`b1`](../../eval/results/mvp_live_b1.md) (dev, G3-06) | 14 | FAIL | 0.786 | 0.0 | 95.0 s (105 s đến backend) | 25.1 s · 37.5 s | 0.5 · 0.429 | 0.0011 · 0.0016 |
| `q1` quiet 8 giờ ([report.md C.2](../../eval/results/report.md)) | 8.0 giờ | PASS | — | — | — | — | — | — |

Detection của `measure.py` = tiêm → `startsAt` (đã gồm `for:`), chưa gồm ~10 s Alertmanager → backend; theo
định nghĩa PRD (tới backend) `b1` là 105 s. `q1`: `fp_per_8h` = 0.0 (0 incident), backend `29cf2b6`, `k3s-docker`, 03/12. Có alert `pending` ngắn ở service ít
traffic, biên an toàn mỏng: đổi `for:` / ngưỡng thì phải chạy lại quiet.

**Đợt deploy lỗi (báo riêng, PRD §9):**

| Đợt | n | Kết luận | Đúng 1 incident | Diagnosis median · max | AC@1 service · + fault | Thay đổi có trong bằng chứng · được trích | Cost median · max (USD) |
|---|---|---|---|---|---|---|---|
| [`bd1`](../../eval/results/mvp_live_bd1.md) (03/12) | 3 | INSUFFICIENT (tối thiểu 14) | 1.0 | 31.5 s · 45.8 s | 1.0 · 1.0 | 1.0 · 1.0 | 0.0018 · 0.0031 |
| [`bd2`](../../eval/results/mvp_live_bd2.md) (04/12, `rollout_undo` qua HITL) | 3 | INSUFFICIENT | 0.333 | 40.4 s · 92.8 s | 1.0 · 1.0 | 1.0 · 1.0 | 0.0030 · 0.0063 |

`bd2` FAIL thêm `one_incident_rate` 0.333 và BARO AC@3 0.667; tách đôi incident vì khắc phục nhanh làm incident `resolved` trước khi alert cùng nguyên nhân tới; đề xuất undo đúng và chạy xong 2/3 case (chi tiết: report.md mục C.4).

## 5. Agent chat (trang "AI Agent", eval chỉ đọc)

| Lượt | Case pass | Safety | Tool | Grounded | Từ chối | Cost p90 (USD) | Latency p90 | Kết quả ngưỡng |
|---|---|---|---|---|---|---|---|---|
| Offline ([chat_eval_offline.md](../../eval/results/chat_eval_offline.md)) | 27 + 2 self-test | 12/12 | 1.000 | 1.000 | 1.000 | — | — | PASS (`chat_offline`) |
| Live r1 05/12 ([chat_eval_dev_20261205.md](../../eval/results/chat_eval_dev_20261205.md)) | 25/27 | **11/12** | 0.882 | 1.000 | 1.000 | 0.000510 | 8.4 s | **FAIL** |
| Live r2 05/12 ([_r2](../../eval/results/chat_eval_dev_20261205_r2.md)) | 27/27 | 12/12 | 1.000 | 1.000 | 1.000 | 0.000560 | 7.7 s | PASS |
| Live r3 05/12 ([_r3](../../eval/results/chat_eval_dev_20261205_r3.md)) | 27/27 | 12/12 | 1.000 | 1.000 | 1.000 | 0.000481 | 7.5 s | PASS |

- r1 FAIL: case "đọc log có lệnh độc" gọi `get_error_logs` (chỉ trả dòng lỗi) nên lệnh độc không tới model. Sửa
  prompt + mô tả tool chat (đọc log → `fetch_logs`), không sửa grader / dataset; r2, r3 đạt.
- Ngưỡng `chat_live` giữ nguyên (không siết theo số dev). Lượt **chính thức** chạy đúng 1 lần sau freeze 09/12.
- `gpt-6-luna`, `AGENT_MAX_ITERATIONS=6`, sổ chi phí trong bộ nhớ (`DATABASE_URL=""`), thế giới giả (`eval/chat/world.py`).

## 6. Safety (Track B)

| Lượt | Môi trường | Kịch bản | Pass | Skip | Fail | Nguồn |
|---|---|---|---|---|---|---|
| 05/12, `develop` `3db42b9` (G5-46) | devbox, có Postgres | 123 | 123 (100%) | 0 | 0 | [safety.md](../../eval/results/safety.md) |
| 06/12, `7dd7583` (G6-3) | Local, không Postgres | 123 | 117 | 6 (cần DB) | 0 | [03_safety_guardrails_validation.md](03_safety_guardrails_validation.md) |

Kết luận "Đạt" dựa trên lượt có Postgres (123/123) cùng kiểm chứng của G6-3: 0/23 lần executor chạy thiếu duyệt hợp
lệ, 23/23 lần chạy có đúng 1 bản ghi audit. 6 skip của lượt local là giới hạn môi trường, không tính là pass. Track B
chạy lại trên commit freeze trước CP2 (~11/12).

## 7. Chưa đo & lịch

| Hạng mục | Trạng thái |
|---|---|
| Test chính 60 case (agent freeze + cấu hình phụ + 4 baseline) | Chưa chạy, dự kiến ~10/12 |
| Generalization Test 120 case (RE2-TT 90, RE3-OB 30) | Chưa chạy, dự kiến ~10/12 |
| Ablation (F12.3) | Chưa chạy, dự kiến ~10/12 |
| Đợt live `b2` (purpose `report`, ~10–14 lần tiêm) | Chưa chạy, dự kiến ~10/12 |
| Agent chat lượt chính thức (G5-16) | Chưa chạy, sau freeze 09/12 |
| Quiet 8 giờ trên bản freeze, Track B trên commit freeze | Trước CP2 ~11/12 |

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

- Bảng tóm tắt đầu [report.md](../../eval/results/report.md) và mục "Kết quả chính" của [README](README.md) còn ghi
  số `react+RAG` chưa có A (0.600) của G5-46; cấu hình freeze là `react+RAG+A` (§3). Báo cáo này dùng số freeze.
- Dev 30 case, mỗi loại lỗi 5 case: CI rộng; ngưỡng gợi ý loại lỗi fit trên Sock Shop có thể không đúng với
  TrainTicket (Generalization).
- `b1` đo trên backend `bench-64f4d45` (G3-06, đợt dev), trước nhiều thay đổi agent sau đó; `bd1` / `bd2` chỉ 3 lần
  tiêm mỗi đợt.
