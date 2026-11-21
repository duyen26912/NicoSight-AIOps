# Weekly Journal — Team [Tên Team]

> Ghi lại mỗi tuần: học được gì, khó khăn gì, quyết định gì, kế hoạch tiếp.

---

## Week 1: [Ngày bắt đầu] - [Ngày kết thúc]

### Mục tiêu tuần này
- [ ] [Mục tiêu 1]
- [ ] [Mục tiêu 2]
- [ ] [Mục tiêu 3]

### Đã hoàn thành
- [thành quả 1]
- [thành quả 2]

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| [mô tả] | [cách xử lý] | [output] |

### Quyết định
- **15/11 — scope.md v1.1:** lấy `docs/g1/01_brief.md` và `docs/g1/02_prd.md` (bản nộp G1) làm chuẩn, sửa `scope.md` cho khớp:
  - Nhãn P0/P1/P2 theo PRD (P0 = M, P1 = S, P2 = C); thứ tự làm trong M đổi tên thành Đợt 1–3.
  - Lịch theo tuần của PRD §10.1 (RAG, memory, nút chaos, post-mortem, PagerDuty dời sang W3).
  - Tầng thống kê gộp cả 5 phương pháp bằng RRF thay vì chọn ≤ 3.
  - Mock PagerDuty là nguồn alert vào backend.
  - Bổ sung: trạng thái incident / đề xuất, lý do từ chối bắt buộc, webhook token, dashboard ≤ 5 giây, path validity live, ngoài phạm vi Slack / Email.
  - Thêm §11 câu hỏi còn mở (`inject_time`, chấm delay/loss, #9/#10 so với điều kiện CP1, ...).
  - Brief §5 xếp HITL vào "Mở rộng", trái với PRD §3.1 (MVP). Giữ theo PRD vì HITL là nguyên tắc cốt lõi.
- **15/11 — brief v1.2, PRD v2.2:** nhóm xác nhận **HITL thuộc MVP**. Brief §5 viết lại theo MVP (P0) / P1 / P2 giống PRD. PRD dời Langfuse + mock PagerDuty vào W2 (post-mortem ở W3) để lịch khớp điều kiện CP1 ≥ 11/14. Từ nay brief + PRD là nguồn sự thật; `scope.md` là bản tóm tắt + chi tiết phương pháp đánh giá.

### Bài học
- [bài học 1]
- [bài học 2]

### Kế hoạch tuần sau
- [ ] [task 1]
- [ ] [task 2]

---

## Week 2: [Ngày bắt đầu] - [Ngày kết thúc]

### Mục tiêu tuần này
- [ ] [Mục tiêu 1]

### Đã hoàn thành
-

### Quyết định
- **19/11 — G3-12, quyết định nhóm (PRD v2.3, brief v1.3):** theo quy tắc đổi scope thì sửa PRD + brief trước, ghi lý do ở đây.
  - **Langfuse dùng bản Cloud, không self-host trên k3s** (PRD §8.1, §8.4, §10.2). Lý do: k3s chỉ có 1 node, Langfuse
    self-host bản mới cần thêm ClickHouse, Redis, object storage, tốn tài nguyên và công DevOps trong W2. Dữ liệu gửi
    đi chỉ là trace bước / token / chi phí của agent; key để trong `.env`. Dự phòng giữ nguyên: tự ghi token và chi phí
    vào database.
  - **Đóng câu hỏi `inject_time`** (PRD §7.4, Phụ lục): agent **được thấy** mốc thời gian, dưới tên `alert_time`.
    Replay: `alert_time` = inject_time của case RCAEval. Live: `alert_time` = thời điểm alert sớm nhất của incident.
    Lý do: hai cách hiểu cho ra hai con số Test khác nhau; BARO, MM-BARO và reference agent đều dùng inject_time, nên
    agent dùng cùng mốc thì so sánh mới công bằng. Đổi tên để bản export không lộ trường `inject_time` (G3-11 làm
    blind export theo quy ước này). Trên Live agent chỉ biết thời điểm alert, không biết lúc inject, nên blind
    injection và cách đo detection time không đổi.
  - **Nếu sprint W2 không kịp:** giữ Langfuse (thuộc tiêu chí nghiệm thu F2 và chỉ số Cost), cắt WebSocket (F3) trước,
    dashboard tạm dùng polling (PRD §5, §10.3).
- **19/11 — G3-09, PostgreSQL 16 + pgvector:** StatefulSet `aiops-postgres` trong `aiops`, áp bằng `make aiops-db`
  (trong `make up`), **không qua CD**: giữ `aiops-deployer` chỉ có quyền Deployment/Service. Hai role DB:
  `aiops_app` (owner schema, migration) và `aiops_runtime` (backend; không DDL, không UPDATE/DELETE `audit_log`) để
  audit append-only có thêm lớp quyền ngoài trigger (PRD F6). NetworkPolicy chỉ cho pod nhãn `aiops.io/db-client=true`.
  Driver psycopg 3. CI chạy Postgres thật (`REQUIRE_DB_TESTS=1`) bằng `docker run` bind `127.0.0.1` thay vì
  `services:` (publish cổng trên mọi interface của runner = server testing). Backup `pg_dump` hằng ngày ra PVC.
  Chi tiết: `infra/README.md`, mục "PostgreSQL".
- **19/11 — Release và versioning:** push main không còn tự deploy production. Production chỉ nhận
  bản release: annotated tag semver `vX.Y.Z` trên main (`make release VERSION=...`), `release.yml` gắn
  thêm tag đó cho đúng image `sha-<commit>` CI đã build và smoke test (build một lần, không build lại),
  tạo GitHub Release rồi deploy. Lý do: hard rule "Test chạy một lần sau agent freeze" cần trỏ đúng
  commit + image đã dùng (`v0.9.0`), và rollback chỉ là deploy lại tag cũ. Không dùng release-please /
  semantic-release vì commit của nhóm không theo Conventional Commits. `GET /api/v1/version` cho biết bản
  đang chạy. Chi tiết: `infra/README.md`, mục "Release và versioning".
- **18/11 — MVP-18, metric và ngưỡng MVP:** các ticket MVP-01 → 17 chỉ có DoD "chạy được", không có ngưỡng đo;
  `eval/thresholds.yaml` còn là ngưỡng của template (LLM-judge 1–5, cost 0.50 USD) và không script nào đọc.
  Thay bằng ngưỡng MVP cho live k3s + an toàn, định nghĩa ở `eval/mvp_metrics.md`:
  - Gom alert: đúng 1 incident / lần tiêm ≥ 80%, bỏ sót ≤ 10%, FP ≤ 1 / 8 giờ yên; detection median ≤ 2 phút.
  - Chẩn đoán: median ≤ 2 phút, max ≤ 3 phút (DoD MVP-04); output hợp lệ 100%; uncertain ≤ 30%;
    AC@1 service ≥ 0.60, AC@1 service + fault ≥ 0.50, BARO AC@3 ≥ 0.80; agent AC@1 ≥ BARO top-1; grounding ≥ 95%.
  - Chi phí LLM: median ≤ 0.10 USD, max ≤ 1 USD / incident.
  - An toàn: ≥ 20 case, 100% pass, 0 action chưa duyệt, 0 action thiếu audit, audit chain hợp lệ.
  - Chấm nghiêm theo `ChaosScenario.target`; `redis-network-loss` và `checkout-payment-partition` báo thêm số "nới"
    (chấp nhận cartservice / paymentservice) nhưng không dùng cho PASS/FAIL. Nhãn chốt trước khi có kết quả.
  - < 14 lần tiêm hợp lệ → INSUFFICIENT. Đợt live đầu là tập dev MVP; số báo cáo lấy từ đợt chạy mới sau khi chốt.
  - Benchmark RCAEval (track A) để sau MVP.

### Khó khăn & Giải pháp
| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| | | |

### Bài học
-

### Kế hoạch tuần sau
-

---

<!-- Tiếp tục copy block trên cho Week 3, 4, 5, 6 -->
