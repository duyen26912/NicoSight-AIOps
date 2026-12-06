# So sánh investigator — RCAEval dev (20261205T170116)

Sinh bởi `eval/bench/compare.py`. git `unknown`, n = 30 case (thứ tự `sorted(case_id)`), bootstrap seed 0, 10 000 lần.

| Investigator | n | lỗi | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | % uncertain | cost median / max (USD) | thời gian median / p90 (s) | số vòng median | tool call median / tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| react | 30 | 0 | 30/30 | 0.967 [0.90, 1.00] | 1.000 [1.00, 1.00] | 0.567 [0.40, 0.73] | 1.000 | 1.000 | 0.0% | 0.003 / 0.008 | 37.531 / 53.670 | 5.000 | 12.000 / 401 / 43 |

## Cấu hình

```json
{
  "react": {
    "runs": 1,
    "budget_usd": 1.0,
    "timeout_s": 150.0,
    "max_iterations": 12,
    "top_k": 5,
    "use_rag": false,
    "rag_k_train": 3,
    "rag_k_runbook": 2,
    "model": "gpt-6-luna",
    "investigator": "react",
    "tool_protocol": "json"
  }
}
```
