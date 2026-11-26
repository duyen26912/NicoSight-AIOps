# So sánh investigator — RCAEval dev (20261126T075257)

Sinh bởi `eval/bench/compare.py`. git `2cab5c6`, n = 3 case (thứ tự `sorted(case_id)`), bootstrap seed 0, 10 000 lần.

| Investigator | n | lỗi | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | % uncertain | cost median / max (USD) | thời gian median / p90 (s) | số vòng median | tool call median / tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| single | 3 | 0 | 3/3 | 1.000 [1.00, 1.00] | 1.000 [1.00, 1.00] | 0.333 [0.00, 1.00] | 1.000 | 0.667 | 33.3% | 0.001 / 0.005 | 33.752 / 100.035 | 1.000 | 0.000 / 0 / 0 |
| react | 3 | 0 | 3/3 | 1.000 [1.00, 1.00] | 1.000 [1.00, 1.00] | 0.000 [0.00, 0.00] | 1.000 | 0.667 | 33.3% | 0.005 / 0.005 | 136.491 / 139.936 | 4.000 | 8.000 / 23 / 0 |

## react so với single (ghép cặp)

| Chỉ số | chênh | CI 95% | p McNemar | chỉ đúng ở react | chỉ đúng ở single | kết luận |
|---|---|---|---|---|---|---|
| AC@1 service | +0.000 | [+0.00, +0.00] | 1.000 | 0 | 0 | không coi là khác (chênh < 12% với n = 3) |
| AC@1 service + fault type | -0.333 | [-1.00, +0.00] | 1.000 | 0 | 1 | chênh lớn nhưng chưa có ý nghĩa thống kê (p ≥ 0.05) |

## Tiêu chí quyết định 03/12 (tự tính)

- AC@1 service + fault type: react ≥ single: **KHÔNG đạt**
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
    "max_iterations": 6,
    "top_k": 5,
    "use_rag": true,
    "model": "nvidia/nemotron-3.5-super-vl:free",
    "investigator": "single",
    "tool_protocol": "json"
  },
  "react": {
    "runs": 1,
    "budget_usd": 1.0,
    "timeout_s": 150.0,
    "max_iterations": 6,
    "top_k": 5,
    "use_rag": true,
    "model": "nvidia/nemotron-3.5-super-vl:free",
    "investigator": "react",
    "tool_protocol": "json"
  }
}
```
