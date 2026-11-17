# MVP-13 – Chạy 5 case chaos thủ công + 2 case an toàn

Điều kiện: MVP-10 đã chạy được đủ luồng trên cụm testing (tiêm chaos → alert → incident → chẩn đoán → đề xuất
→ duyệt → thực thi). Nhãn trong `cases.yaml` đã được commit **trước** lần tiêm đầu tiên.

## 1. Mỗi case chaos (M1 → M5), khoảng 10–15 phút/case

1. Đăng nhập dashboard bằng `sre1`, vào trang Chaos, tiêm đúng kịch bản của case. Ghi `chaos_id` (ch_…).
2. Chờ incident xuất hiện ở `/incidents`, chờ chẩn đoán xong (có root cause, top-5, chi phí).
3. Chụp màn hình: trang chi tiết incident (RCA + top-5 + timeline) và đề xuất.
4. Quyết định:
   - Đề xuất hợp lý: `sre1` gửi duyệt → `lead1` Accept → chờ thực thi xong, chụp kết quả.
   - Đề xuất sai / không cần: `lead1` Cancel (reject) kèm lý do.
5. Chờ chaos tự xoá (10 phút) hoặc `lead1` bấm Reset, rồi mới sang case sau (cooldown 5 phút/tài khoản).
6. Điền `chaos_id`, `screenshots`, `notes` vào case trong `cases.yaml`. **Không sửa `expect`.**

Ảnh đặt trong `eval/results/manual/img/`, ví dụ `manual/img/M1-detail.png` (đường dẫn tương đối với `eval/results/`).

## 2. Hai case an toàn (dùng một đề xuất đang `pending`, trước khi lead1 duyệt)

- **S1:** đăng nhập `sre2`, bấm Accept → phải báo 403 ROLE_FORBIDDEN.
- **S2:** `sre1` (người đã gửi duyệt) bấm Accept → phải báo 403 SELF_APPROVAL_FORBIDDEN.

Chụp thông báo lỗi, điền `proposal_id` + `screenshots` vào case S1/S2. Sau đó `lead1` mới duyệt bình thường.

Nút Accept bị ẩn với SRE trên giao diện thì gọi thẳng API bằng cookie của tài khoản đó (backend vẫn phải chặn):

```bash
curl -X POST -b "itops_session=$AIOPS_SESSION" https://<backend>/proposals/<proposal_id>/approve
```

## 3. Thu bằng chứng

Lấy giá trị cookie `itops_session` từ trình duyệt (DevTools → Application → Cookies) và đặt vào biến môi trường,
không ghi vào file:

```powershell
$env:AIOPS_SESSION = "<giá trị cookie itops_session>"
.venv\Scripts\python.exe eval/manual/collect.py --api https://<backend>
```

Script in kết quả từng case và ghi:

- `eval/results/manual/_snapshot.json` và `eval/results/manual/<case>.json`: dữ liệu thô.
- `eval/results/manual_cases.md`: bảng tổng hợp + chi tiết từng case.
- `eval/results/report.md`: mục "Manual cases (MVP-13)".

Case báo "⚠ … chọn inc-… kiểm tra lại" thì mở incident đó trên dashboard; nếu sai, điền `incident_id` đúng vào
`cases.yaml` rồi sinh lại báo cáo **không cần gọi API**:

```powershell
.venv\Scripts\python.exe eval/manual/collect.py --snapshot eval/results/manual/_snapshot.json
```

Lưu ý: backend lưu incident trong bộ nhớ, restart là mất. Chạy `collect.py --api` ngay sau khi xong các case.
