# G4-02: số cho quyết định investigator, đo bằng `gpt-6-luna` (27/11)

Model khoá cho bản nộp: `gpt-6-luna`, gọi thẳng OpenAI (không qua OpenRouter). Embedding RAG: `text-embedding-3-small`.
Thay cho lượt tham khảo bằng model free ở `eval/results/g4-02-free/`.

| File | Nội dung |
|---|---|
| `smoke_tool_calling.json` | G4-02.1, `scripts/smoke_tool_calling.py`, model để `reasoning_effort` mặc định: mọi mục native bị 400 (`Function tools with reasoning_effort are not supported for gpt-6-luna in /v1/chat/completions`), chỉ giao thức JSON chạy |
| `smoke_tool_calling_effort_none.json` | Như trên, thêm `--reasoning-effort none`: mọi mục native chạy (parallel, tool_choice, nhiều vòng, JSON + tools) |
| `dev-20261127T084650/` | G4-02.4, `compare.py --split dev --investigators single,react --budget-usd-total 3`: 30 case Dev, có RAG, giao thức `json`, `max_iterations` 12 |

## Kết quả so sánh (30 case Dev)

| Investigator | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | uncertain | cost median / max (USD) | thời gian median / p90 (s) | vòng LLM median | tool call tổng / từ chối |
|---|---|---|---|---|---|---|---|---|---|---|---|
| single | 29/30 | 0.900 | 0.967 | 0.367 | 1.000 | 0.897 | 13.3% | 0.001 / 0.002 | 20.1 / 25.4 | 1 | 0 / 0 |
| react | 30/30 | 0.933 | 1.000 | 0.433 | 1.000 | 0.933 | 6.7% | 0.003 / 0.006 | 41.2 / 58.2 | 5 (4–10) | 467 / 0 |

- Ghép cặp react so với single: service +0.033 (CI 95% [-0.07, +0.13], McNemar p = 1.0; 2 case chỉ react đúng,
  1 case chỉ single đúng). Service + fault +0.067 ([-0.07, +0.20], p = 0.625; 3 so với 1). Với n = 30, chênh dưới 12
  điểm % không được coi là khác nhau.
- Tiêu chí của ticket (react ≥ single trên service + fault và service, grounding không kém, chi phí median ≤ 0,10 USD,
  thời gian p90 < 180 s): **đạt cả 5**.
- Tổng chi: single 0,039 USD, react 0,091 USD (cả embedding RAG). 0 lỗi tool, 0 tool bị từ chối.
- Bản single dao động giữa các lượt: service + fault 0.433 ở G4-16 (26/11), 0.367 ở lượt này (cùng prompt, cùng
  kho). Mức dao động này bằng đúng chênh lệch giữa hai investigator.

## Điều kiện chạy

- Kho RAG: Postgres pgvector local (container `pgvector/pgvector:0.8.7-pg16`, cổng 5433), migrate 001–004, nạp
  35 mục runbook + 215 thẻ Train, đủ vector. `compare.py` từ chối chạy nếu kho trống (thêm cùng thay đổi này).
- Code: commit G4-02 ngày 27/11 (ghi trong `compare.json` là `52b987a-dirty` vì chạy trước khi commit). So với
  `52b987a`, thay đổi làm hai bản nhận cùng đầu vào: lượt 0 của react có khối tri thức RAG như single, `search_runbook`
  tra kho pgvector, `references` của react gộp ID LLM trích với ID tool trả về (Verifier lọc), và prompt
  `rca_react.md` có mục "Dùng tri thức tham khảo" chép từ `rca_mvp.md`. Không tune trên Dev: prompt sửa trước lượt
  chạy, chạy một lần.
- Không có key Langfuse nên không có trace.
- Lượt chạy thử 2 case (cùng cấu hình, trước khi sửa lượt 0 của react) không được lưu và không được dùng.
