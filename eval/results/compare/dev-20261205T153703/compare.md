# So sánh investigator — RCAEval dev (20261205T154514)

Sinh bởi `eval/bench/compare.py`. git `3db42b9`, n = 30 case (thứ tự `sorted(case_id)`), bootstrap seed 0, 10 000 lần.

| Investigator | n | lỗi | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | % uncertain | cost median / max (USD) | thời gian median / p90 (s) | số vòng median | tool call median / tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| single | 30 | 0 | 30/30 | 1.000 [1.00, 1.00] | 1.000 [1.00, 1.00] | 0.733 [0.57, 0.87] | 1.000 | 1.000 | 0.0% | 0.001 / 0.002 | 15.345 / 19.869 | 1.000 | 0.000 / 0 / 0 |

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
  }
}
```
