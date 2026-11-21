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

## Dữ liệu RCAEval (Track A, G3-11)

Dữ liệu không commit (`data/` trong `.gitignore`), trừ `data/MANIFEST` (sha256 từng zip Zenodo).

```bash
pip install -r requirements.txt -r requirements-bench.txt   # RCAEval[core]==1.12.0, pyarrow
bash scripts/download_rcaeval.sh                            # DATA=/đường/dẫn để đổi thư mục gốc
```

Script tải 5 bộ RE1-OB, RE2-OB, RE2-SS, RE2-TT, RE3-OB (~5 GB zip), rồi chạy `rcaeval-agent export`,
`scripts/inspect_rcaeval.py` (kiểm số case + lưới RE2-OB 5 × 6 × 3) và `scripts/blind_export.py`.
Chạy lại an toàn.

| Thư mục | Nội dung | Ai được đọc |
|---|---|---|
| `data/raw/` | zip + dữ liệu gốc RCAEval (tên thư mục là đáp án) | chỉ script tải |
| `data/rcaeval/_staging/` | output `rcaeval-agent export` (còn `inject_time`) | chỉ `blind_export.py`, `rcaeval-agent evaluate` |
| `data/rcaeval/blind/<ds>/cases/<id>/` | đề mù: telemetry + `task.json` có `alert_time` | `src/datasources/replay.py` (duy nhất trong `src/`) |
| `data/rcaeval/answers/<ds>.jsonl` | đáp án `{case_id, dataset, service, fault, repetition}` | chỉ `eval/bench/` và `scripts/make_splits.py` |

`alert_time` = `inject_time` của case (quyết định nhóm 19/11, G3-12); BARO / MM-BARO dùng cùng mốc.

Chỗ lưu:
- k3s-docker (VM bench trên Proxmox, vào qua Tailscale của nhóm; xin quyền truy cập từ Khuat Hieu):
  `~/doan/repo/data` (`DATA=data`, ~38 GB) — bản chuẩn để chạy bench.
- Không đặt trên khuathieu-server (staging): không đủ đĩa; đầy đĩa thì k3s evict pod, hỏng CD của develop.
- máy dev: `data/` trong repo, chạy lại script là có cùng id case (id của RCAEval cố định).

## Mở rộng

- Thêm case vào `golden_dataset.yaml` theo category (safety, citation, injection...).
- Thay auto-check trong `run_eval._check` nếu cần rule riêng.
- Khi setup vector store thật, cập nhật `retrieve_node` — eval sẽ tự đối chiếu citation.

## Tại sao quan trọng

- Cohort 1: chỉ 2/12 teams có evaluation evidence → mất điểm BTC.
- Eval framework = bằng chứng testing cho Demo Day + regression safety khi đổi prompt/model.
