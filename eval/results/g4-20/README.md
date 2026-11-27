# G4-20: Dev regression sau khi tách app profile (27/11)

Ticket yêu cầu chạy lại Dev regression với profile `online-boutique` (mặc định): "số không đổi, hoặc giải thích".

| File | Nội dung |
|---|---|
| `dev-20261127T155621/` | `compare.py --split dev --investigators react --budget-usd-total 1`: 30 case Dev, `gpt-6-luna`, có RAG, giao thức `json`, `max_iterations` 12 (cùng cấu hình lượt G4-02 trong `../g4-02-luna/`) |

## Kết quả so với lượt G4-02 (react, cùng 30 case, cùng kho RAG)

| | hợp lệ | AC@1 | AC@3 | AC@1 service+fault | grounding | path hợp lệ | uncertain | cost median / max (USD) | thời gian median / p90 (s) |
|---|---|---|---|---|---|---|---|---|---|
| G4-02 (trước G4-20) | 30/30 | 0.933 | 1.000 | 0.433 | 1.000 | 0.933 | 6.7% | 0.003 / 0.006 | 41.2 / 58.2 |
| G4-20 | 30/30 | 0.933 | 1.000 | 0.400 | 1.000 | 0.933 | 6.7% | 0.003 / 0.007 | 36.7 / 53.0 |

- So cặp từng case với lượt G4-02:
  - AC@1 service: mỗi bên có 1 case chỉ mình đúng.
  - AC@1 service + fault: 2 case chỉ G4-02 đúng, 1 case chỉ G4-20 đúng. McNemar p = 1.0.
  - 11/30 case đổi top-1, phần lớn là đổi loại lỗi.
- Tổng chi 0,096 USD (cả embedding RAG). Có 2 tool call bị từ chối hoặc lỗi (re2-ob-0034, re2-ob-0046), là lời gọi
  sai tham số của LLM.

## Vì sao chênh 1 case không phải do G4-20

Với profile mặc định, đầu vào của agent **không đổi**:

- `rca_react.md` render ra trùng từng byte với bản trên `develop` (`211353f`). `prompts_sha256` trong `compare.json`
  khác lượt G4-02 vì file mẫu nay có placeholder `{{app_description}}`, `{{telemetry_notes}}`.
- Chạy `compare.py --split dev --investigators single,react --mock-llm` trên `develop` và trên branch, với LLM giả
  xác định:
  - react: 30/30 case giống hệt (bằng chứng, top-5, topology, số token prompt, kết luận).
  - single: chỉ khác số token prompt (+3–4 token mỗi case, do đổi cụm "(frontend chậm/lỗi …)" trong `rca_mvp.md`).
  - Kết quả mock không lưu vì không phải số đánh giá.

Vậy độ chênh đến từ chính `gpt-6-luna`: chạy lại cùng đầu vào vẫn ra kết luận khác. Mức dao động này đã thấy ở
G4-02, khi investigator single cho 0.433 rồi 0.367 với cùng prompt.

## Điều kiện chạy

- Kho RAG: Postgres pgvector local (`devbox/dev db`, cổng 5432), nạp lại bằng `scripts/ingest_knowledge.py` ngay
  trước lượt chạy: 35 mục runbook, 215 thẻ Train, đủ vector.
- Code: branch `feat/G4-20` trước khi commit (`211353f-dirty`). Không tune trên Dev; chạy một lần.
- Không có key Langfuse nên không có trace.
