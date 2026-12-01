# So sánh investigator — RCAEval dev (20261127T161725)

Sinh bởi `eval/bench/compare.py`. git `211353f-dirty`, n = 30 case (thứ tự `sorted(case_id)`), bootstrap seed 0, 10 000 lần.

| Investigator | n | lỗi | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | % uncertain | cost median / max (USD) | thời gian median / p90 (s) | số vòng median | tool call median / tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| react | 30 | 0 | 30/30 | 0.933 [0.83, 1.00] | 1.000 [1.00, 1.00] | 0.400 [0.23, 0.57] | 1.000 | 0.933 | 6.7% | 0.003 / 0.007 | 36.740 / 52.968 | 5.000 | 16.000 / 477 / 2 |

## Cấu hình

```json
{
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
