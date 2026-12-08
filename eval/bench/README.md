# eval/bench — benchmark RCAEval (track A)

| Lệnh | Việc |
|---|---|
| `python eval/bench/run_bench.py --split dev --method agent` | Một phương thức trên một split (G3-16 / G3-17), cập nhật bảng trong `eval/results/report.md` |
| `python eval/bench/run_bench.py --split dev --method reference-agent` | Reference agent của RCAEval 1.12.0 làm baseline AI (G5-44): cùng model `gpt-6-luna`, cùng bộ chấm; cần `OPENAI_API_KEY` + `litellm` (chỉ `requirements-bench.txt`). Trajectory vào `data/ref-agent-trajectories/` |
| `python eval/bench/run_bench.py --split dev --method agent-single` / `agent-noA` / `agent-norag` | Cấu hình phụ (G6-21): investigator `single`; react tắt quy tắc A (`DIAGNOSE_REACT_HINT_RULE=false`, ghi `diagnose_react_hint_rule` vào summary); tắt RAG. Tên method riêng nên khoá "tập giữ kín chạy 1 lần" tách theo cấu hình |
| `/abs/.venv/bin/python eval/bench/run_heldout.py [--dry-run] [--norag-splits test]` | Cả lượt Test chính + Generalization (G6-21, chạy cho G6-20): baseline → `reference-agent` → `agent` → `agent-single` → `agent-noA` (chỉ Generalization) → `agent-norag`, tuần tự, `--confirm-test`, trần từng bước (`--budget METHOD=USD`); bước nào lỗi thì dừng cả lượt (`--skip-done` để chạy tiếp). Nhật ký SHA, tag, biến môi trường (không ghi key), lệnh, giờ: `eval/results/heldout/<ts>.json` |
| `python eval/bench/compare.py --split dev --investigators single,react` | So sánh hai investigator trên cùng tập case (G4-02.4) |
| `python eval/bench/export_dashboard.py` | Xuất `eval/results/dashboard.json` cho trang "Đánh giá" của dashboard (G5-45); chạy lại sau mỗi lần chạy bench đủ split rồi `python scripts/gen_api_mocks.py` (test kiểm file đã commit khớp predictions) |

## So sánh investigator (G4-02.4)

Dùng cho quyết định 03/12: giữ agent ReAct (`react`) hay giữ bản 1 lần gọi (`single`).

```bash
# Thử đường ống, không tốn tiền: LLM giả xác định (số KHÔNG dùng cho quyết định)
python eval/bench/compare.py --split dev --investigators single,react --mock-llm --limit 3

# Chạy thật trên 30 case Dev (cần OPENAI_API_KEY / LLM_BASE_URL trong .env)
python eval/bench/compare.py --split dev --investigators single,react --budget-usd-total 15

# Tuỳ chọn: số vòng tool tối đa, giao thức tool của react (json mặc định | native, theo kết quả G4-02.1)
python eval/bench/compare.py --split dev --max-iterations 6 --tool-protocol native

# Trước khi có Dev: chạy trên recording live (MVP-22) có nhãn
python eval/bench/compare.py --recordings eval/live/recordings/<đợt> --labels eval/live/labels.yaml --mock-llm
```

Kết quả ở `eval/results/compare/<split>-<UTC ts>/`:

- `compare.md`, `compare.json`: bảng AC@1, AC@3, AC@1 service + fault type (kèm CI 95% bootstrap), output hợp lệ,
  grounding, path hợp lệ, % uncertain, chi phí median / max, thời gian median / p90, số vòng LLM median, số tool call
  (median / tổng / bị từ chối); so cặp McNemar + CI bootstrap ghép cặp; tiêu chí 03/12 tính sẵn; cấu hình, commit
  SHA, sha256 prompt.
- File predictions / `.rca.jsonl` / summary của từng investigator (định dạng như `run_bench.py`).

Luật:

- Chỉ chạy trên `dev`. `--split test` / `generalization` bị từ chối trong code trước 10/12/2026, sau đó vẫn cần
  `--confirm-test` (Test chạy đúng 1 lần sau freeze).
- Thứ tự case cố định (`sorted(case_id)`), bootstrap seed 0. Với ~30 case, chênh < ~12 điểm % không coi là hơn.
- Trần `--budget-usd-total` tính chung cho mọi investigator; chạm trần thì dừng, mã thoát 5.
- Chọn investigator khi chạy live: `DIAGNOSE_INVESTIGATOR=single|react`, `DIAGNOSE_TOOL_PROTOCOL=json|native`.

Smoke test tool calling của endpoint (G4-02.1, không dùng dữ liệu RCAEval): `python scripts/smoke_tool_calling.py`
(`--reasoning-effort none` để thử native khi tắt reasoning). Kết quả 27/11 trên `gpt-6-luna` gọi thẳng OpenAI
(`eval/results/g4-02-luna/`): `/v1/chat/completions` từ chối `tools` khi `reasoning_effort` khác `none` (400), nên
`--tool-protocol native` hiện **không chạy** với `gpt-6-luna`; giữ `json` (mặc định).

So sánh có RAG (mặc định) cần kho tri thức đầy (`DATABASE_URL`, đã `scripts/ingest_knowledge.py`): kho trống / không
vào được DB thì `compare.py` dừng với mã 3 (như `run_bench.py`). `--no-rag` tắt RAG cho mọi bản (ablation).
