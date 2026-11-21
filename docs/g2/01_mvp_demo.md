# MVP Demo — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố
## Thành viên nhóm Nico AI
| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603554 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603690 |

## Video

| Mục | Nội dung |
|---|---|
| Link | https://youtu.be/VhdkPv_9JLo |
| Tiêu đề | G07 - T060 - NicoAI - MVP AIOPS-03 |
| Độ dài | 8:29 |
| Môi trường | Cụm k3s testing, app demo Online Boutique, model `gpt-6-luna` |

## User flow trong video

| Mốc | Bước | Người dùng |
|---|---|---|
| _…_ | Đăng nhập, trang Tổng quan | SRE |
| _…_ | Trang Chaos → chọn kịch bản → Tạo sự cố | SRE |
| _…_ | Alert về qua webhook → trang Incidents hiện incident mới, các alert được gom vào | SRE |
| _…_ | Mở incident: root cause, fault type, propagation path, top-5 BARO, evidence (metrics / logs / traces), confidence, chi phí LLM | SRE |
| _…_ | Đề xuất draft của agent kèm dry-run, rollback → Gửi duyệt | SRE |
| _…_ | Accept (hoặc Cancel kèm lý do) → backend kiểm lại policy, dry-run lại, thực thi → `executed` | Team Lead |
| _…_ | Trang **Audit**: mọi bước, kể cả lần bị chặn, có bản ghi và hash chain hợp lệ | Team Lead |


## Tài khoản demo

| Tài khoản | Vai trò | Được làm |
|---|---|---|
| `sre1`, `sre2` | SRE | Xem incident, tạo / gửi duyệt đề xuất, tạo sự cố |
| `lead1` | Team Lead | Accept / Cancel đề xuất, reset chaos |

Mật khẩu không nằm trong repo, hỏi Team Lead của nhóm.

## Tự chạy lại demo

Có 3 cách, tuỳ bạn có quyền vào cụm k3s hay không:

| Cách | Khi nào dùng | Xem được gì | Làm theo |
|---|---|---|---|
| **1. Trên cụm (đầy đủ nhất)** | Có tài khoản dashboard | Giống video: tạo lỗi thật → agent chẩn đoán → duyệt → thực thi | [README §8 Luồng demo](../../README.md#muc-8) |
| **2. Chạy local** | Không vào được cụm, muốn thử backend | Tạo incident, gửi duyệt, Accept / Cancel, Audit. **Không** có chẩn đoán của agent (local không có metrics) | Cài theo [README §5](../../README.md#muc-5), tạo incident bằng lệnh `curl` ở [README §9](../../README.md#muc-9) |
| **3. Chỉ xem giao diện** | Muốn xem nhanh màn RCA, không cần backend | Đủ các màn hình với dữ liệu giả, đăng nhập mật khẩu bất kỳ | Chế độ mock ở [README §5.2](../../README.md#muc-5) |

Khi chạy trên cụm, lưu ý:
- Mỗi lúc chỉ có 1 sự cố.
- Mỗi tài khoản chỉ tạo được 1 sự cố / 5 phút.
- Sự cố tự xoá sau 10 phút (hoặc `lead1` bấm Reset).

Không tự chạy được thì xem ảnh và số liệu của lần chạy thật: [04_eval_evidence.md](04_eval_evidence.md).
