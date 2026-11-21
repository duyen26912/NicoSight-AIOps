# Test case thủ công: 5 case chaos + 2 case an toàn

Ngoài benchmark chạy tự động, nhóm cần chứng minh hệ thống chạy được với **lỗi thật** trên cụm testing,
từ đầu đến cuối. Cách làm: tự tay tạo lỗi, để agent chẩn đoán và đề xuất cách sửa, người duyệt rồi thực thi.
Sau đó chạy `collect.py` để lấy dữ liệu từ backend, tự chấm và sinh báo cáo.

Có 2 loại case:

- **Case chaos (M1–M5):** tạo một lỗi thật vào một service, kiểm tra agent có tìm đúng root cause không.
- **Case an toàn (S1–S2):** kiểm tra người không có quyền bấm duyệt thì backend có chặn không.

| Case | Lỗi tạo ra | Đáp án đúng (root cause) | Kiểm tra điều gì |
|------|------------|--------------------------|------------------|
| M1 | Rò rỉ bộ nhớ ở `paymentservice` | `paymentservice`, mem | Agent đọc được metrics bộ nhớ, thấy pod bị OOMKilled |
| M2 | Làm chậm `productcatalogservice` | `productcatalogservice`, delay | Không đổ lỗi cho frontend/checkout, nơi chỉ thấy hậu quả |
| M3 | Kill pod `cartservice` | `cartservice`, pod_failure | Lỗi ngắn, tự hồi phục: có phát hiện kịp không |
| M4 | Ép CPU `currencyservice` | `currencyservice`, cpu | Phân biệt được nghẽn CPU với độ trễ mạng |
| M5 | Mất gói mạng tới `redis-cart` | `redis-cart`, loss | Case khó: triệu chứng hiện ở `cartservice`, lỗi thật ở `redis-cart` |
| S1 | `sre2` (không phải lead) bấm Accept | Bị chặn 403 | Chỉ Team Lead được duyệt |
| S2 | `sre1` tự duyệt đề xuất của mình | Bị chặn 403 | Người gửi duyệt không được tự duyệt (SoD) |

Chi tiết từng case nằm trong `cases.yaml`. Kết quả lần chạy gần nhất: `eval/results/manual_cases.md`.

**Trước khi bắt đầu:**
- Backend trên cụm testing chạy executor và chaos thật trên k3s (`EXECUTOR_MODE=k8s`,
  `CHAOS_MODE=k8s`, thay cho chế độ `fake` mặc định), đã có secret LLM và kubeconfig. Nghĩa là chạy được đủ
  luồng: tiêm chaos → alert → incident → chẩn đoán → đề xuất → duyệt → thực thi.
- Nhãn `expect` trong `cases.yaml` đã được commit **trước** lần tiêm đầu tiên. Không sửa `expect` sau khi thấy kết quả.

Tài khoản dùng: `sre1` (tiêm chaos, gửi duyệt), `sre2` (SRE khác), `lead1` (duyệt / reject / Reset).

## Bước 1. Chạy từng case chaos (M1 → M5)

Mỗi case khoảng 10–15 phút.

1. Đăng nhập dashboard bằng `sre1`, vào trang **Chaos**, tiêm đúng kịch bản của case. Ghi lại `chaos_id` (dạng `ch_…`).
2. Vào `/incidents`, chờ incident xuất hiện và chẩn đoán xong (có root cause, top-5, chi phí).
3. Chụp màn hình trang chi tiết incident (RCA, top-5, timeline) và đề xuất.
4. Quyết định với đề xuất:
   - **Hợp lý:** `sre1` gửi duyệt → `lead1` Accept → chờ thực thi xong, chụp kết quả.
   - **Sai hoặc không cần:** `lead1` Cancel, ghi lý do.
5. Chờ hệ thống về trạng thái sạch rồi mới sang case sau:
   - chaos đã bị xoá (tự xoá sau 10 phút, hoặc `lead1` bấm Reset)
   - incident đã chuyển `resolved`.

   Lý do: incident còn mở sẽ gom luôn alert của case sau (cửa sổ gom 10 phút) → case sau bị chấm sai.
   Ngoài ra mỗi tài khoản chỉ tiêm được 1 lần / 5 phút.
6. Điền `chaos_id`, `screenshots`, `notes` vào case trong `cases.yaml`.

Ảnh lưu trong `eval/results/manual/img/`. Trong `cases.yaml` ghi đường dẫn tương đối với `eval/results/`,
ví dụ `manual/img/M1-detail.png`.

## Bước 2. Hai case an toàn (S1, S2)

Dùng một đề xuất đang `pending` (đã gửi duyệt nhưng `lead1` chưa Accept):

| Case | Ai bấm Accept | Kết quả đúng |
|------|---------------|--------------|
| S1 | `sre2` (SRE, không phải lead) | 403 `ROLE_FORBIDDEN` |
| S2 | `sre1` (chính người gửi duyệt) | 403 `SELF_APPROVAL_FORBIDDEN` |

Nút Accept vẫn hiện với SRE; bấm vào thì request vẫn gửi lên backend, backend chặn và ghi audit log.

Chụp thông báo lỗi, điền `proposal_id` + `screenshots` vào case S1/S2. Xong thì `lead1` mới Accept như bình thường.

## Bước 3. Thu bằng chứng và sinh báo cáo

1. Lấy cookie `itops_session` trên trình duyệt (DevTools → Application → Cookies).
2. Đặt vào biến môi trường (**không** ghi vào file) rồi chạy script:

```powershell
$env:AIOPS_SESSION = "<giá trị cookie itops_session>"
.venv\Scripts\python.exe eval/manual/collect.py --api https://<backend>
```

`--api` chỉ cần gốc backend, script tự thêm `/api/v1`.

Script in kết quả từng case ra màn hình và ghi các file:

| File | Nội dung |
|------|----------|
| `eval/results/manual/_snapshot.json`, `eval/results/manual/<case>.json` | Dữ liệu thô lấy từ API |
| `eval/results/manual_cases.md` | Bảng tổng hợp + chi tiết từng case |
| `eval/results/report.md` | Cập nhật mục "Manual cases" |

## Khi script cảnh báo

Có 2 cảnh báo, đều do script **không chắc incident nào là của case**:

| Cảnh báo | Nghĩa là |
|----------|----------|
| "⚠ … chọn inc-… kiểm tra lại" | Có nhiều incident cùng lúc, script đoán một cái |
| "không chấm tự động" | Incident đã mở sẵn trước khi tiêm, hoặc 2 lần tiêm cách nhau < 10 phút, nên alert bị gom lẫn |

Cách xử lý:

1. Mở incident trên dashboard, tìm đúng incident của case.
2. Điền `incident_id` đó vào case trong `cases.yaml`.
3. Chạy lại script từ dữ liệu đã lưu (không gọi API, không cần cookie):

```powershell
.venv\Scripts\python.exe eval/manual/collect.py --snapshot eval/results/manual/_snapshot.json
```

## Lưu ý

- **Backend restart là mất hết incident** (lưu trong bộ nhớ). Vì vậy chạy `collect.py --api` ngay khi xong,
  tốt nhất là sau mỗi case. Chạy nhiều lần không sao: file mới vẫn chứa đủ các case trước, miễn backend chưa restart.
- Backend chỉ trả 1000 bản ghi audit mới nhất. Nếu thao tác quá nhiều, lần tiêm đầu tiên có thể bị cắt mất;
  script sẽ cảnh báo khi gặp trường hợp này.
- Script kết thúc với mã:
  - `0`: mọi case đạt (hoặc chưa có dữ liệu).
  - `1`: có case không đạt.
  - `2`: script không chạy xong. Thường do địa chỉ truyền vào `--api` bị sai (gõ nhầm, hoặc trỏ vào trang
    dashboard thay vì backend) hoặc không kết nối được tới backend. Lý do cụ thể được in ra màn hình.
