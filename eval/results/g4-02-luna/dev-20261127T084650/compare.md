# So sánh investigator — RCAEval dev (20261127T092010)

Sinh bởi `eval/bench/compare.py`. git `52b987a-dirty`, n = 30 case (thứ tự `sorted(case_id)`), bootstrap seed 0, 10 000 lần.

| Investigator | n | lỗi | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | % uncertain | cost median / max (USD) | thời gian median / p90 (s) | số vòng median | tool call median / tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| single | 30 | 0 | 29/30 | 0.900 [0.77, 1.00] | 0.967 [0.90, 1.00] | 0.367 [0.20, 0.53] | 1.000 | 0.897 | 13.3% | 0.001 / 0.002 | 20.100 / 25.399 | 1.000 | 0.000 / 0 / 0 |
| react | 30 | 0 | 30/30 | 0.933 [0.83, 1.00] | 1.000 [1.00, 1.00] | 0.433 [0.27, 0.60] | 1.000 | 0.933 | 6.7% | 0.003 / 0.006 | 41.156 / 58.246 | 5.000 | 15.000 / 467 / 0 |

## react so với single (ghép cặp)

| Chỉ số | chênh | CI 95% | p McNemar | chỉ đúng ở react | chỉ đúng ở single | kết luận |
|---|---|---|---|---|---|---|
| AC@1 service | +0.033 | [-0.07, +0.13] | 1.000 | 2 | 1 | không coi là khác (chênh < 12% với n = 30) |
| AC@1 service + fault type | +0.067 | [-0.07, +0.20] | 0.625 | 3 | 1 | không coi là khác (chênh < 12% với n = 30) |

## Tiêu chí quyết định 03/12 (tự tính)

- AC@1 service + fault type: react ≥ single: **đạt**
- AC@1 service: react ≥ single: **đạt**
- Grounding: react không kém single: **đạt**
- Chi phí median react ≤ 0,10 USD: **đạt**
- Thời gian p90 react < 180 s: **đạt**

## Cấu hình

```json
{
  "single": {
    "runs": 1,
    "budget_usd": 1.0,
    "timeout_s": 150.0,
    "max_iterations": 12,
    "top_k": 5,
    "use_rag": true,
    "rag_k_train": 3,
    "rag_k_runbook": 2,
    "model": "gpt-6-luna",
    "investigator": "single",
    "tool_protocol": "json"
  },
  "react": {
    "runs": 1,
    "budget_usd": 1.0,
    "timeout_s": 150.0,
    "max_iterations": 12,
    "top_k": 5,
    "use_rag": true,
    "rag_k_train": 3,
    "rag_k_runbook": 2,
    "model": "gpt-6-luna",
    "investigator": "react",
    "tool_protocol": "json"
  }
}
```
