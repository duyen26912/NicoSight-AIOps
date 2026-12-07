# 1. Sơ đồ luồng (UI Flow)

![UI FLOW](assets/ui-flow.png)

<details>
<summary>Mã Mermaid của sơ đồ (sửa ở đây rồi xuất lại ảnh)</summary>

```mermaid
flowchart TD
    A["Tiêm sự cố (giám khảo)"]
    B["Đăng nhập"]
    C["Tổng quan"]
    D["Danh sách incident<br/>(lọc mức độ, service, thời gian, trạng thái)"]
    E["Chi tiết incident"]

    A -->|"Gom alert → incident"| C
    B -->|"SRE trực ca"| C
    B -->|"Sai thông tin"| B
    C -->|"Incident mới realtime"| D
    D -->|"Chọn incident"| E

    F["Đồ thị topology"]
    G["Log / metric gốc"]
    H["Evidence + top-5 suspects"]

    E -->|"Xem topology"| F
    F -->|"Click node"| G
    E -->|"Xem bằng chứng"| H

    I{"Confidence?"}
    J["SRE điều tra tiếp"]
    K["Đề xuất khắc phục<br/>dry-run · rollback · blast radius"]

    E -->|"Xem kết quả RCA"| I
    I -->|"Không chắc"| J
    J -->|"Tự tạo đề xuất"| K
    I -->|"Cao / TB"| K

    L["Hàng chờ phê duyệt"]
    M["Kiểm tra lại<br/>policy + dry-run"]
    N["Thực thi + audit log"]
    O["Rollback / escalate"]
    P["Hết hạn"]
    Q["Ghi audit log"]
    R["Post-mortem"]
    S["Lý do từ chối → memory (RAG)"]

    K -->|"Gửi duyệt (SRE thành requester)"| L
    B -->|"Team lead"| L
    L -->|"SRE / requester bấm duyệt → chặn (SoD)"| L

    L -->|"Team lead phê duyệt"| M
    M -->|"Không đạt → dừng, không thực thi"| Q
    M -->|"Đạt"| N

    N -->|"Thất bại"| O
    N -->|"Thành công"| R
    O --> Q

    L -->|"Quá 15 phút"| P
    P -->|"SRE gửi lại"| K
    L -->|"Từ chối kèm lý do"| S
    S --> Q
    P --> Q
    Q -->|"Sinh tự động"| R
```

</details>

# 2. Wireframe

Ví dụ trong wireframe là kịch bản demo `payment-memory-leak` (root cause payment, fault type mem). Nhãn `MỚI` / `SỬA` đánh dấu phần thay đổi so với bản nháp trước.

## 2.1. Đăng nhập

![Login](assets/01-login.png)

- Tài khoản demo: `sre1`, `sre2` (SRE; có 2 tài khoản để thử SoD) và `lead1` (Team Lead).
- Vai trò gắn với tài khoản, không có nút chọn vai trò, không SSO. Mật khẩu hash bằng argon2, cấp riêng khi demo.

## 2.2. Tổng quan

![Overview](assets/02-overview.png)

- Thẻ thống kê và danh sách incident mới nhất cập nhật realtime (≤ 5 giây, WebSocket).
- Topology đủ ~11 service Online Boutique; service nghi lỗi tô đỏ, propagation path viền đậm.
- **Tiêm sự cố:** 1 trong 7 kịch bản Chaos Mesh, chỉ trong `boutique`; mỗi lần 1 sự cố, tự xóa sau 10 phút, tối đa 1 lần / 5 phút mỗi tài khoản. **Reset môi trường** chỉ Team Lead thấy. Cả hai đều ghi audit log.

## 2.3. Danh sách incident

![Incident List](assets/03-incident-list.png)

- Mỗi dòng là một incident do hệ thống gom từ nhiều alert; không tạo incident thủ công.
- Lọc theo mức độ, service, thời gian, trạng thái. Mức độ của incident là mức cao nhất trong các alert đã gom.
- Confidence tính theo luật: 3/3 lần chạy khớp = Cao, 2/3 = Trung bình, còn lại = Không chắc.

## 2.4. Chi tiết incident

![Incident Detail](assets/04-incident-detail.png)

- **Topology** có propagation path; click service để xem metrics / logs gốc.
- **Evidence** theo metrics / logs / traces, mỗi mục có ID; evidence không có thật bị Verifier loại.
- **Kết luận của AI:** root cause, fault type, confidence, propagation path, top-5 suspects, giả thuyết đã loại, chi phí AI (Langfuse).
- Nút **Xem đề xuất khắc phục** và **Chạy lại chẩn đoán**. Confidence = Không chắc → không có đề xuất tự động, SRE tự tạo.

## 2.5. Đề xuất khắc phục (SRE)

![Remediation Proposal](assets/05-remediation.png)

- Mỗi đề xuất có thao tác, dry-run (`kubectl --dry-run=server`), rollback và blast radius (P1).
- Tự tạo đề xuất: MVP chỉ có `rollout restart` và `scale` (1–3 replica) trong `boutique`; P1 thêm `delete pod` (trừ redis-cart).
- Bấm **Gửi duyệt** → SRE thành requester, đề xuất hết hạn sau 15 phút. Không sửa được đề xuất sau khi gửi.
- Sau khi gửi duyệt, SRE không thấy nút Duyệt / Từ chối mà thấy "Đã gửi duyệt · chờ Team Lead" kèm hạn duyệt (PRD v2.41). Request Duyệt của SRE gọi thẳng API vẫn bị backend chặn, hiện lý do và ghi audit log.

## 2.6. Phê duyệt và thực thi (Team Lead)

![Approval & Execution](assets/06-approval-execution.png)

- Chỉ Team Lead duyệt, và phải khác requester. Từ chối thì bắt buộc ghi lý do; lý do được lưu vào memory.
- Duyệt xong thì **hệ thống tự thực thi**: kiểm tra lại policy → chạy lại dry-run → executor chạy. Bước kiểm tra không đạt thì dừng; thực thi lỗi thì rollback, rollback lỗi thì escalate.
- Quá 15 phút → hết hạn, nút Duyệt bị khóa, SRE phải gửi lại.

## 2.7. Audit log

![Audit Log](assets/07-audit-log.png)

- Ghi mọi thao tác thay đổi trạng thái, kể cả khi bị chặn: ai, vai trò, thao tác, đối tượng, lúc nào, kết quả.
- Chỉ ghi thêm (database chặn sửa / xóa); nút **Kiểm tra toàn vẹn** dò hash chain để phát hiện bản ghi bị sửa.

## 2.8. Post-mortem

![Post-mortem](assets/08-post-mortem.png)

- Tự sinh từ timeline và audit log: tóm tắt, timeline (kèm detection / diagnosis time), root cause, cách xử lý, kết quả.
- SRE sửa và lưu, Team Lead xem; tải về dạng Markdown.

# 3. Quy ước giao diện

- **Bố cục:** sidebar (Tổng quan · Incident · Audit log · Post-mortem), header (vai trò · tài khoản, đăng xuất), nội dung chính.
- **Màu:** đỏ = critical / thất bại / nghi lỗi · cam = high · vàng = medium / chờ xử lý · xanh lá = thành công · xanh dương = thông tin.
- **Trạng thái incident:** Mới → Đang chẩn đoán → Chờ duyệt → Đang thực thi → Đã xử lý; nhánh phụ: Không chắc, Bị từ chối, Hết hạn, Thất bại (PRD Hình 2).
- **Phân quyền:** nút sai vai trò bị backend chặn và hiện lý do, không chỉ ẩn nút.

# 4. Ánh xạ màn hình với yêu cầu

| Màn hình | Vai trò | Yêu cầu PRD |
|---|---|---|
| Đăng nhập | SRE, Team Lead | F7 |
| Tổng quan | SRE, Team Lead (reset: Team Lead) | F3, F10 |
| Danh sách incident | SRE, Team Lead | F1, F3, F8 |
| Chi tiết incident | SRE, Team Lead | F2, F7 |
| Đề xuất khắc phục | SRE | F4, F5 |
| Phê duyệt & thực thi | Team Lead | F4, F5, F9 |
| Audit log | SRE, Team Lead | F6 |
| Post-mortem | SRE (sửa), Team Lead (xem) | F8 |
