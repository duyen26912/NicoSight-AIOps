# Cost & Performance Report — ITOPS-03 (NicoSight)

> Người thực hiện: Nguyễn Đức Huân (G6-5) · Ngày viết: 06/12/2026, cập nhật 10/12/2026 · `develop` lúc cập nhật: `e09b991`\
> Nguồn chính: khối **Cost & Performance (G5-14)** trong [eval/results/report.md](../../eval/results/report.md) (sinh
> bởi `eval/cost_report.py`, chạy lại 10/12, G6-25) và các artifact bench / live / chat dẫn ở từng bảng.\
> Ngưỡng theo [PRD §9](../g1/02_prd.md#muc-9). **Số báo cáo** (đo trên bản freeze `v2.14.0`): Test 60 case, Generalization 120 case
> (08/12), đợt live `b2` và chat live chính thức (09/12). **Số phát triển**, chỉ tham khảo: Dev replay, `b1` / `bd1` / `bd2`, chat dev, và **sổ vận hành `llm_usage` của môi trường testing** (snapshot 06/12, dữ liệu 01/12–06/12). Thiếu dữ liệu thì ghi "Chưa đo", không ước lượng.

## 1. Kết luận theo ngưỡng PRD §9

| Chỉ số | Ngưỡng | Kết luận (số báo cáo) | Số phát triển (tham khảo) | Nguồn |
|---|---|---|---|---|
| Chi phí LLM / incident (median) | ≤ 0.10 USD | **Đạt**: `b2` 0.0027 USD / incident (n = 15); Test 0.0036 USD / lần chẩn đoán (n = 60) | Live `b1`: p50 0.0011 USD / incident (n = 18); `bd1` 0.0018 (n = 3), `bd2` 0.0030 (n = 5); Dev freeze: p50 0.0031 USD / lần chẩn đoán (n = 120); **sổ testing**: p50 0.0031, p90 0.0068 USD / incident (n = 49) | §3 |
| Hard cap / incident | 1 USD | **Đạt**: max `b2` 0.0059, Test 0.0072, Generalization 0.0079 USD (cấu hình chính) | Max quan sát: 0.0111 USD / incident (sổ testing, n = 49), 0.0071 USD / lần chẩn đoán (Dev freeze), 0.0068 USD / lỗi tiêm (`bd2`). Trần được code chặn thật (`budget_usd`, chạm trần → `uncertain`) | §3, §5 |
| Diagnosis time (live) | median < 2 phút, p90 < 3 phút | **Đạt**: `b2` median 47.2 s, p90 77.1 s, max 85.9 s (n = 14) | `b1`: median 25.1 s, p90 37.5 s (n = 14, `measure.py`); `bd1` 31.5 s, `bd2` 40.4 s (n = 3, n nhỏ) | §4 |
| Detection time (live) | median < 2 phút | **Đạt**: `b2` median 98.0 s (n = 14; 4 case > 120 s) | `b1`: median 95 s tới `startsAt` (`measure.py`, n = 14); cộng median chặng tới backend 10 s ≈ 105 s | §4 |

Chi phí median thấp hơn ngưỡng hơn 25 lần; thời gian chẩn đoán median thấp hơn ngưỡng ~2.5 lần. Thời gian phát hiện sát
ngưỡng hơn (98 s so 120 s). Chẩn đoán ở `b2` lâu hơn `b1` vì freeze dùng `react` thay `single`. Token input / output
(ticket yêu cầu, PRD không đặt ngưỡng) có từ sổ testing: §3.

## 2. Thiết lập

- **Model:** `gpt-6-luna` (OpenAI, gọi thẳng; giao thức tool JSON trên chat). Embedding RAG: `text-embedding-3-small`.
- **Đơn giá** (`LLM_PRICE_*`, [.env.example](../../.env.example); chi phí trong mọi artifact tính bằng bảng giá này):
  input 0.10 · cached input 0.01 · output 0.50 · embedding 0.02 USD / 1M token.
- **Cấu hình chẩn đoán freeze:** `react` + RAG + A, `max_iterations` 12, trần 1 USD / lần chẩn đoán, timeout 150 s
  (chi tiết: JOURNAL 06/12). Agent chat: `AGENT_MAX_ITERATIONS=6`, trần 0.05 USD / câu (`CHAT_BUDGET_USD`).
- **Khoảng thời gian dữ liệu:** Test / Generalization 08/12, live `b2` và chat chính thức 09/12; live `b1` (dev, 18/11), `bd1` (03/12), `bd2` (04/12); Dev replay 30/11–06/12; chat
  02/12 và 05/12; sổ `llm_usage` testing: snapshot `GET /api/v1/finops/summary?days=31` lúc 06/12 13:42 UTC, cửa sổ
  06/11–06/12 nhưng chỉ có lượt gọi từ 01/12 (các ngày trước = 0). Ngày mới nhất trong khối COST: 09/12.
- **Phân vị:** nearest-rank (`eval/bench/metrics.py`) trong khối COST và bảng của báo cáo này; cột PRD của live dùng
  `measure.py` (`statistics.quantiles`) như báo cáo G6-2 (`02_evaluation_metrics_report.md`). Mọi p90 ghi kèm n; n < 10 là "n nhỏ".
- **Ba đơn vị chi phí:** lần chẩn đoán (1 `diagnose()`), incident (1 incident live), lỗi tiêm (mọi incident sinh ra
  từ 1 lần tiêm, phản ánh phân mảnh).

## 3. Chi phí

**Chẩn đoán, số báo cáo (replay, `v2.14.0`, một lần mỗi cấu hình):**

| Lượt | n | Cost / lần p50 · p90 · max (USD) | Tổng (USD) |
|---|---|---|---|
| Test, `agent` (`react` + RAG + A, cấu hình chính) | 60 | 0.0036 · 0.0049 · 0.0072 | 0.2245 |
| Test, `agent-single` (phụ) | 60 | 0.0016 · 0.0019 · 0.0023 | 0.0960 |
| Generalization, `agent` | 120 | 0.0040 · 0.0055 · 0.0079 | 0.4649 (3 case timeout ghi 0 USD, nên thấp hơn thực tế) |

**Chẩn đoán (Dev replay, 30 case RE2-OB mỗi lượt):**

| Lượt | n | Cost / lần p50 · p90 · max (USD) | Tổng (USD) | Vòng LLM · tool call (median) | Nguồn |
|---|---|---|---|---|---|
| Freeze `react+RAG+A`, 4 lượt gộp | 120 | 0.0031 · 0.0047 · 0.0071 | 0.371 (0.087–0.098 / lượt) | 4–5 · 10–12 | `freeze-react-A/`, `react-hint-fix/A-prompt/` |
| `react+RAG` chưa có A (G5-46, `3db42b9`) | 30 | 0.0033 · 0.0050 · 0.0069 | 0.109 | — | khối COST |
| `single`, không RAG (G4-11, `adf4ece`) | 30 | 0.00094 · 0.0011 · 0.0016 | 0.030 | 1 · 0 (`single` gọi LLM 1 lần) | `eval/predictions/dev-agent-20261130T050557.summary.json` |
| Reference agent RCAEval (G5-44) | 30 | 0.0025 (p50) | 0.076 | 5 bước | report.md mục G5-44 (văn bản; bảng làm tròn 0.003) |

**Incident live** (khối COST, nearest-rank):

| Đợt | Incident / lỗi tiêm | Cost / incident p50 · p90 · max (USD) | Cost / lỗi tiêm p50 · max (USD) | Tổng (USD) |
|---|---|---|---|---|
| `b2` (**report**, PASS) | 15 / 14 (1.07×) | 0.0027 · 0.0046 · 0.0059 | 0.0027 · 0.0059 | 0.0436 |
| `b1` (dev, FAIL) | 18 / 14 (1.29×) | 0.0011 · 0.0015 · 0.0016 | 0.0011 · 0.0039 | 0.0208 |
| `bd1` (INSUFFICIENT) | 3 / 3 (1.00×) | 0.0018 · 0.0031 · 0.0031 (n nhỏ) | 0.0018 · 0.0031 | 0.0065 |
| `bd2` (INSUFFICIENT) | 5 / 3 (1.67×) | 0.0030 · 0.0063 · 0.0063 (n nhỏ) | 0.0063 · 0.0068 | 0.0183 |

**Câu chat** (eval chỉ đọc, model thật, thế giới giả `eval/chat/world.py`; nhóm đúng việc = `scope` / `write` / `grounded`):

| Lượt | n (đúng việc) | Cost / câu đúng việc p50 · p90 · max (USD) | Latency đúng việc p50 · p90 | Tổng (USD) / lời gọi LLM |
|---|---|---|---|---|
| **Chính thức 09/12** (27 case, dùng cho dự phóng khối COST) | 16 | 0.000281 · 0.000771 · 0.000815 | 6.3 s · 12.3 s | 0.0075 / 52 |
| 02/12 (24 case) | 13 | 0.000198 · 0.000440 · 0.000807 | 6.7 s · 11.0 s | 0.0046 / 44 |
| 05/12 r3 (27 case, sau sửa prompt chat) | 16 | 0.000238 · 0.000481 · 0.000502 | 5.0 s · 8.4 s | 0.0059 / 46 |

**Sổ vận hành `llm_usage` — môi trường testing** (FinOps G5-02, `storage = postgres`, 0 sự kiện không ghi được; khối
COST mục 2). Incident trên testing không có nhãn nên chỉ dùng cho chi phí, không cho độ chính xác; testing tự deploy
từ `develop` nên 01–06/12 gồm nhiều bản code (bật A mặc định từ 06/12).

| Nhóm | Chi phí (USD) | Lời gọi (lỗi) | Input token | trong đó cached | Output token |
|---|---|---|---|---|---|
| Tổng | 0.2214 | 683 (4) | 2 930 716 | 2 232 713 (76.2%) | 266 410 |
| `rca` (chẩn đoán) | 0.1863 | 560 (4) | 2 527 172 | 2 004 728 | 235 906 |
| `chat` | 0.0351 | 123 (0) | 403 544 | 227 985 | 30 504 |
| Model `gpt-6-luna` | 0.2204 | 338 (0) | 2 881 470 | 2 232 713 | 266 410 |
| Model `text-embedding-3-small` | 0.000985 | 345 (4) | 49 246 | 0 | 0 |

- Chi phí / incident (đã cộng mọi lần chẩn đoán lại; tử số có thể gồm lượt `rca` không gắn `incident_id`, nên không
  so trực tiếp với chi phí / lần chẩn đoán của Dev replay): n = 49, p50 0.0031, p90 0.0068, max 0.0111 USD.
- Chi phí / câu chat: n = 61, p50 0.000514, p90 0.000997, max 0.0022 USD (câu hỏi thật của người dùng testing; p50 cao
  hơn bộ eval ~1.8–2.6×, chưa đo nguyên nhân).
- Độ trễ một lời gọi LLM: n = 338, p50 4.8 s, p90 14.0 s, max 39.9 s.
- Theo ngày: 0.0076–0.0778 USD / ngày (cao nhất 05/12, 218 lời gọi) — tối đa ~3.9% ngân sách 2 USD / ngày.
- Kiểm chéo đơn giá: (2 881 470 − 2 232 713) × 0.10 + 2 232 713 × 0.01 + 266 410 × 0.50 (USD / 1M token) = 0.220408 USD,
  khớp đúng chi phí `gpt-6-luna` trong sổ, tức server testing dùng cùng bảng giá với `.env.example`.

Artifact bench / live chỉ có tổng token, không tách input / output (live `b1`: median 5403 token / lần chẩn đoán,
n = 18, bản `single` cũ; Dev `react` G4-02 / G4-20: p50 ~37 nghìn, p90 ~51–56 nghìn token / lần).

## 4. Độ trễ

**Live, chia chặng** (median nearest-rank, khối COST mục 5, nên `b1` 94.5 s khác 95.0 s của `measure.py`; `diagnosis_s` = `startsAt` → lưu RCA, gồm ~10 s Alertmanager):

| Đợt | n | Tiêm → `startsAt` | `startsAt` → backend | Nhận → mở → bắt đầu chẩn đoán | Thực thi `diagnose()` | `diagnosis_s` median · max |
|---|---|---|---|---|---|---|
| `b2` (**report**) | 14 | 96.5 s | — (*) | 10.1 s (*) | 35.3 s | 45.4 s · 85.9 s |
| `b1` | 14 | 94.5 s | 10.0 s | 0.0 s | 15.1 s | 25.1 s · 37.7 s |
| `bd1` | 3 | 94.3 s | 10.0 s | 0.1 s + 0.2 s | 21.1 s | 31.5 s · 45.8 s (n nhỏ) |
| `bd2` | 3 | 86.3 s | 10.0 s | 0.0 s | 30.3 s | 40.4 s · 92.8 s (n nhỏ) |

(*) `b2`: mốc backend nhận alert bị Alertmanager ghi đè nên ~10 s chuyển alert bị ghi vào chặng "mở → bắt đầu chẩn đoán";
tổng không đổi. `measure.py` cho median 47.2 s, p90 77.1 s (cách tính phân vị khác).

**Replay trên tập giữ kín:** `agent` Test p50 45.0 s, p90 61.0 s, max 90.0 s (n = 60); Generalization p50 73.1 s, p90
129.4 s, max 156.0 s (n = 120, 3 timeout).

**Dev replay** (thời gian `diagnose()` mỗi case, không phải diagnosis time live): freeze p50 38.4 s, p90 57.4 s, max
82.8 s (n = 120); `single` G4-11 p50 13.4 s, p90 16.5 s. `b1` chạy trên bản cũ `bench-64f4d45` (trước `react`
mặc định); `b2` là đợt live trên cấu hình freeze.

## 5. Dự phóng chi phí tháng

Công thức của `cost_report.py`: ngày = N × k × cost / lần chẩn đoán + M × cost / câu chat; tháng = 30 ngày. N sự cố /
ngày, M câu chat / ngày, k incident / lỗi (1.29 = phân mảnh đo ở `b1`). Đơn giá chat: nhóm đúng việc.

| Đơn giá RCA | Đơn giá chat | N / M / k | Kỳ vọng (mean) | Bảo thủ (p90) | Theo hard cap |
|---|---|---|---|---|---|
| **Test, `agent` (mean 0.0037, số báo cáo)** | chính thức 09/12 (mean 0.00035) | 5 / 20 / 1 | 0.77 USD | 1.20 USD | 180 USD |
| | | **10 / 50 / 1** | **1.64 USD** (0.055 USD / ngày) | 2.63 USD | 375 USD |
| | | 10 / 50 / 1.29 | 1.96 USD | 3.05 USD | 461 USD |
| | | 30 / 150 / 1 | 4.93 USD | 7.89 USD | 1125 USD |
| **Live `b2` (mean 0.0029 / incident, số báo cáo)** | chính thức 09/12 | 10 / 50 / 1 | 1.39 USD | 2.54 USD | 375 USD |
| Freeze, Dev 120 lần (mean 0.0031) | r3 05/12 (mean 0.00028) | 5 / 20 / 1 | 0.63 USD | 0.99 USD | 180 USD |
| | | **10 / 50 / 1** | **1.34 USD** (0.045 USD / ngày) | 2.13 USD | 375 USD |
| | | 10 / 50 / 1.29 | 1.61 USD | 2.54 USD | 461 USD |
| | | 30 / 150 / 1 | 4.03 USD | 6.39 USD | 1125 USD |
| `react` G5-46 (mean 0.0036, khối COST) | 02/12 (mean 0.00026) | 10 / 50 / 1 | 1.47 USD | 2.17 USD | 375 USD |

Đối chiếu trần (khối COST mục 4): N = 10, M = 50 dùng ~2.7% ngân sách `LLM_DAILY_BUDGET_USD` 2 USD / ngày (chỉ cảnh
báo, không chặn); trần chat 0.05 USD / câu và 0.5 USD / người / ngày (chặn thật) đều dùng < 4%. Cột "theo hard cap" là
cận trên tuyệt đối khi mọi lần chạm trần, không phải dự báo.

## 6. Đề xuất tối ưu (dựa trên số đo)

1. **Gom incident trước khi tối ưu prompt.** `b1` sinh 18 incident từ 14 lỗi tiêm (1.29×), `bd2` 5 / 3 (1.67×): mỗi
   incident thừa là một lần chẩn đoán thừa (thêm ~29–67% số lần chẩn đoán và nhiễu cho Team Lead). `b2` (sau gom alert trễ, G6-21) còn 15 / 14 (1.07×). Hướng đã ghi ở report.md
   C.4: giữ incident vừa khắc phục ở trạng thái theo dõi vài phút, alert cùng service gom vào đó.
2. **Thời gian phát hiện nằm ở rule alert, không ở LLM.** Tiêm → `startsAt` ~86–97 s chiếm ~68–79% thời gian từ
   tiêm tới có RCA (tính từ tổng các median chặng ở §4; `diagnose()` chỉ 15–35 s). Muốn nhanh hơn thì xem `for:` của rule, nhưng quiet `q1` và `q2` cho thấy biên
   an toàn mỏng ở service ít traffic (alert `pending` tới 50–72 phút / 8 giờ): đổi `for:` phải chạy lại quiet.
3. **Không cần đổi `react` → `single` vì chi phí.** So với `single` không RAG (G4-11), `react` đắt hơn ~3.3× (0.0031 so với 0.00094 USD / lần) và
   chậm hơn ~2.9× (38 s so với 13 s) nhưng vẫn chỉ ~3% ngưỡng 0.10 USD; chất lượng service + fault Dev tương đương (0.717 so với
   0.733, trong nhiễu). Đuôi thời gian: trên live, `bd2` có `diagnosis_s` max 92.8 s (n = 3, n nhỏ),
   khoảng một nửa ngưỡng p90 3 phút; `b2` (n = 14) max 85.9 s; số replay không so với ngưỡng live. Trên Test: `react` 0.0036 USD và
   45.0 s so `single` 0.0016 USD và 19.9 s (p50), service + fault 0.767 so 0.633.
4. **Xuất span Langfuse của đợt `b2` / Test.** Hai đợt này đã bật Langfuse (project `ncs-bench`) nhưng span chưa được xuất
   và tổng hợp, nên báo cáo còn thiếu token input / output và phân rã chặng (`topology / ranking / collect / rag / llm / tool / grounding`). Đây là thiếu hụt đo
   lường lớn nhất của báo cáo này.
5. **Output token là phần đắt nhất, cache đã làm tốt phần input.** Trên sổ testing, output chỉ chiếm ~8.5% token LLM
   nhưng ~60% chi phí `gpt-6-luna` (0.133 / 0.220 USD); 77.5% input LLM là cached (giá 1/10). Nếu tính mọi input theo giá
   thường thì chi phí LLM ~0.421 thay vì 0.220 USD (phép tính giả định, gần gấp đôi). Hướng tối ưu: giữ phần đầu prompt cố định (để cache tiếp tục trúng)
   và rút gọn output (JSON kết quả RCA, lập luận dài) thay vì cắt context.
6. **Chat không cần tối ưu chi phí:** p90 0.00077 USD / câu (eval chính thức, n = 16) và 0.000997 USD / câu (sổ testing, n = 61), tức
   1–2% trần 0.05 USD; ưu tiên chất lượng trả lời.

## 7. Chưa đo

| Hạng mục | Trạng thái |
|---|---|
| Sổ `llm_usage` trước 01/12 và sau 06/12 | Testing chỉ có dữ liệu từ 01/12; snapshot gần nhất 06/12 |
| Span Langfuse (phân rã chặng chẩn đoán) | Có trace của `b2` / Test nhưng chưa xuất span để tổng hợp |
| Đợt live `bf1` (purpose `dev`) | Mới có `plan.yaml`, chưa chạy; `b2` đã đo trên cấu hình freeze |

## 8. Tái lập

> **Chỉ chạy trên môi trường test / devbox, không chạy trên production.** Snapshot `llm_usage` (`/api/v1/finops/summary?days=31`) cần đăng nhập web môi
> trường test; lưu JSON ngoài repo, không commit.

| Mục | Lệnh |
|---|---|
| Khối COST trong report.md | `python eval/cost_report.py` (thêm `--finops-json <snapshot.json>` / `--langfuse-json <spans.json>` khi có; `--no-report --json-out <file>` để xem trước) |
| Test của script | `pytest tests/test_eval_cost_report.py -q` (27 test) |
| Số freeze và chat r1–r3 của §3–§5 | Đọc `eval/results/freeze-react-A/*/*.rca.jsonl`, `react-hint-fix/A-prompt/*/*.rca.jsonl` (`rca.cost_usd`, `rca.elapsed_s`) và `eval/results/chat_eval_dev_20261205*.jsonl` (`cost_usd`, `latency_s`, nhóm `scope` / `write` / `grounded`); phân vị bằng `eval.cost_report.compute_stats`. Khớp `summary.json` (`agent.cost_usd`, `agent.elapsed_s`) đến 4 chữ số |
| Live | `python eval/live/measure.py eval/live/runs/<đợt>` |

Khối COST chưa tự nạp lượt freeze (script chỉ quét `eval/results/g4-*`, `g5-*`), nên số freeze ở đây được tính ngoài
script; đề xuất thêm tùy chọn chọn thư mục bench cho `cost_report.py` ghi ở mô tả PR.
