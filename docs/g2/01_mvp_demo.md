# MVP Demo — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố
## Thành viên nhóm Nico AI
| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603554 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603690 |

## Video

| Mục | Video ngắn (luồng MVP) | Video đầy đủ |
|---|---|---|
| Link | _…_ | https://youtu.be/VhdkPv_9JLo |
| Tiêu đề | _…_ | G07 - T060 - NicoAI - MVP AIOPS-03 |
| Độ dài | _…_ | 8:29 |
| Nội dung | Chỉ luồng chính: tạo sự cố → agent chẩn đoán → duyệt → thực thi → audit | Luồng chính và giải thích chi tiết từng màn hình |

Môi trường: cụm k3s testing, app demo Online Boutique, model `gpt-6-luna`.

## User flow trong video ngắn

| Mốc | Bước | Người dùng |
|---|---|---|
| _…_ | `sre1` đăng nhập, trang Tổng quan | SRE |
| _…_ | Trang **Chaos Experiments** → chọn kịch bản → Tạo sự cố | SRE |
| _…_ | Alert về qua webhook → trang Incidents hiện incident mới, các alert được gom vào | SRE |
| _…_ | Mở incident: root cause, fault type, propagation path, top-5 BARO, evidence (metrics / logs / traces), confidence, chi phí LLM | SRE |
| _…_ | Đề xuất của agent ("Nháp — chờ SRE gửi duyệt") kèm dry-run, rollback → **Gửi duyệt** → "Chờ Team Lead duyệt" | SRE |
| _…_ | `lead1` **Accept** (hoặc Cancel kèm lý do) → kiểm lại policy, dry-run lại, thực thi → "Đã thực thi", incident "Đã xử lý" | Team Lead |
| _…_ | Trang **Audit Logs**: mọi bước, kể cả lần bị chặn, có bản ghi và hash chain hợp lệ | Team Lead |
<a id="truy-cap-demo"></a>

## Truy cập demo

| Mục | Nội dung |
|---|---|
| Dashboard (testing) | http://100.116.60.61:30030/login. Cần Tailscale (IP nội bộ tailnet): liên hệ Leader để được mời vào tailnet |
| Không có Tailscale | Xem [video demo](https://youtu.be/VhdkPv_9JLo), hoặc dùng cách 2 / cách 3 ở [Tự chạy lại demo](#tu-chay-lai-demo) |
| Tài khoản | `sre2` (SRE: tạo sự cố, gửi duyệt) · `lead1` (Team Lead: Accept / Cancel, reset chaos). Quyền đầy đủ: [README §7](../../README.md#muc-7) |
| Mật khẩu | Nhóm gửi riêng cho mentor, không đưa lên repo |

<a id="tu-chay-lai-demo"></a>

## Tự chạy lại demo

Có 3 cách, tuỳ bạn vào được hệ thống thật hay không:

| Cách | Khi nào dùng | Xem được gì | Làm theo |
|---|---|---|---|
| **1. Dùng hệ thống thật (đầy đủ nhất)** | Có tài khoản dashboard và đã vào tailnet ([Truy cập demo](#truy-cap-demo)) | Giống video: tạo lỗi thật → agent chẩn đoán → duyệt → thực thi | [README §8 Luồng demo](../../README.md#muc-8) |
| **2. Chạy local** | Không vào được hệ thống thật, muốn thử backend | Tạo incident, gửi duyệt, Accept / Cancel, Audit. **Không** có chẩn đoán của agent (local không có metrics) | Cài theo [README §5](../../README.md#muc-5), tạo incident bằng lệnh `curl` ở [README §9](../../README.md#muc-9) |
| **3. Chỉ xem giao diện** | Muốn xem nhanh màn RCA, không cần backend | Đủ các màn hình với dữ liệu giả, đăng nhập mật khẩu bất kỳ | Chế độ mock ở [README §5.2](../../README.md#52-dashboard) |

Khi dùng hệ thống thật, lưu ý:
- Mỗi lúc chỉ có 1 sự cố.
- Mỗi tài khoản chỉ tạo được 1 sự cố / 5 phút.
- Sự cố tự xoá sau 10 phút (hoặc `lead1` bấm Reset).
- Mentor dùng `sre2`; `sre1` để nhóm dùng, tránh vướng giới hạn 5 phút.

Ảnh và số liệu của lần chạy thật: [04_eval_evidence.md](04_eval_evidence.md).
