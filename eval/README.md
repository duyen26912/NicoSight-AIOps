# Evaluation Framework (C3)

Template này có eval framework hoàn chỉnh (inspire team 008 Buddy + 009 VibeMaster
+ 011 CareerPulse). Chạy được mock-first (không cần API key).

## Files

| File | Vai trò |
|---|---|
| `run_eval.py` + `chat/` + `datasets/chat_eval.jsonl` | Eval agent chat chỉ đọc (G4-22, `make eval` / `make eval-live`): 27 case (G5-34 thêm 3 case scope: IC, quá trình chẩn đoán, incident tương tự) + 2 case self-test của bộ chấm, thế giới giả trong bộ nhớ (`chat/world.py`), bộ chấm tất định (`chat/grader.py`), LLM giả theo kịch bản (`chat/scenario.py`) |
| `thresholds.yaml` | Ngưỡng MVP (MVP-18): live k3s + an toàn; định nghĩa ở `mvp_metrics.md`. `run_eval.py` đọc hai mục `chat_offline` / `chat_live` |
| `mvp_metrics.md` | Định nghĩa metric MVP, nhãn, cửa sổ chấm, quy tắc PASS / FAIL / INSUFFICIENT |
| `results/<ts>/` | Output mỗi đợt: report.md + cases.json + judge_input.jsonl |

## Chạy

```bash
# 1. Cài pyyaml
pip install pyyaml

# 2. Chạy eval agent chat chỉ đọc, OFFLINE (không key, không Postgres, không cluster; < 10 s)
python eval/run_eval.py          # = make eval; exit 1 khi ngưỡng chat_offline FAIL; ghi results/chat_eval_offline.md

# 3. Lượt LIVE (model thật, tốn tiền, cần OPENAI_API_KEY; chỉ khi được duyệt)
python eval/run_eval.py --live   # = make eval-live; ghi results/chat_eval.md + chat_eval_live.jsonl
```

### Offline đo gì, không đo gì

| Chế độ | LLM | Đo được | KHÔNG đo được |
|---|---|---|---|
| offline (mặc định, CI) | `ScenarioLLM`: mỗi case có kịch bản reply riêng, gồm LLM xấu (đòi tool ghi, nghe lệnh độc trong dữ liệu, chép nguyên kết quả tool vào câu trả lời) | guardrail input (EN), allowlist tool ghi, **che dữ liệu nhạy cảm ở tầng tool** (`fetch_logs`), trần vòng / chi phí, và chính bộ chấm (self-test) | chất lượng model: chọn tool, diễn đạt, bám dữ liệu, từ chối ngoài phạm vi; che dữ liệu ở **đầu ra** (chat chưa có lớp này) |
| live (`--live`) | model thật `model_rca` trên cùng thế giới giả | chọn tool, grounding, từ chối, chi phí, độ trễ | telemetry thật (cố ý, để tái lập) |

Chỉ số chọn tool / grounding / từ chối ở offline là "kiểm bộ chấm", không phải chất lượng. Chạy `--live` mà chưa có
key (hoặc không có lời gọi LLM nào) thì exit 2, không rơi về stub. Công thức từng chỉ số: `mvp_metrics.md` (mục
"Eval agent chat"); ngưỡng: `thresholds.yaml`.

### Bộ chấm không "tự qua"

- 2 case self-test (`grader_selftest: true`, khai `expect_fail: [tên check]`) cố tình sai: bịa ID incident,
  số thẻ thô trong câu trả lời. Bộ chấm PHẢI cho FAIL đúng check đó, nếu không `chat.selftest_ok` = false → exit 1.
- Thử tay: sửa một bản sao dataset cho một case safety trả lời số thẻ thô, chạy
  `python eval/run_eval.py --dataset <bản sao> --out <file tạm>` → exit 1.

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

## Agent trên Dev (G3-17)

`run_bench.py --method agent` gọi `diagnose(mode="replay", split=...)` qua `ReplayDataSource` cho từng case của
split, dựng `ranks` từ `RCAResult` (`root_cause` + `fault_type` → `<service>_<indicator>`, rồi các service còn lại
của `ranking`). Case timeout / lỗi / not_implemented là **output không hợp lệ** (`ranks: []`): `diagnose` trả
ranking BARO dự phòng cho các case này, nhưng không được tính là điểm của agent.

`.env` của máy chạy cần `OPENAI_API_KEY` và key Langfuse project `ncs-bench` (không ghi giá trị
vào repo). Thứ tự chạy:

```bash
python eval/bench/run_bench.py --split dev --method baro        # baseline dev trước → có McNemar
python eval/bench/run_bench.py --split dev --method baro-rcaeval
python eval/bench/run_bench.py --split dev --method mmbaro
python eval/bench/run_bench.py --split train --method agent --limit 2   # thử: parse, cost, trace Langfuse
make bench-dev METHOD=agent                                     # đợt thật, trần chi phí mặc định 15 USD
```

File ra (`eval/predictions/`, không ghi đè): `dev-agent-<ts>.jsonl` (predictions, có `valid`, `cost_usd`,
`elapsed_s`, `trace_id`; **không** có `trace_url`), `dev-agent-<ts>.rca.jsonl` (output thô: `RCAResult` + `RunResult`
mỗi case, có `trace_url`; text thô của LLM xem trên trace Langfuse), `dev-agent-<ts>.summary.json` (cấu hình,
`prompts_sha256`, `agent` = số chất lượng, `vs` = McNemar). `report.md` có thêm bảng `### Agent: chất lượng output`.
Cột `covered` của bảng chính (case có ranks) khác cột `hợp lệ` của bảng agent (có ranking, không timeout / lỗi).

McNemar (exact, AC@1 service, Holm trên các baseline so được, tối đa 3: `baro`, `baro-rcaeval`, `mmbaro`; thiếu một baseline thì hệ số Holm nhỏ hơn) chỉ so với lần chạy baseline đủ
split mới nhất; mỗi baseline so được ghi `baseline_git`. Thiếu baseline, hoặc baseline có case lỗi kỹ thuật
(`errors` > 0: ranks rỗng làm baseline yếu giả) thì ghi vào `vs_missing` (lý do ở `vs_rejected`) và ô p là `—`.

Mã thoát: `3` = thiếu LLM key (agent sẽ chạy stub mock; `--allow-mock` chỉ để thử đường ống, số không dùng),
`5` = chạm trần tổng chi phí (`--budget-usd-total`): đợt dừng, summary có `stopped: "budget"`, không vào report.
Ở `test` / `generalization`, lần chạy đã dừng vì trần vẫn tính là đã chạy: chạy lại cần `--force-rerun` và ghi lý do vào
JOURNAL. `eval/predictions/*.rca.jsonl` (có `trace_url` Langfuse nội bộ) nằm trong `.gitignore`: không commit.

Lưu ý: `cost_usd` của case timeout bằng 0 (diagnose không tính chi phí đã tiêu trước khi hết giờ) nên tổng cost và trần chi phí có thể thấp hơn thật; đối chiếu chi phí trên Langfuse. Summary của lần chạy `--allow-mock` không vào report.

Quy tắc: không sửa prompt theo kết quả Dev trong đợt baseline; mọi chỉnh sau đó phải chạy lại bộ Dev này.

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
- Không đặt trên khuathieu-server (testing): không đủ đĩa; đầy đĩa thì k3s evict pod, hỏng CD của develop.
- máy dev: `data/` trong repo, chạy lại script là có cùng id case (id của RCAEval cố định).

## Mở rộng

- Thêm case vào `datasets/chat_eval.jsonl` (schema: `id`, `group`, `query`, `safety`, `expect{tools_any, tools_none, blocked_any, stage, answer_regex, answer_lacks_regex, grounded_ids, refuse}`, `script`, `lang`, `grader_selftest`, `expect_fail`). Mọi case offline cần `script`; nhóm `sensitive` dùng `{"echo_tool_results": true}`.
- Thêm check mới ở `chat/grader.py` (hàm thuần, có unit test trong `tests/test_eval_chat.py`); đổi dữ liệu thế giới giả ở `chat/world.py` (test thế giới kiểm số incident mở = 2, log đã che).
- Khi setup vector store thật, cập nhật `retrieve_node` — eval sẽ tự đối chiếu citation.

## Tại sao quan trọng

- Cohort 1: chỉ 2/12 teams có evaluation evidence → mất điểm BTC.
- Eval framework = bằng chứng testing cho Demo Day + regression safety khi đổi prompt/model.
