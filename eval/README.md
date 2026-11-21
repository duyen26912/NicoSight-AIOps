# Evaluation Framework (C3)

Template này có eval framework hoàn chỉnh (inspire team 008 Buddy + 009 VibeMaster
+ 011 CareerPulse). Chạy được mock-first (không cần API key).

## Files

| File | Vai trò |
|---|---|
| `golden_dataset.yaml` | Dataset 10 cases (happy / ambiguous / safety / citation / injection / robustness) |
| `run_eval.py` | Runner — chạy agent trên mỗi case, auto-check deterministic |
| `judge.py` | LLM-as-Judge — chấm faithfulness/helpfulness/safety/citation (1-5) |
| `cost_benchmark.py` | Ước chi phí chạy eval trên các model |
| `thresholds.yaml` | Ngưỡng MVP (MVP-18): live k3s + an toàn; định nghĩa ở `mvp_metrics.md`. `run_eval.py` / `judge.py` của template không đọc file này |
| `mvp_metrics.md` | Định nghĩa metric MVP, nhãn, cửa sổ chấm, quy tắc PASS / FAIL / INSUFFICIENT |
| `results/<ts>/` | Output mỗi đợt: report.md + cases.json + judge_input.jsonl |

## Chạy

```bash
# 1. Cài pyyaml
pip install pyyaml

# 2. Chạy eval (mock-first)
python eval/run_eval.py

# 3. (optional) LLM-as-Judge — cần OPENAI_API_KEY
python eval/judge.py eval/results/<ts>/judge_input.jsonl

# 4. Ước chi phí
python eval/cost_benchmark.py
```

## Trace Langfuse cho bench (G3-14)

`.env` của máy chạy eval trỏ project `ncs-bench` (`LANGFUSE_TRACING_ENVIRONMENT=bench`); không có key thì tracing
tắt, bench vẫn chạy. Runner Track A (`bench/run_bench.py`, G3-15 / G3-17) gọi mỗi case như sau, rồi `flush()`
một lần ở cuối (tiến trình CLI thoát sớm sẽ mất trace còn trong hàng đợi):

```python
from src.agents.diagnose import diagnose
from src.services import tracing

rca = await diagnose(ds, incident_id=case_id, mode="replay", split="dev", config=config)  # trace: session = case id, tag [replay, dev]
...
tracing.flush()
```

`rca.trace_id` / `rca.trace_url` nên ghi kèm prediction để mở lại đúng trace khi soi case sai. Cost trên Langfuse =
`rca.cost_usd`. Lọc theo tag `dev` / `test` / `gen` trên Langfuse để số Dev và Test không lẫn nhau.

## Mở rộng

- Thêm case vào `golden_dataset.yaml` theo category (safety, citation, injection...).
- Thay auto-check trong `run_eval._check` nếu cần rule riêng.
- Khi setup vector store thật, cập nhật `retrieve_node` — eval sẽ tự đối chiếu citation.

## Tại sao quan trọng

- Cohort 1: chỉ 2/12 teams có evaluation evidence → mất điểm BTC.
- Eval framework = bằng chứng testing cho Demo Day + regression safety khi đổi prompt/model.
