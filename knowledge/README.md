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
  | `allowed_actions` | Hành động allowlist có thể dùng: `rollout_restart`, `scale`; `[]` = chỉ chẩn đoán, đưa cho người |
  | `sources` | Tài liệu công khai đã tham khảo (URL) |
  | `written`, `author` | Ngày viết (YYYY-MM-DD), người viết |

- **5 mục `##` cố định, đúng thứ tự:** Triệu chứng · Cần xem · Phân biệt với lỗi giống · Khắc phục (trong allowlist) · Khi nào đưa cho người.
- **Khắc phục chỉ dùng allowlist** (PRD §6): `rollout_restart`, `scale` 1–3 replica, namespace `boutique`. Hành động khác ghi vào "Khi nào đưa cho người".

## Ai được thêm / sửa

- Thành viên nào cũng được thêm runbook qua PR; **AI Engineer (Huân) review nội dung kỹ thuật** trước khi merge.
- **Không được** dựa trên case Dev / Test của RCAEval, không chép kết quả bench live (b1, b2) hay nhãn của 7 kịch bản chaos. Chỉ dùng tài liệu công khai và kiến thức chung về loại lỗi.
- Sự cố tập **Train** (RE1-OB, RE2-SS) để ở thư mục riêng (vd. `train_incidents/`) khi làm F9, không trộn vào `runbooks/`.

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
