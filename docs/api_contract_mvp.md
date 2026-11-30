# Contract API bản MVP (MVP-02)

Chốt ngày 16/11 để BE và FE làm song song. Nguồn sự thật là **model Pydantic** trong `src/models/` và
`/docs` (Swagger) khi chạy `make run`; trang này chỉ tóm tắt. Thiết kế đích vẫn là PRD §8.3, chỗ khác
biệt ghi ở cuối trang.

## Luồng demo

```
Chaos (MVP-09) ─▶ Alertmanager ─▶ POST /alerts/alertmanager ─▶ incident `new`
  ─▶ chẩn đoán nền (MVP-04: BARO MVP-08 + agent MVP-03) ─▶ `diagnosing`
  ─▶ `uncertain` (giao SRE)  hoặc  `awaiting_approval` + proposal `draft` do agent tạo
  ─▶ SRE bấm "Gửi duyệt"  (POST /proposals/{id}/submit → `pending`, SRE thành requester)
  ─▶ Team Lead bấm Accept (POST /proposals/{id}/approve → `executing` → `executed`, incident `resolved`)
     hoặc Cancel (POST /proposals/{id}/reject, bắt buộc lý do → `rejected`)
```

Trạng thái incident: `new, diagnosing, uncertain, awaiting_approval, executing, resolved, rejected, expired, failed`.
Trạng thái proposal: `draft, pending, executing, executed, rejected, expired, rolled_back, escalated`.

## Endpoint (base `/api/v1`)

| Endpoint | Ai gọi | Trả về | Trạng thái | Ticket |
|---|---|---|---|---|
| `POST /auth/login` · `POST /auth/logout` · `GET /auth/me` | mọi người | `User` (cookie `itops_session` httpOnly) | chạy | MVP-05 |
| `GET /auth/continue/{host}/{path}?{query gốc}` | trình duyệt, do nginx subdomain công cụ chuyển tới khi `auth_request` (`/auth/me`) trả 401 | 302 về `https://{host}/{path}?{query}` (đã đăng nhập) hoặc `/login?next=…`; host ngoài `SESSION_REDIRECT_HOSTS` → 400 `INVALID_REDIRECT` | chạy | G4-25 |
| `POST /alerts/alertmanager` | Alertmanager, header `Authorization: Bearer <ALERTMANAGER_WEBHOOK_TOKEN>`; thiếu / sai → 401 `UNAUTHENTICATED` | `{ok, results[]}` | chạy | US01, G3-22 |
| `POST /alerts/pagerduty` | mock PagerDuty, xác thực bằng `routing_key` (`PAGERDUTY_ROUTING_KEYS`) như Events API v2 | 202 | chạy | US01 |
| `GET /incidents?status=&service=&severity=` | SRE, Lead | `Incident[]` | chạy | |
| `GET /incidents/{id}` | SRE, Lead | `IncidentDetail` (`rca`, `proposals`) | chạy (`rca` = `null` tới khi chẩn đoán xong) | MVP-04 |
| `POST /incidents/{id}/diagnose` | SRE | 202 `{incident_id, status: "diagnosing"}`; 409 khi đang `diagnosing` / `executing` / đã `resolved` | chạy | MVP-04 |
| `POST /incidents/{id}/proposals` | SRE | 201 `Proposal` (`draft`, kèm dry-run + rollback) | chạy | MVP-06 |
| `GET /proposals/{id}` | SRE, Lead | `Proposal` | chạy | MVP-06 |
| `POST /proposals/{id}/submit` | SRE | `Proposal` (`pending`; gửi lại được khi `expired`) | chạy | MVP-06 |
| `POST /proposals/{id}/approve` `{comment?}` | Lead ≠ requester | `Proposal` (`executing`; dry-run lại lỗi → `escalated`) | chạy | MVP-06, MVP-07 |
| `POST /proposals/{id}/reject` `{reason}` | Lead | `Proposal` (`rejected`) | chạy | MVP-06 |
| `GET /audit?limit=` | SRE, Lead | `AuditLog` (`chain_ok`, `broken_at`) | chạy | MVP-06 |
| `GET /chaos/scenarios` | mọi người | `ChaosScenario[]` (7) | chạy | |
| `GET /chaos` · `POST /chaos {scenario}` · `POST /chaos/reset` | mọi người / Lead | `ChaosStatus` · 202 `ChaosRun` | chạy (cần đăng nhập) | MVP-09 |
| `GET /settings/monitoring` · `PUT /settings/monitoring {prometheus_url, grafana_url, jaeger_url, alertmanager_url}` | SRE, Lead / Lead (audit `settings.monitoring.update`) | `MonitoringSettings` (URL null = `http://<hostname>:<NodePort>`, `default_ports`, `app_namespace`); URL không phải http(s), có `user:pass@`, query / fragment → 422 | chạy | G4-23 |

**Đăng nhập (MVP-05):** route cần đăng nhập trả `401 UNAUTHENTICATED` khi thiếu / sai / hết hạn cookie;
sai vai trò trả `403 ROLE_FORBIDDEN` (`require_role` ở `src/api/deps.py`). Quyền đã gắn sẵn trên route
proposal (create/submit: SRE; approve/reject: Lead; get: cả hai) và `/audit`.

**HITL (MVP-06):** policy ở `src/hitl/policy.py` (allowlist, RBAC, SoD kiểm trước vai trò, hết hạn 15 phút tính
lười). Mọi lần gọi create/submit/approve/reject ghi đúng 1 bản ghi audit, kể cả bị chặn (401, 403, 404, 409, 410,
422); thực thi nền ghi thêm `executor.run` (actor `system`). Trạng thái incident đi theo Hình 2 PRD. Audit lưu
JSONL nếu đặt `AUDIT_LOG_PATH`; kiểm chuỗi: `python scripts/verify_audit_chain.py data/audit.jsonl`.

Endpoint chưa làm trả `501 {"error": {"code": "NOT_IMPLEMENTED", "message": "Chưa hiện thực, xem ticket MVP-xx"}}`.
Người làm ticket thay phần thân, **giữ nguyên đường dẫn, request và response model**; muốn đổi thì sửa model,
`web/lib/types.ts`, chạy lại `python scripts/gen_api_mocks.py` trong cùng PR.

## Lỗi

Mọi lỗi có dạng `{"error": {"code": "...", "message": "..."}}` (`src/api/errors.py`; riêng webhook PagerDuty giữ
dạng của Events API v2). Mã FE cần xử lý:

| HTTP | code | Khi nào |
|---|---|---|
| 401 | `UNAUTHENTICATED`, `INVALID_CREDENTIALS` | chưa đăng nhập; sai mật khẩu |
| 403 | `ROLE_FORBIDDEN` | SRE approve/reject, Lead submit, không phải Lead reset chaos |
| 403 | `SELF_APPROVAL_FORBIDDEN` | người approve là requester |
| 403 | `ACTION_NOT_ALLOWED` | ngoài allowlist hoặc ngoài namespace `boutique` |
| 404 | `NOT_FOUND` | |
| 409 | `INVALID_STATE`, `CHAOS_ALREADY_RUNNING` | sai trạng thái; đang có sự cố khác |
| 410 | `PROPOSAL_EXPIRED` | approve sau 15 phút |
| 422 | `VALIDATION_ERROR` | body sai (vd. reject thiếu `reason`, scale ngoài 1–3) |
| 429 | `CHAOS_COOLDOWN` | < 5 phút từ lần tiêm trước của tài khoản |

## Cho frontend

- Kiểu dữ liệu: `web/lib/types.ts` (test `tests/test_api/test_contract.py` báo lỗi nếu lệch model).
- Mock: `import { mocks } from "@/lib/mocks"` — 4 incident mẫu ở 4 tình huống: proposal `pending` (Accept/Cancel),
  proposal `draft` (Gửi duyệt), `uncertain`, `resolved`; kèm `me.sre1`/`me.lead1`, chaos, audit, `errors` theo code.
- `api()` trong `web/lib/api.ts` ném `ApiError` có `status` và `code`.

## Khác với PRD §8.3

- `GET /incidents/{id}` trả nguyên `proposals: Proposal[]` thay vì `proposal_ids`, và mọi endpoint `/proposals`
  trả nguyên `Proposal` (FE thay object, không cần ghép trường).
- Approve trả ngay `executing`; kết quả `executed`/`rolled_back`/`escalated` xem qua GET (theo dõi rollout tới
  3 phút, không giữ request).
- Thêm `GET /auth/me`, `GET /proposals/{id}`, `GET /chaos`, `GET /chaos/scenarios`.
- Webhook Alertmanager giữ response hiện có (`{ok, results[]}`), chưa đổi sang `{incident_id, action, …}`.
- G3-20: `WS /api/v1/ws` (cookie session, cùng origin) đẩy `incident.created` / `incident.updated` /
  `proposal.updated` / `sync.required` để dashboard tải lại REST ngay; polling 3 giây giữ làm dự phòng.
  Chỉ một chiều, không nhận lệnh. Chi tiết: `docs/realtime.md`.
