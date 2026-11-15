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

## 2.1. Màn hình đăng nhập

![Login](assets/01-login.png)

### Thành phần giao diện

- Logo hệ thống ITOPS.
- Tiêu đề: IT Operations Management System.
- Trường nhập tên đăng nhập.
- Trường nhập mật khẩu.
- Nút đăng nhập.
- Thông báo lỗi khi đăng nhập không thành công.

### Tài khoản demo

| Tài khoản | Mật khẩu | Vai trò |
|---|---|---|
| admin | admin123 | Admin |
| operator | operator123 | Operator |
| approver | approver123 | Approver |

---

## 2.2. Màn hình tổng quan (Overview)

![Overview](assets/02-overview.png)

### Thành phần giao diện

- Sidebar điều hướng:
  - Overview
  - Incidents
  - Remediation
  - Approval & Execution
  - Audit Log
  - Post-mortem

- Header:
  - Tên người dùng đang đăng nhập.
  - Vai trò người dùng.
  - Nút đăng xuất.

- Khu vực thống kê:
  - Tổng số Incident.
  - Incident đang mở.
  - Incident đang xử lý.
  - Incident đã đóng.

- Khu vực biểu đồ:
  - Thống kê Incident theo trạng thái.
  - Thống kê Incident theo mức độ nghiêm trọng.

- Danh sách Incident gần đây.

---

## 2.3. Màn hình danh sách Incident

![Incident List](assets/03-incident-list.png)

### Thành phần giao diện

- Tiêu đề: Incident Management.
- Nút tạo Incident mới `[MỚI]`.
- Bộ lọc:
  - Tìm kiếm theo tên hoặc mã Incident.
  - Lọc theo trạng thái.
  - Lọc theo mức độ nghiêm trọng.
  - Lọc theo người phụ trách.

- Bảng danh sách Incident:

| STT | Incident ID | Tiêu đề | Mức độ | Trạng thái | Người phụ trách | Thời gian tạo | Thao tác |
|---|---|---|---|---|---|---|---|
| 1 | INC-001 | Server CPU High | Critical | Open | Operator 01 | 2026-11-01 | Xem |
| 2 | INC-002 | Database Connection Error | High | In Progress | Operator 02 | 2026-11-02 | Xem |
| 3 | INC-003 | API Response Slow | Medium | Resolved | Operator 01 | 2026-11-03 | Xem |

### Chức năng

- Tạo Incident mới.
- Tìm kiếm Incident.
- Lọc Incident theo điều kiện.
- Xem chi tiết Incident.
- Phân trang danh sách.

---

## 2.4. Màn hình chi tiết Incident

![Incident Detail](assets/04-incident-detail.png)

### Thông tin Incident

- Incident ID.
- Tiêu đề.
- Mô tả chi tiết.
- Mức độ nghiêm trọng.
- Trạng thái.
- Người tạo.
- Người phụ trách.
- Thời gian tạo.
- Thời gian cập nhật.

### Các khu vực chức năng

#### Thông tin chung

Hiển thị toàn bộ thông tin cơ bản của Incident.

#### Timeline

Hiển thị lịch sử thay đổi và các hoạt động liên quan đến Incident.

#### Nguyên nhân

Hiển thị nguyên nhân gây ra sự cố.

#### Hành động

- Chỉnh sửa thông tin Incident `[SỬA]`.
- Cập nhật trạng thái.
- Chuyển đến màn hình đề xuất phương án khắc phục.

---

## 2.5. Màn hình đề xuất phương án khắc phục (Remediation Proposal)

![Remediation Proposal](assets/05-remediation.png)

### Thành phần giao diện

- Thông tin Incident liên quan.
- Danh sách phương án khắc phục.
- Thông tin chi tiết từng phương án:
  - Tên phương án.
  - Mô tả.
  - Các bước thực hiện.
  - Mức độ rủi ro.
  - Thời gian dự kiến.
  - Người đề xuất.

- Nút tạo phương án mới `[MỚI]`.
- Nút chỉnh sửa phương án `[SỬA]`.
- Nút gửi phương án để phê duyệt.

### Chức năng

- Tạo phương án khắc phục.
- Chỉnh sửa phương án.
- Xem chi tiết phương án.
- Gửi phương án sang bước phê duyệt.

---

## 2.6. Màn hình phê duyệt và thực thi (Approval & Execution)

![Approval & Execution](assets/06-approval-execution.png)

### Thành phần giao diện

- Danh sách các phương án đang chờ phê duyệt.
- Thông tin Incident liên quan.
- Thông tin phương án khắc phục.
- Người đề xuất.
- Thời gian gửi phê duyệt.
- Trạng thái phê duyệt.

### Chức năng phê duyệt

- Xem chi tiết phương án.
- Phê duyệt phương án.
- Từ chối phương án.
- Nhập lý do từ chối.
- Ghi nhận người phê duyệt và thời gian phê duyệt.

### Chức năng thực thi

- Thực hiện phương án đã được phê duyệt.
- Cập nhật trạng thái thực thi.
- Ghi nhận kết quả thực hiện.
- Ghi nhận thời gian bắt đầu và kết thúc.
- Ghi nhận người thực hiện.

---

## 2.7. Màn hình nhật ký kiểm toán (Audit Log)

![Audit Log](assets/07-audit-log.png)

### Thành phần giao diện

- Danh sách các hoạt động trong hệ thống.
- Thông tin mỗi bản ghi:
  - Thời gian thực hiện.
  - Người thực hiện.
  - Hành động.
  - Đối tượng bị tác động.
  - Giá trị trước khi thay đổi.
  - Giá trị sau khi thay đổi.
  - Địa chỉ IP (nếu có).

### Chức năng

- Tìm kiếm nhật ký.
- Lọc theo người thực hiện.
- Lọc theo loại hành động.
- Lọc theo khoảng thời gian.
- Xem chi tiết bản ghi.

### Quy tắc

- Nhật ký kiểm toán chỉ được xem, không được chỉnh sửa hoặc xóa.
- Các hành động quan trọng trong hệ thống phải được ghi nhận.

---

## 2.8. Màn hình Post-mortem

![Post-mortem](assets/08-post-mortem.png)

### Thành phần giao diện

- Thông tin Incident liên quan.
- Tổng quan sự cố.
- Thời gian xảy ra sự cố.
- Thời gian phát hiện.
- Thời gian khắc phục.
- Nguyên nhân gốc rễ (Root Cause).
- Ảnh hưởng của sự cố.
- Quá trình xử lý.
- Bài học kinh nghiệm.
- Các hành động phòng ngừa trong tương lai.

### Chức năng

- Tạo báo cáo Post-mortem `[MỚI]`.
- Chỉnh sửa báo cáo `[SỬA]`.
- Xem báo cáo chi tiết.
- Lưu báo cáo.
- Liên kết báo cáo với Incident tương ứng.

### Nội dung báo cáo

1. **Incident Summary**: Tổng quan sự cố.
2. **Timeline**: Dòng thời gian diễn biến sự cố.
3. **Impact**: Mức độ ảnh hưởng.
4. **Root Cause**: Nguyên nhân gốc rễ.
5. **Resolution**: Phương án và quá trình khắc phục.
6. **Lessons Learned**: Bài học kinh nghiệm.
7. **Preventive Actions**: Các hành động phòng ngừa.

# 3. Quy ước giao diện

- **Thiết kế:** Đơn giản, trực quan, dễ sử dụng, thống nhất giữa các màn hình.
- **Bố cục:** Sidebar điều hướng, Header thông tin, khu vực nội dung chính.
- **Màu sắc:**
  - Đỏ: Critical / Thất bại.
  - Cam: High.
  - Vàng: Medium / Chờ xử lý.
  - Xanh lá: Thành công.
  - Xanh dương: Thông tin.
- **Trạng thái Incident:** New → Investigating → Pending Approval → Executing → Resolved / Failed.
- **RCA:** Hiển thị Top-5 suspects, Evidence và Confidence.
- **Phân quyền:** SRE điều tra và đề xuất, Team Lead phê duyệt.
- **Bảo mật:** Không cho phép tự phê duyệt đề xuất (SoD).
- **Audit Log:** Ghi nhận các thao tác phê duyệt, thực thi và rollback.
- **Realtime:** Tự động cập nhật Incident mới và trạng thái xử lý.

# 4. Ánh xạ màn hình với yêu cầu

| Màn hình | Chức năng chính | Vai trò |
|---|---|---|
| Đăng nhập | Xác thực và phân quyền | SRE, Team Lead |
| Tổng quan | Theo dõi Incident realtime | SRE, Team Lead |
| Danh sách Incident | Lọc và tìm kiếm sự cố | SRE |
| Chi tiết Incident | Xem thông tin sự cố | SRE |
| Topology | Xem quan hệ service, node | SRE |
| Log / Metrics | Kiểm tra dữ liệu gốc | SRE |
| Evidence & RCA | Hiển thị Top-5 suspects, Confidence | SRE |
| Đề xuất khắc phục | Tạo và gửi đề xuất xử lý | SRE |
| Hàng chờ phê duyệt | Phê duyệt / từ chối, kiểm tra SoD | Team Lead |
| Policy & Dry-run | Kiểm tra an toàn trước thực thi | Hệ thống |
| Thực thi / Rollback | Khắc phục hoặc khôi phục khi thất bại | Hệ thống |
| Audit Log | Ghi nhận lịch sử thao tác | Hệ thống |
| Post-mortem | Tổng hợp báo cáo sau sự cố | SRE, Team Lead |

## Luồng nghiệp vụ chính

1. **Phát hiện:** Alert → Incident → Dashboard.
2. **Điều tra:** Incident → Topology → Evidence → RCA.
3. **Đề xuất:** RCA → Đề xuất khắc phục → Chờ phê duyệt.
4. **Phê duyệt:** Team Lead kiểm tra SoD và phê duyệt.
5. **Thực thi:** Policy Check → Dry-run → Execute / Rollback.
6. **Tổng kết:** Audit Log → Post-mortem.