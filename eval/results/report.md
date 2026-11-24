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
| train | baro | re1-ob | 125 | 0 | 0.536 [0.45, 0.62] | 0.840 [0.78, 0.90] | 0.797 | 0.480 [0.39, 0.57] | 0.669 | 278a9d1 |
| train | baro | re2-ss | 90 | 0 | 0.833 [0.76, 0.91] | 0.978 [0.94, 1.00] | 0.947 | 0.511 [0.41, 0.61] | 0.582 | 278a9d1 |
| train | baro | gộp | 215 | 0 | 0.660 [0.60, 0.72] | 0.898 [0.86, 0.93] | 0.860 | 0.493 [0.43, 0.56] | 0.633 | 278a9d1 |
| train | baro-rcaeval | re1-ob | 125 | 0 | 0.736 [0.66, 0.81] | 0.928 [0.88, 0.97] | 0.896 | 0.624 [0.54, 0.70] | 0.792 | 278a9d1 |
| train | baro-rcaeval | re2-ss | 90 | 0 | 0.067 [0.02, 0.12] | 0.956 [0.91, 0.99] | 0.764 | 0.067 [0.02, 0.12] | 0.496 | 278a9d1 |
| train | baro-rcaeval | gộp | 215 | 0 | 0.456 [0.39, 0.52] | 0.940 [0.91, 0.97] | 0.841 | 0.391 [0.33, 0.46] | 0.668 | 278a9d1 |
| train | mmbaro | re1-ob | 125 | 0 | 0.712 [0.63, 0.79] | 0.928 [0.88, 0.97] | 0.888 | 0.576 [0.49, 0.66] | 0.779 | 278a9d1 |
| train | mmbaro | re2-ss | 90 | 0 | 0.067 [0.02, 0.12] | 0.956 [0.91, 0.99] | 0.762 | 0.067 [0.02, 0.12] | 0.489 | 278a9d1 |
| train | mmbaro | gộp | 215 | 0 | 0.442 [0.38, 0.51] | 0.940 [0.91, 0.97] | 0.835 | 0.363 [0.30, 0.43] | 0.658 | 278a9d1 |
| dev | agent | re2-ob | 30 | 0 | 0.967 [0.90, 1.00] | 0.967 [0.90, 1.00] | 0.967 | 0.300 [0.13, 0.47] | 0.300 | b45b47f |
| dev | baro | re2-ob | 30 | 0 | 0.867 [0.73, 0.97] | 0.967 [0.90, 1.00] | 0.960 | 0.533 [0.37, 0.70] | 0.600 | 278a9d1 |
| dev | baro-rcaeval | re2-ob | 30 | 0 | 0.133 [0.03, 0.27] | 0.867 [0.73, 0.97] | 0.760 | 0.100 [0.00, 0.23] | 0.393 | 278a9d1 |
| dev | mmbaro | re2-ob | 30 | 0 | 0.133 [0.03, 0.27] | 0.867 [0.73, 0.97] | 0.740 | 0.100 [0.00, 0.23] | 0.353 | 278a9d1 |

### Agent: chất lượng output

Cột `hợp lệ` (có ranking, không timeout / lỗi) khác cột `covered` của bảng trên. p = McNemar exact AC@1 service so với baseline cùng split (trong ngoặc: Holm); `—` = chưa có lần chạy baseline đủ split hoặc baseline có case lỗi kỹ thuật (xem `vs_rejected` trong summary). Holm nhân theo số baseline so được (≤ 3).

| Split | n | hợp lệ | grounding | path hợp lệ | cost p50 / p90 / tổng (USD) | thời gian p50 / p90 (s) | p vs baro (Holm) | p vs baro-rcaeval (Holm) | p vs mmbaro (Holm) | git |
|---|---|---|---|---|---|---|---|---|---|---|
| dev | 30 | 29/30 | 1.000 | 0.724 | 0.001 / 0.001 / 0.028 | 21.965 / 31.202 | 0.375 (0.375) | 0.000 (0.000) | 0.000 (0.000) | b45b47f |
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
