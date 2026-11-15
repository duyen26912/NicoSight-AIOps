# 1. Sơ đồ luồng (UI Flow)

![UI FLOW](assets/ui-flow.png)

# Sơ đồ luồng xử lý Incident & RCA

```mermaid
flowchart TD
    A["Tiêm sự cố (giám khảo)"]
    B["Đăng nhập"]
    C["Tổng quan"]
    D["Danh sách incident<br/>(lọc mức độ, service, trạng thái)"]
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
    K["Đề xuất khắc phục"]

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

    K -->|"Gửi duyệt"| L
    B -->|"Team lead"| L
    L -->|"Yêu cầu điều tra thêm"| E
    L -->|"Người gửi tự duyệt → chặn (SoD)"| L

    L -->|"Phê duyệt"| M
    M -->|"Không đạt"| K
    M -->|"Đạt"| N

    N -->|"Thất bại"| O
    N -->|"Thành công"| R
    O --> Q

    L -->|"Quá 15 phút"| P
    L -->|"Từ chối kèm lý do"| Q
    P --> Q
    Q -->|"Sinh tự động"| R
```

# 2. Thiết kế giao diện (Wireframe)

2 vai trò: **SRE** (sre1, sre2) và **Team lead** (lead1). Sidebar: Tổng quan · Incident · Audit log · Post-mortem.

## 2.1. Đăng nhập

![Login](assets/01-login.png)

- Tài khoản demo: sre1, sre2 (SRE) và lead1 (Team lead). Có 2 SRE để thử chặn tự duyệt (SoD).
- Vai trò gắn với tài khoản, không có nút chọn vai trò, không SSO.

## 2.2. Tổng quan

![Overview](assets/02-overview.png)

- Thẻ số liệu: tình trạng hệ thống, incident đang mở, đề xuất chờ duyệt.
- Topology Online Boutique: service nghi lỗi viền đậm, propagation path viền vừa.
- **Tiêm sự cố:** giám khảo chọn 1 trong 7 kịch bản. Chỉ trong `boutique`, tự xoá sau 10 phút, tối đa 1 lần / 5 phút. Nút Reset chỉ team lead thấy.
- Danh sách incident mới nhất.

## 2.3. Danh sách incident

![Incident List](assets/03-incident-list.png)

- Mỗi dòng là 1 incident gom từ nhiều alert. Lọc theo mức độ, service, thời gian, trạng thái.
- Trạng thái: Mới → Đang chẩn đoán → Chờ duyệt → Đang thực thi → Đã xử lý. Nhánh phụ: Không chắc, Bị từ chối, Hết hạn, Thất bại.
- Confidence lấy từ 3 lần chạy: 3/3 = Cao, 2/3 = Trung bình, còn lại = Không chắc.

## 2.4. Chi tiết incident

![Incident Detail](assets/04-incident-detail.png)

- Topology có propagation path và danh sách alert đã gom.
- Evidence từ metrics, logs, traces, mỗi evidence có ID để kiểm tra lại.
- Kết luận của AI: root cause, fault type, confidence, top-5 suspects và các giả thuyết đã loại.
- Nút xem đề xuất khắc phục, nút chạy lại chẩn đoán, link xem chi phí AI (Langfuse).
- Khi **Không chắc**, agent không tự tạo đề xuất; SRE điều tra tiếp.

## 2.5. Đề xuất khắc phục (SRE)

![Remediation Proposal](assets/05-remediation.png)

- Đề xuất kèm dry-run, blast radius và rollback.
- SRE có thể tự tạo đề xuất, nhưng chỉ chọn được trong allowlist: restart, scale 1–3, delete pod (P1).
- SRE bấm "Gửi duyệt" thì trở thành requester. Đề xuất hết hạn sau 15 phút.
- SRE tự bấm Duyệt sẽ bị chặn (SoD) và lần thử được ghi audit log.

## 2.6. Phê duyệt & thực thi (Team lead)

![Approval & Execution](assets/06-approval-execution.png)

- Team lead xem đề xuất, dry-run, blast radius, rollback rồi Duyệt / Từ chối. Từ chối bắt buộc nhập lý do, lý do được lưu làm memory cho agent.
- Sau khi duyệt, hệ thống kiểm tra lại policy, chạy lại dry-run, rồi mới thực thi. Thất bại thì rollback hoặc escalate.
- Quá 15 phút chưa quyết định: đề xuất chuyển sang Hết hạn và nút Duyệt bị khoá.

## 2.7. Audit log

![Audit Log](assets/07-audit-log.png)

- Ghi mọi thao tác: ai, vai trò, làm gì, trên đối tượng nào, lúc nào, kết quả.
- Chỉ ghi thêm, không sửa hay xoá được. Có hash chain và nút kiểm tra toàn vẹn.

## 2.8. Post-mortem

![Post-mortem](assets/08-post-mortem.png)

- Tự sinh từ timeline và audit log, gồm tóm tắt, timeline, root cause, cách xử lý, kết quả & bài học.
- SRE sửa được trước khi lưu, có thể tải về dạng Markdown.

# 3. Quy ước giao diện

- `[...]`: placeholder cho dữ liệu thật (`[ID]`, `[hh:mm]`, `[N]`).
- Khung nét đứt: trạng thái phụ hoặc trạng thái lỗi.
- Nhãn "Thay đổi hệ thống": thao tác phải qua cổng duyệt (HITL).
- Nút chỉ dành cho team lead bị ẩn với SRE; backend vẫn kiểm tra quyền.

# 4. Ánh xạ màn hình với yêu cầu

| Màn hình | Yêu cầu PRD (mục 5.1) |
|---|---|
| Đăng nhập | 5.1.7 |
| Tổng quan | 5.1.3, 5.1.7, 5.1.10 |
| Danh sách incident | 5.1.1, 5.1.3, 5.1.8 |
| Chi tiết incident | 5.1.2, 5.1.7 |
| Đề xuất khắc phục | 5.1.4, 5.1.5 |
| Phê duyệt & thực thi | 5.1.4, 5.1.5, 5.1.9 |
| Audit log | 5.1.6 |
| Post-mortem | 5.1.8 |
