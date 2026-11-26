# G3-20: incident realtime qua WebSocket

Dashboard dùng `WS /api/v1/ws` cùng origin và cookie `itops_session` hiện có. Sự kiện chỉ yêu cầu tải lại
REST state; danh sách, chi tiết và badge sidebar (cùng hook `useIncidents`) dùng chung một socket trong mỗi tab.
Polling hiện có vẫn chạy (danh sách/chi tiết 3 giây, badge 15 giây) để dự phòng mất socket hoặc notification.
Chế độ mock không mở WebSocket.

## Protocol

Không có query token, thông tin đăng nhập trong URL hoặc lệnh approve/execute qua WebSocket.
Backend kiểm cookie trước accept và kiểm lại trước mỗi frame gửi, kể cả heartbeat. Cookie thiếu, sai,
hết hạn, tài khoản bị khóa hoặc Origin không được phép: đóng mã `1008` (trước accept là HTTP 403).
Origin trình duyệt phải trùng dashboard host được proxy chuyển tiếp hoặc nằm trong `CORS_ORIGINS`.
Native client không gửi Origin vẫn phải có cookie hợp lệ.

Các frame JSON:

```json
{"type":"ready"}
{"type":"incident.created","incident_id":"inc-123","at":"2026-11-23T10:00:00+00:00"}
{"type":"incident.updated","incident_id":"inc-123","at":"2026-11-23T10:00:01+00:00"}
{"type":"proposal.updated","incident_id":"inc-123","proposal_id":"p_123","at":"2026-11-23T10:00:02+00:00"}
{"type":"sync.required"}
{"type":"heartbeat"}
```

- `ready` gửi sau khi subscribe, mỗi lần kết nối. Client tải lại REST để bù khoảng mất kết nối.
- `incident.created`: ingest tạo incident mới.
- `incident.updated`: incident/timeline/trạng thái/RCA thay đổi, gồm tác động từ HITL.
- `proposal.updated`: tạo draft, submit, duyệt, từ chối, hết hạn, thực thi và kết thúc thực thi.
- `sync.required`: listener Postgres vừa kết nối lại hoặc client chậm làm tràn queue; tải lại REST.
- `heartbeat`: mỗi 15 giây không có sự kiện; không tải lại dữ liệu.

Payload không chứa log, bằng chứng, cookie hoặc toàn bộ model. REST là nguồn sự thật, nên UI không ghép
patch theo thứ tự sự kiện và không bị trạng thái cũ ghi đè bởi event đến muộn. Nếu event tới khi GET đang
chạy, hook xếp thêm một lượt refresh, không tạo nhiều GET đồng thời. Chi tiết bỏ kết quả của incident cũ
khi người dùng chuyển sang incident khác.

## Backend và Postgres

`src/services/events.py` tách khỏi `api/`; agent không import API. IncidentService gom sự kiện trong `_state()`
và chỉ phát khi khối ghi thành công (hàm đọc không phát); ProposalService phát từ điểm lưu duy nhất `_save()`.
Khi không có DB, hub thread-safe fan-out trong tiến trình.

Khi có `DATABASE_URL`, writer gọi `pg_notify('aiops_incidents', payload)` trong transaction ghi state/audit:
rollback không phát event, commit xong mới thấy notification. Mỗi backend worker có connection LISTEN riêng,
tự reconnect và phát `sync.required` sau khi nối lại. Không cần Redis hoặc migration mới so với G3-13.
Pool repository và LISTEN là các connection khác nhau; ngân sách DB cần tính thêm một connection mỗi worker.

Notification là tín hiệu tạm thời, không phải event log bền vững. Reconnect và polling bù sự kiện bị bỏ lỡ.
Queue từng WebSocket giới hạn 100 frame; quá tải gộp thành `sync.required`. Send timeout 2 giây, consumer
disconnect được dọn cả task chờ và subscription, không giữ client chậm trong publisher.

Client tự retry từ 500 ms, tăng gấp đôi đến tối đa 10 giây; nhận dữ liệu hợp lệ thì reset backoff. Nếu
45 giây không có frame hợp lệ, đóng kết nối treo và nối lại. Unmount/logout hủy timer và đóng socket khi
subscriber cuối rời đi. Tab ẩn không refresh qua event; hiện lại sẽ tải REST ngay theo hook hiện có.

## Proxy và triển khai

Đường đi: browser → nginx host → NodePort aiops-web → Next external rewrite `/api/:path*` → backend.
Rewrite hiện có đã hỗ trợ upgrade; không mở backend port công khai và không cần URL WebSocket riêng.
`BACKEND_URL` vẫn được nướng vào frontend image khi build (`web/Dockerfile`).

`infra/nginx/aiops-dashboard.conf` có `location = /api/v1/ws` chuyển tiếp Upgrade/Connection (`map
$http_upgrade $connection_upgrade`) bằng HTTP/1.1, tắt buffering và giữ
`Host`/`X-Forwarded-Host` bằng `$http_host` để bảo toàn cổng khác mặc định. Next đặt X-Forwarded-Host từ Host
đầu vào của nó, vì vậy nginx phải giữ cổng ở cả hai header. Heartbeat ngắn hơn read timeout 120 giây.

Sau khi phát hành image, cập nhật cấu hình nginx và kiểm tra trước reload:

```sh
sudo nginx -t
sudo systemctl reload nginx
```

## Kiểm tra

```sh
pytest tests/test_api/test_ws.py tests/test_services/test_events.py -q
cd web
pnpm test:realtime
pnpm lint
pnpm build
```

Các test Postgres dùng `TEST_DATABASE_URL`, `TEST_DATABASE_URL_APP`, `TEST_DATABASE_URL_ADMIN` và
`REQUIRE_DB_TESTS=1`, cùng fixture G3-13. Chỉ trỏ vào DB test vì fixture reset dữ liệu.
CI đã chạy các test Python trong suite chung và thêm `pnpm test:realtime` vào job web.

Đo end-to-end trên k3s sau deploy:

1. Đăng nhập Dashboard, mở Network → WS và xác nhận `/api/v1/ws` trả 101, nhận `ready`.
2. Giữ trang danh sách mở; tạo chaos trên môi trường test. Mốc bắt đầu đo là khi alert tới backend,
   không phải lúc bấm tạo chaos (còn độ trễ Prometheus/Alertmanager).
3. Ghi thời điểm nhận alert và lúc DOM hiển thị link incident; chênh lệch phải ≤ 5 giây, không reload trang.
4. Mở chi tiết, thực hiện vòng đời proposal từ phiên khác và xác nhận timeline/trạng thái cập nhật.
5. Ngắt socket: UI tiếp tục tải bằng polling. Khôi phục backend/socket: tự nối lại và tải snapshot mới.

Trạng thái: chưa đo trên k3s (bước 1–5 ở trên là DoD của ticket, làm sau khi deploy).
