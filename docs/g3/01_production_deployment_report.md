# Production & Deployment Report — ITOPS-03 (NicoSight)

> Người thực hiện: Khuất Duy Hiếu (G6-1) · Thời điểm kiểm: **06/12/2026, 16:57–17:00 (UTC+7)**, sau khi deploy
> `v2.10.1`. Lượt kiểm đầu (14:15–14:25, trên `v2.8.0`) cung cấp số liệu log cho §4.\
> Production URL: **https://c5-app-t060.hieukd.dev**\
> Bản đang chạy: **`v2.10.1`**, commit **`a4adf4e`** (`a4adf4e23d8e5a0d122b50400bab9a4cd7b62357`, commit lúc
> 06/12 16:52 +07), `env: production`. Release:
> [v2.10.1](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/releases/tag/v2.10.1); backend và web khởi động lúc
> 06/12 16:57 +07.

## 1. Kết luận

| Tiêu chí (G6-1) | Kết quả | Bằng chứng |
|---|---|---|
| Truy cập cho người dùng pilot | **Đạt**: đăng nhập nhanh (demo-login) bật đến 20/12; 7 lượt đăng nhập thật từ 08:53 đến 13:26 ngày 06/12 | §2, §4 |
| Smoke test: login, incident, chẩn đoán, phê duyệt (xem), Trợ lý AI | **Đạt**: mọi luồng có request `200` từ phiên thật trong 24 giờ, **0 lỗi 5xx** (log của `v2.8.0`, xem §4 về phần khác với `v2.10.1`) | §4 |
| HTTPS, health check, frontend, backend, database, service phụ thuộc | **Đạt** trên `v2.10.1` | §3 |
| Production URL trong `README` | **Đạt**: [README.md](../../README.md) phần đầu và mục 6 | — |
| Version, commit, thời điểm kiểm | **Đạt** | đầu file |

Cách kiểm chỉ đọc: production chỉ được kiểm, không thay đổi gì. Lượt này chỉ gọi `GET` từ ngoài vào, `kubectl
get/logs` và chạy script chỉ đọc trong pod backend. Tôi không đăng nhập, không tạo incident và không tiêm chaos.
Luồng có đăng nhập được kiểm bằng access log của các phiên thật (pilot và nhóm) trong 24 giờ trước lúc kiểm. Lý
do: trang login có Cloudflare Turnstile nên script không đăng nhập được, và việc đó cũng không nên làm. Mã incident
và proposal trong log không gắn với người dùng nào.

## 2. Truy cập cho người dùng pilot

Gửi người pilot hướng dẫn dưới đây. Không có mật khẩu nào cần gửi.

1. Mở https://c5-app-t060.hieukd.dev (HTTPS, không cần VPN hay Tailscale).
2. Trang Đăng nhập → khung **Đăng nhập nhanh** → chọn tài khoản theo vai trò:

   | Tài khoản | Vai trò | Dùng cho |
   |---|---|---|
   | `sre1`, `sre2` | SRE | Xem incident, đọc chẩn đoán, gửi duyệt đề xuất, hỏi Trợ lý AI, tiêm chaos (Chaos Experiments) |
   | `lead1` | Team Lead | Xem đề xuất, Accept / Cancel, reset chaos |

3. Kịch bản dùng thử và form góp ý: theo G6-6 (`docs/g3/06_pilot_feedback_report.md`).

Quy tắc trong lúc pilot:

- **Accept / Cancel trên production chỉ làm khi có thành viên nhóm ngồi cùng** (G6-6): Accept sẽ restart hoặc scale
  service thật trong namespace `boutique`.
- Chaos: mỗi lúc 1 sự cố, mỗi tài khoản 1 lần / 5 phút, tự xoá sau 10 phút. Hai người dùng chung một tài khoản sẽ
  chung giới hạn này, nên nhóm chia `sre1` / `sre2` cho từng người.
- Tài khoản dùng chung nên audit log ghi tên tài khoản (`sre1`...), không ghi tên người. Để đối chiếu log với từng
  người, người hỗ trợ ghi giờ bắt đầu và kết thúc phiên (G6-6, bước 2).
- Đăng nhập nhanh tự tắt sau `2026-12-20 23:59 +07` (`AUTH_DEMO_LOGIN_UNTIL`). Sau mốc đó chỉ còn đăng nhập bằng mật
  khẩu.
- Grafana, Prometheus, Jaeger, Alertmanager (subdomain `c5-<app>-t060.hieukd.dev`) dùng chung phiên đăng nhập của
  dashboard và chỉ cho đọc.

## 3. Hạ tầng, HTTPS và health check

### 3.1 HTTPS

| Kiểm tra | Kết quả |
|---|---|
| Chứng chỉ | `CN=hieukd.dev`, SAN `hieukd.dev, *.hieukd.dev`, cấp bởi Google Trust Services `WE1`, hiệu lực 12/11/2026 → 10/02/2027 |
| HTTP → HTTPS | `http://c5-app-t060.hieukd.dev/login` → `301` sang `https://…/login` |
| HSTS | `strict-transport-security: max-age=31536000` |
| Đường vào | Cloudflare → nginx của host (TLS) → `aiops-web` (Next.js) → `aiops-backend`; không mở port mới |

### 3.2 Endpoint công khai (không đăng nhập)

| Request | Mã | Thời gian | Ý nghĩa |
|---|---|---|---|
| `GET /version` (web) | 200 | 0,61 s | `v2.10.1`, `a4adf4e`, `env: production` |
| `GET /api/v1/version` (backend) | 200 | 0,39 s | cùng version / commit với web |
| `GET /login` | 200 | 0,37 s | frontend chạy |
| `GET /api/v1/auth/demo-login` | 200 | — | `enabled: true`, đến `2026-12-20T23:59:00+07:00` |
| `GET /api/v1/auth/turnstile` | 200 | — | Turnstile bật |
| `GET /api/v1/auth/me`, `/api/v1/incidents`, `/api/v1/changelog` | 401 `UNAUTHENTICATED` | — | API cần đăng nhập |
| `POST /api/v1/alerts/alertmanager` không token | 401 | — | webhook cần bearer token |
| `GET /health`, `GET /healthz` qua URL công khai | 307 → `/login` | — | web chặn khi chưa đăng nhập; kiểm từ trong cluster ở §3.3 |
| `https://c5-{grafana,prom,jaeger,alert}-t060.hieukd.dev/` | 302 → login dashboard | — | công cụ giám sát nằm sau login (G4-25) |
| `https://c5-ob-t060.hieukd.dev/` | 200 | — | Online Boutique (hệ thống được giám sát) |

### 3.3 Backend và database (trong cluster, `doan-prod`)

`GET /health` gọi từ trong pod backend:

```json
{"status":"ok","env":"production","version":"v2.10.1",
 "db":{"configured":true,"ok":true,"user":"aiops_runtime","server_version":"16.16 (Debian 16.16-1.pgdg12+1)","vector":"0.8.7"},
 "langfuse":"on (production)","app_profile":"online-boutique (boutique)"}
```

- Audit log: `python scripts/verify_audit_chain.py --db` trong pod backend → `OK: 130 bản ghi, hash chain nguyên vẹn
  (PostgreSQL audit_log)`, exit 0.
- Node k3s `v1.37.2+k3s1`, `Ready`, tuổi 16 ngày.

| Workload (`aiops`) | Image | Trạng thái |
|---|---|---|
| `aiops-backend` | `ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:v2.10.1` | 1/1 Running, 0 restart |
| `aiops-web` | `ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-web:v2.10.1` | 1/1 Running, 0 restart |
| `aiops-postgres` | `pgvector/pgvector:0.8.7-pg16` | 1/1 Running, 16 ngày |
| `aiops-postgres-backup` (CronJob) | — | 3 lượt sao lưu gần nhất `Completed` |

### 3.4 Service phụ thuộc

| Thành phần | Kết quả |
|---|---|
| Toàn cluster | 32 pod, không pod nào khác `Running` / `Completed` |
| Online Boutique (`boutique`, 12 pod) | Tất cả `1/1 Running`. `cartservice` tạo lại lúc ~13:28, do lượt chaos `cart-pod-kill` (`POST /api/v1/chaos` 202 lúc 13:28:20); Chaos Mesh báo `Recovered` |
| Prometheus | 15 target `up == 1` (kubelet, coredns, kube-state-metrics, node-exporter, apiserver, operator, otel-collector, grafana, prometheus, alertmanager); `count(up == 0)` rỗng |
| Alertmanager → backend | 18/19 webhook trong 24 giờ trả `200`; 1 lần `401` là request không có token. Alert `Watchdog` đang firing như thiết kế |
| OTel Collector, Jaeger, Grafana, Chaos Mesh | Pod `Running` |
| Langfuse (Cloud) | `on (production)` |
| LLM (OpenAI) | `POST /api/v1/chat/stream` trả 200 lúc 09:20 và 13:29 (§4) |

## 4. Smoke test các luồng (access log backend, 24 giờ trước 14:16 ngày 06/12)

Log này lấy từ pod backend `v2.8.0` ở lượt kiểm đầu. Các lần deploy sau thay pod mới nên log cũ không còn trên
cluster. Phần ứng dụng khác nhau giữa `v2.8.0` và `v2.10.1` (`git diff --stat 35e149c v2.10.1 -- src web prompts
infra`) gồm:

- luật gợi ý loại lỗi của agent chẩn đoán bật mặc định (`DIAGNOSE_REACT_HINT_RULE`, `prompts/rca_fault_hint_rule.md`,
  `src/evidence/fault_hint.py`);
- sidebar: mục Đánh giá tạm ẩn (trang `/eval` vẫn còn) (`web/components/app-nav.ts`);
- tour hướng dẫn khi đăng nhập lần đầu (G5-39, `web/components/product-tour.tsx`);
- thẻ Tổng Incidents và MTTR ở trang Tổng quan (G6-6, `web/app/_dashboard/`).

Không có thay đổi ở API, đăng nhập, HITL hay database. Trên `v2.10.1`, các endpoint công khai và health ở §3 đều đã
kiểm lại.

Nguồn: `kubectl -n aiops logs deploy/aiops-backend -c backend --since=24h`. Có 8.084 dòng, đếm theo route (bỏ id).
Toàn bộ request: 7.172 × `200`, 2 × `202`, 1 × `204`, 8 × `302`, 857 × `401`, 3 × `404`, **0 × `5xx`**. Mã `401`
chủ yếu là `GET /auth/me` của trang chưa đăng nhập, `404` là lượt dò `/api/v1/health`, `/api/v1/healthz`,
`/api/v1/readyz` của chính lượt kiểm này.

| Luồng | Request (24 giờ) | Kết quả |
|---|---|---|
| Đăng nhập | `POST /auth/demo-login` × 7 (sre1, sre2, lead1; 08:53–13:26), `POST /auth/logout` × 1 | 200 / 204 |
| Danh sách incident | `GET /incidents` × 292 (dashboard poll) | 200 khi đã đăng nhập |
| Trang chẩn đoán | `GET /incidents/<id>` + `/context` cho 4 incident (`inc-dea3cdc4fc`, `inc-736454fe6b`, `inc-85fb8fc9e7`, `inc-249779e333`), `GET /incidents/<id>/trace` × 1 | 200 |
| Phê duyệt (chỉ xem) | `GET /proposals/<id>` × 56 (4 đề xuất) | 200 |
| Trợ lý AI | `POST /chat/stream` × 2 (09:20, 13:29); `POST /incidents/<id>/commander` × 1 | 200 |
| Audit log | `GET /audit` × 21 | 200 |
| Trang khác | knowledge (summary, runbooks, rejections, postmortems), finops, eval, chaos, settings | 200 |
| Chaos | `POST /chaos` × 2 (09:24, 13:28) | 202 |
| Công cụ giám sát | `GET /auth/continue/c5-grafana-…`, `…/c5-alert-…` | 302 về công cụ |

Ghi chú: Accept / Cancel không có trong log 24 giờ. Ticket yêu cầu luồng phê duyệt "chỉ xem", nên lượt kiểm này
không bấm. Luồng duyệt đã được kiểm ở G6-3
([03_safety_guardrails_validation.md](03_safety_guardrails_validation.md)) trên code của `v2.8.0`. Từ `v2.8.0` đến
`v2.10.1`, `src/hitl`, `src/api`, `tests/safety` và `tests/test_hitl` không đổi dòng nào
(`git diff 35e149c v2.10.1` rỗng trên các đường dẫn này).

## 5. Deploy và rollback

- `develop` → CI build image `sha-<commit>` → tự deploy **testing**. Production chỉ nhận **bản release**: annotated
  tag `vX.Y.Z` trên `main` (`make release`) → `.github/workflows/release.yml` gắn tag cho image đã qua CI (không
  build lại) → `deploy.yml` environment `production`. Các lượt release ngày 06/12 (giờ VN), đều `success`:
  `v2.8.0` (02:14), `v2.9.0` (15:13: luật gợi ý loại lỗi, sidebar), `v2.9.1` (15:57: chỉ sửa `CHANGELOG.md`),
  `v2.10.0` (16:35: tour hướng dẫn, thẻ Tổng quan) và `v2.10.1` (16:56: ẩn mục Đánh giá ở sidebar).
- Trước mỗi lần tạo tag đã kiểm production không có chaos hay chẩn đoán nào đang chạy. Mỗi lần deploy, backend và web
  khởi động lại trong khoảng 1 phút.
- Kiểm nhanh bản đang chạy: `curl https://c5-app-t060.hieukd.dev/api/v1/version` (backend) và `/version` (web), hoặc
  trang Cài đặt.
- Rollback: Actions → Deploy → Run workflow, `environment = production`, `tag = <bản release cũ>`. Tag release
  không xoá hay dời.

## 6. Rủi ro còn lại

| Rủi ro | Mức | Xử lý |
|---|---|---|
| Tài khoản dùng chung: audit không phân biệt từng người pilot | Thấp | Ghi giờ phiên theo người (G6-6); hệ thống chỉ có 3 tài khoản cố định theo PRD (F7) |
| Demo-login không mật khẩu, ai có URL đều vào được | Trung bình | Turnstile chặn bot; tự tắt sau 20/12; Accept chỉ làm khi có người của nhóm; allowlist chỉ `rollout_restart` / `scale` trong `boutique`, có rollback |
| Một node, Postgres một replica | Trung bình | Phục hồi và sao lưu: xem báo cáo G6-4 ([04_reliability_recovery_report.md](04_reliability_recovery_report.md)) |
| `/health` không gọi được qua URL công khai khi chưa đăng nhập | Thấp | Giám sát từ ngoài dùng `/api/v1/version`; `/health` gọi trong cluster |
