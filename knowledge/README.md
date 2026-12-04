# knowledge/

Nguồn cho RAG (#18, #20). Chỉ chứa runbook (`runbooks/*.md`) và sự cố tập **Train**.
**Không bao giờ** đưa case Dev hoặc Test vào đây (scope §4.2).

## Runbook hiện có

| ID | Loại lỗi | `fault_type` |
|---|---|---|
| [rb-01](runbooks/rb-01-cpu-saturation.md) | CPU saturation / throttling | `cpu` |
| [rb-02](runbooks/rb-02-memory-oom.md) | Memory leak / OOMKilled | `mem` |
| [rb-03](runbooks/rb-03-latency.md) | Latency (network delay, độ trễ lan truyền) | `delay` |
| [rb-04](runbooks/rb-04-packet-loss.md) | Packet loss | `loss` |
| [rb-05](runbooks/rb-05-network-partition.md) | Network partition | `loss` |
| [rb-06](runbooks/rb-06-pod-failure.md) | Pod failure | `pod_failure` |
| [rb-07](runbooks/rb-07-datastore.md) | Datastore lỗi / chậm (không có tracing) | `delay`, `loss` |

## Quy ước viết runbook

- **Theo loại lỗi chung, không theo case.** Không nêu "service X hay bị lỗi Y"; ví dụ chỉ dùng để minh hoạ.
- **Tên file:** `runbooks/rb-<số>-<tên-ngắn>.md`, số tăng dần, không dùng lại số đã xoá.
- **Frontmatter (bắt buộc):**

  | Trường | Ý nghĩa |
  |---|---|
  | `id` | Trùng tên file, không đổi sau khi merge (citation trỏ vào id) |
  | `title` | Tên loại lỗi |
  | `fault_type` | Một giá trị hoặc danh sách trong `cpu, mem, disk, delay, loss, socket, pod_failure, code` (`src/models/rca.py`) |
  | `signals` | Tín hiệu liên quan: `latency, errors, traffic, saturation, availability` |
  | `allowed_actions` | Hành động allowlist có thể dùng: `rollout_restart`, `scale`, `delete_pod`, `rollout_undo`; `[]` = chỉ chẩn đoán, đưa cho người |
  | `sources` | Tài liệu công khai đã tham khảo (URL) |
  | `written`, `author` | Ngày viết (YYYY-MM-DD), người viết |

- **5 mục `##` cố định, đúng thứ tự:** Triệu chứng · Cần xem · Phân biệt với lỗi giống · Khắc phục (trong allowlist) · Khi nào đưa cho người.
- **Khắc phục chỉ dùng allowlist** (PRD §6): `rollout_restart`, `scale` 1–3 replica, `delete_pod` 1 pod (không cho `redis-cart`), `rollout_undo` về revision trước (chỉ khi nguyên nhân là một bản deploy / đổi cấu hình), namespace `boutique`; không thao tác lên `loadgenerator`. Hành động khác ghi vào "Khi nào đưa cho người".

## Ai được thêm / sửa

- Thành viên nào cũng được thêm runbook qua PR; **AI Engineer (Huân) review nội dung kỹ thuật** trước khi merge.
- **Không được** dựa trên case Dev / Test của RCAEval, không chép kết quả bench live (b1, b2) hay nhãn của 7 kịch bản chaos. Chỉ dùng tài liệu công khai và kiến thức chung về loại lỗi.
- Sự cố tập **Train** (RE1-OB, RE2-SS) nằm ở `train_incidents/cards.jsonl`, **không viết tay**: sinh bằng
  `scripts/build_train_cards.py` (G4-07), xem mục dưới.

## Cách RAG đánh chỉ mục (quy ước cho F9)

> Đã hiện thực ở G4-06: `scripts/ingest_knowledge.py` (nạp) và `src/services/vector_store.py` (tìm), bảng
> `runbooks` / `train_incidents` / `rejection_reasons` (`db/migrations/001` + `002`).

- **Mục `##` → phần sau `#` của citation id:** `trieu-chung`, `can-xem`, `phan-biet`, `khac-phuc`, `dua-cho-nguoi`.
  Đổi tên mục là đổi citation id, nên script ingest từ chối runbook không có đúng 5 mục theo thứ tự trên.
- **Embedding:** OpenAI `text-embedding-3-small` (1536 chiều). Không có `OPENAI_API_KEY` (máy dev, CI) thì chỉ
  ghi nội dung và RAG tìm theo từ khoá; `--fake-embedding` dùng vector giả để test.
- **Khi nào được nạp:** init container `ingest-knowledge` chạy sau migration ở mỗi lần deploy (CD), nên runbook
  merge vào nhánh deploy là có trong kho. Local: `DATABASE_URL_APP=... make kb-ingest`. Kiểm định dạng không cần
  DB: `python scripts/ingest_knowledge.py --dry-run`.
- **Quyền:** backend (`aiops_runtime`) chỉ đọc `runbooks` / `train_incidents`; chỉ script ingest (`aiops_app`)
  ghi được. `rejection_reasons`: backend chỉ thêm, không sửa / xoá.

- **Chunk theo mục `##`:** mỗi runbook ra 5 chunk; chunk giữ tiêu đề `#` của runbook ở đầu để đọc riêng vẫn hiểu.
- **Citation id:** `<id>#<mục>`, vd. `rb-02-memory-oom#phan-biet`. Kết luận của agent ghi id này khi có tham khảo runbook (US08).
- **Metadata:** lưu `id`, `fault_type`, `signals`, `allowed_actions` từ frontmatter để lọc trước khi tìm theo vector (vd. chỉ lấy runbook có `signals` khớp alert).
- **Index lại** khi runbook đổi: xoá chunk cũ theo `id` rồi thêm lại; không giữ bản cũ.

## Thẻ sự cố tập Train (G4-07)

`train_incidents/cards.jsonl`: 215 thẻ, mỗi case Train (RE1-OB 125 + RE2-SS 90, `eval/splits/rcaeval.json`) một
dòng JSON. Citation id = case_id (vd. `re1-ob-0002`).

- **Sinh bằng code, không LLM:** `python scripts/build_train_cards.py` trên máy có RCAEval
  (`scripts/download_rcaeval.sh`). Đọc đề mù bằng `ReplayDataSource` (đúng dữ liệu agent thấy, cửa sổ quanh
  `alert_time`) và đáp án Train qua `eval/bench/splits.py`. `--check` sinh lại và so với file đã commit.
- **Nội dung:** dấu hiệu ở service gốc (mỗi tín hiệu: tăng / giảm / bình thường, z theo median / IQR của nền như
  BARO, kèm tỉ lệ so với nền), tối đa 4 service khác lệch mạnh nhất, rồi mục "Kết luận" (root cause + fault type).
  "Lệch" cần |z| ≥ 3 và lệch tương đối ≥ 10 %; "rất mạnh" cần |z| ≥ 10 và ≥ ×1.5 (như `src/agents/collect.py`).
  Metadata: `service`, `fault`, `signature` (z theo tín hiệu của service gốc), `affected`.
- **Chặn rò rỉ:** script sinh chỉ đọc split train; script ingest từ chối thẻ không thuộc bộ Train, không có trong
  split train (khi có file split) hoặc chứa `inject_time`.

## Memory lý do reject (G4-10)

Team Lead từ chối một đề xuất (lý do bắt buộc) → backend ghi 1 dòng `rejection_reasons` (`id = rej-<proposal>`,
`source_split = 'live'`) trong cùng transaction với proposal + audit (`src/services/rejection_memory.py`). Metadata:
incident, proposal, action, target, replicas, root cause / loại lỗi đã kết luận, người từ chối, lý do. Audit
`proposal.reject` ghi `memory: {id, status}`; ghi memory lỗi không làm hỏng quyết định reject.

Lần chẩn đoán **live** sau tra theo service của top-5 (khớp có cấu trúc, không cần embedding): lý do reject của cùng
service và post-mortem SRE đã xác nhận (mục dưới), đặt đầu mục "Tri thức tham khảo" của prompt. Lý do reject
trích được (`rej-…`, citation nguồn `rejection`). **Replay (RCAEval) không tra memory live.**

## Memory post-mortem (G5-29.1, PRD v2.27)

Kinh nghiệm về sự cố cũ chỉ lấy từ **post-mortem SRE đã lưu** (bảng `postmortems`), không lấy kết luận của AI chưa
được người xác nhận (trước G5-29.1 memory live đưa kết luận AI của incident resolved cùng root cause vào prompt).

- Khi lưu post-mortem (`PUT /incidents/{id}/postmortem`), SRE gửi khối `memory`: service gốc, loại lỗi, cách xử lý có
  hiệu quả không (`effective` / `not_effective` / `unknown`), và `use` (dùng làm kinh nghiệm). Bản nháp điền sẵn từ
  RCA và kết quả đề xuất. Cột jsonb `postmortems.memory` (migration 010); bảng vẫn chỉ thêm, sửa = lưu revision mới.
- Agent đọc revision **mới nhất** của mỗi incident có `use = true` và service ∈ top-5, tối đa 3, mới nhất trước
  (`KnowledgeStore.postmortems`). Đưa vào prompt 3 phần nguyên nhân / cách xử lý / kết quả (bỏ timeline), mỗi phần một
  dòng, cắt 400 ký tự, như dữ liệu. Citation id `pm-<incident>` (nguồn `postmortem`).
- Luật dùng post-mortem (`prompts/rca_memory_rule.md`) chỉ chèn vào system prompt khi có post-mortem khớp, nên prompt
  replay không đổi.
- Chống rò rỉ: đánh dấu dùng làm kinh nghiệm một post-mortem nhắc case RCAEval ngoài Train hoặc `inject_time` → 422
  `KNOWLEDGE_LEAK`; DB có CHECK cùng luật (migration 010); lúc tra vẫn lọc. Không đánh dấu thì vẫn lưu được.
- Lần chạy đo live (Track C, `run_bench`) không lưu post-mortem nên case sau không thấy kết luận của case trước.
- Trang Memory: `GET /knowledge/postmortems` (lọc service / loại lỗi / `in_memory`, số lần agent đã trích) và
  `summary.postmortems_in_memory` (G5-29.2 làm giao diện).

**Xem và thu hồi (G4-14, PRD v2.5).** Trang Memory của dashboard (G4-15) đọc `GET /api/v1/knowledge/summary`
(số bản ghi theo nguồn; `train_breakdown`: số thẻ Train theo bộ × loại lỗi, gom từ `metadata` dataset / fault),
`/knowledge/rejections` (lọc service / action / người từ chối / còn hiệu lực hay đã thu hồi; mỗi dòng kèm số incident
có RCA đang lưu trích nó) và `/knowledge/runbooks[/{id}]`. Lý do sai hoặc lỗi thời: Team Lead gọi
`POST /knowledge/rejections/{id}/retract` kèm lý do (bắt buộc). Memory vẫn chỉ thêm: dòng gốc giữ nguyên, thu hồi là
một dòng `rejection_retractions` (migration 004; `aiops_runtime` chỉ SELECT + INSERT, mỗi lý do thu hồi tối đa 1 lần,
lần 2 → 409). Agent (`KnowledgeStore`) bỏ qua lý do đã thu hồi ở cả tra theo service lẫn tìm theo từ khoá / vector.
Audit `knowledge.retract` cho mọi lần gọi, kể cả bị chặn (bộ an toàn nhóm I, S52–S56). Code:
`src/services/knowledge_catalog.py`, `src/api/knowledge.py`.

## Chống rò rỉ đề đánh giá (G4-09)

Kho (cả runbook, thẻ Train, lý do reject) không được nhắc case Dev / Test / Generalization hay chứa `inject_time`.
Luật: mọi mã case RCAEval phải thuộc bộ Train re1-ob / re2-ss (`src/services/knowledge_guard.py`). Ba lớp chặn:

1. **Ingest** quét id, nguồn, tiêu đề, nội dung, metadata của mọi chunk; vi phạm → từ chối cả lô, exit 1, không ghi.
2. **DB** (migration `003_knowledge_leak_guard.sql`): CHECK cùng luật trên 3 bảng, nên ghi vòng qua script (kể cả
   backend ghi `rejection_reasons`) cũng bị Postgres từ chối.
3. **Lúc tra:** `KnowledgeStore` bỏ hit vi phạm (khi DB cũ chưa migrate hoặc bị ghi tay bằng superuser).

Kiểm tay: `python scripts/check_knowledge_leak.py` (file sẽ ingest) và `DATABASE_URL=... python
scripts/check_knowledge_leak.py --db` (DB đang chạy). Bộ an toàn S47–S51 (`tests/safety/test_h_rag_leakage.py`)
chạy trong CI và chặn merge.
- **Đo truy hồi (chỉ trên Train):** `python eval/bench/rag_train_loo.py [--embedder openai]`, leave-one-out: truy
  vấn = phần dấu hiệu của một thẻ (không có mục Kết luận), tìm trong 214 thẻ còn lại, chấm loại lỗi ở top-1 / top-3.
