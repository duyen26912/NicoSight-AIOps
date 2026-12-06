# Log sử dụng ngày 06/12 trên production (bản ẩn danh, G6-8)

Thư mục này chứa bằng chứng log cho [06_pilot_feedback_report.md §6](../../06_pilot_feedback_report.md#6-bằng-chứng-log-sử-dụng).
Bản thô được giữ ngoài repository.

| File | Nguồn | Phạm vi |
|---|---|---|
| [06-backend-access-log-2026-12-06.txt](06-backend-access-log-2026-12-06.txt) | `kubectl -n aiops logs deploy/aiops-backend -c backend --since=24h --timestamps` trên production, chạy ở lượt kiểm 14:15 ngày 06/12 (lưu lúc 14:17) | Pod `v2.8.0` từ khi khởi động (02:15:37) đến 14:17:25. Bản gốc có 8 084 dòng; bản này còn 714 dòng sau khi bỏ `GET /healthz`, `GET /health` (probe của Kubernetes) và `GET /api/v1/auth/me` (poll phiên đăng nhập). |
| [06-audit-log-2026-12-06.csv](06-audit-log-2026-12-06.csv) | Bảng `audit_log` trong Postgres production, đọc bằng `\copy` trong phiên chỉ đọc, xuất lúc 21:17 ngày 06/12 | Từ `at >= 2026-12-05 17:00Z` (00:00 giờ VN), 85 bản ghi (#108 đến #192), từ 08:53:50 đến 21:01:16 giờ VN. Các bản ghi #132 đến #159 chưa có ảnh chụp trong §6.5 nằm trong file này. |

Cột CSV: `id` (thứ tự trong hash chain), `at` (UTC), `at_vn` (UTC+7), `actor`, `action`, `target`, `outcome`,
`detail` (JSON). Thời gian trong access log đã ở giờ VN (`+07:00`).

## Ẩn danh

- Mỗi IPv4 được thay bằng một nhãn cố định trong cả hai file (`<ip-A>`, `<ip-B>`…), cổng nguồn bị xoá; `127.0.0.1` và
  `0.0.0.0` giữ nguyên. Mọi IP bị thay đều là IP nội bộ của cluster (`10.42.0.x`). Request từ trình duyệt đi qua host
  nginx, nên log không chứa IP công khai của người dùng.
- Không có email, user-agent, token hay cookie trong hai file. Actor chỉ là 3 tài khoản demo dùng chung (`sre1`,
  `sre2`, `lead1`), nên không gắn được thao tác với từng mã P1 đến P10.
