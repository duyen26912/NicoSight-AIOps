# G3-13: incident, proposal và audit trên PostgreSQL

`DATABASE_URL` có giá trị thì các factory dùng Postgres, không fallback sang RAM khi DB lỗi.
`IncidentService()`, `ProposalStore()` và `AuditLog()` vẫn có bản in-memory để unit test không cần DB.
Audit dùng DB khi có `DATABASE_URL`; `AUDIT_LOG_PATH` chỉ dùng ở chế độ không DB.
Ba tài khoản đăng nhập cố định vẫn dùng hash từ cấu hình; task này không thêm bảng users.

## Migration local

Sau `make db-up`, đặt URL owner **chỉ trong shell migration** rồi chạy:

```sh
DATABASE_URL_APP=postgresql://aiops_app:aiops_app@127.0.0.1:5432/aiops make db-migrate
# Không có make: python scripts/migrate_db.py
```

Migration SQL đánh số trong `db/migrations/`; runner lưu SHA-256, khóa chống hai lần chạy đồng thời,
và transaction bảo đảm toàn bộ đợt migration thành công hoặc rollback. Chạy lại không thay đổi dữ liệu;
sửa file đã áp dụng sẽ bị từ chối. Bootstrap role + extension vector phải chạy trước.

Process backend dùng `DATABASE_URL` của `aiops_runtime`, không nạp URL owner và không tự migrate; trên k3s migration chạy trong init container riêng (xem dưới).
Container Docker đã chứa runner và migration. Không đưa `DATABASE_URL_APP` vào `.env` dùng chung
cho runtime Docker Compose; truyền bằng biến môi trường của lệnh migration.

## Dữ liệu và đồng thời

- `incidents`: model incident/timeline, RCA, generation và thời điểm bắt đầu chẩn đoán (Unix timestamp).
- `alerts`: model alert, FK incident, index khử trùng alert firing theo `(source, dedup_key)`.
- `proposals`: model proposal, FK incident, trạng thái, hạn duyệt, dry-run và kết quả execution.
- `audit_log`: các cột contract, `prev_hash` và `hash`; runtime chỉ SELECT/INSERT. Trigger ALWAYS chặn
  UPDATE/DELETE/TRUNCATE kể cả khi cấp nhầm quyền. Owner cũng phải chủ động disable trigger mới sửa được.
- `runbooks`, `train_incidents`, `rejection_reasons`: bảng vector rỗng, có `source`, `source_split`, metadata.
  CHECK chặn split `dev`/`test`. Runbook chỉ nhận `runbook`; incident chỉ `train`; rejection chỉ `train`/`live`.
  Cột vector chưa cố định chiều, sẽ chốt cùng embedding model W3.

Pool giới hạn 10 connection mỗi tiến trình, tái kết nối khi connection hỏng. Khóa transaction Postgres
serialize grouping, diagnosis generation và quyết định proposal giữa các worker. Audit có khóa riêng cho
đuôi hash chain: id và hash được tính trong cùng transaction INSERT, không dùng sequence có thể tạo lỗ khi rollback.
Proposal, audit và timeline thay đổi cùng transaction; quyết định bị policy chặn vẫn commit audit blocked.
Khi approve, quyền chạy được giữ bằng trạng thái executing trong DB trước khi chạy dry-run/executor.

Repository incident tải lại snapshot dưới khóa ở mỗi lời gọi và chỉ ghi document thay đổi. Cách này phù hợp
quy mô MVP; nếu lịch sử lớn, cần chuyển sang truy vấn theo incident và phân trang, tránh tải toàn bộ lịch sử.

Dữ liệu persistent đã loại bỏ lý do giữ `replicas: 1` vì store RAM. Task này giữ nguyên số replica và strategy;
việc scale và kiểm thử recovery của tác vụ nền là việc riêng. Diagnosis treo có watchdog dùng timestamp DB;
proposal executing sau crash không tự chạy lại vì có thể đã tác động cluster, cần đối soát thủ công.

## Kiểm hash chain và test DB

```sh
python scripts/verify_audit_chain.py --db   # DATABASE_URL của runtime
python scripts/verify_audit_chain.py        # ưu tiên DB khi có URL
python scripts/verify_audit_chain.py data/audit.jsonl  # chọn rõ JSONL
make test-db
```

Exit 0 = chain đúng; 1 = dữ liệu/hash/id hỏng; 2 = không đọc được nguồn.
Test tích hợp dùng DB riêng đã bootstrap. Đặt `TEST_DATABASE_URL` (runtime), `TEST_DATABASE_URL_APP` (owner),
`TEST_DATABASE_URL_ADMIN` (superuser). `REQUIRE_DB_TESTS=1` làm thiếu URL thất bại thay vì skip, như CI.
Fixture test xóa dữ liệu trong DB test; không bao giờ trỏ các biến TEST này vào DB dùng thật.

CI chạy migration, test restart qua tiến trình Python mới, ghi audit đồng thời, approve cạnh tranh,
trigger sau cấp nhầm quyền và tamper-check: superuser disable trigger, sửa actor giữ nguyên hash,
enable lại trigger; script phải exit 1 đúng id bị sửa. Không chạy tamper-check trên DB dùng thật.

## Migration và kiểm restart trên k3s

CD tự migrate: init container `migrate` của Deployment `aiops-backend` (`infra/manifests/aiops/backend.yaml`)
chạy `scripts/migrate_db.py` bằng Secret `aiops-db-app` mỗi lần pod khởi động, trước container backend
(strategy `Recreate`, nên pod cũ đã dừng). Migration lỗi thì pod không Ready và bước rollout của `deploy.yml` báo đỏ.
File migration đã push là bất biến (sha256 trong `schema_migrations`); đổi schema bằng file số mới.

Chạy tay (vd. trước khi CD chạy, hoặc kiểm riêng) bằng kubeconfig operator có quyền tạo Job; CD `aiops-deployer` không có quyền này:

```sh
make -C infra aiops-db-migrate IMAGE=<backend-image-chua-code-G3-13>
```

Job ở `infra/jobs/aiops-db-migrate.yaml`: Secret `aiops-db-app`, nhãn `aiops.io/db-client: "true"`,
`automountServiceAccountToken: false`, chạy non-root, filesystem read-only. Runner retry kết nối để chờ
NetworkPolicy nhận IP pod mới. Chạy migration trước khi rollout backend dùng schema mới.

Sau khi image được phát hành và triển khai, lưu chi tiết một incident đã có proposal và audit:

```sh
# $BASE: backend URL; $COOKIE: cookie file đã đăng nhập; $ID: incident cần đối chiếu.
curl -fsS -b "$COOKIE" "$BASE/api/v1/incidents/$ID" > before-incident.json
curl -fsS -b "$COOKIE" "$BASE/api/v1/audit?limit=1000" > before-audit.json
kubectl -n aiops rollout restart deploy/aiops-backend
kubectl -n aiops rollout status deploy/aiops-backend --timeout=300s
curl -fsS -b "$COOKIE" "$BASE/api/v1/incidents/$ID" > after-incident.json
curl -fsS -b "$COOKIE" "$BASE/api/v1/audit?limit=1000" > after-audit.json
diff before-incident.json after-incident.json
```

Kiểm audit cũ vẫn còn, `chain_ok=true`; tạo thêm một hành động và kiểm chain tiếp tục.
Incident có tác vụ nền/alert mới hoặc proposal hết hạn có thể cập nhật hợp lệ trong lúc đối chiếu.
`SESSION_SECRET` phải cố định qua restart để cookie còn dùng được. Không scale replica trong bước này.

Kiểm restart container local và test tiến trình mới không thay cho bằng chứng restart pod trên k3s.
Máy hiện tại không có kubectl context của k3s; bước rollout ở trên cần thực hiện trên cluster sau phát hành.

## Kết quả kiểm tra local — 23/11/2026

- PostgreSQL 16.16 + pgvector 0.8.7 trong container riêng, bootstrap đúng role owner/runtime.
- `pytest tests/ -q -ra` với `REQUIRE_DB_TESTS=1`: **787 passed, 6 skipped**. Sáu test benchmark skip vì thiếu
  `pandas` (dependency benchmark tùy chọn); không test DB nào bị skip.
- Ruff trên `src/`, `tests/` và hai script migration/verify: pass. `git diff --check`: pass.
- `docker build -t aiops-backend:g313 .`: pass; Python 3.11, image chạy non-root.
- `pnpm lint`, `pnpm build` trong `web/`: pass.
- Migration bằng image, chạy lại: `already up to date`.
- API smoke trên backend container với runtime role: đăng nhập, ingest alert, tạo + submit proposal,
  lưu incident/audit, restart container, đối chiếu nguyên vẹn incident/alert/timeline/proposal/audit,
  reject proposal và kiểm bản ghi mới nối hash cũ: pass. Script verify DB: 5 bản ghi, chain nguyên vẹn.
- Chưa triển khai image hoặc restart pod k3s; chưa chạy CI từ xa. Không commit/push trong phiên này.
