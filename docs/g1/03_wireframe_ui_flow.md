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

## 3.1. Nguyên tắc thiết kế

- Giao diện được thiết kế theo hướng đơn giản, trực quan và dễ sử dụng.
- Ưu tiên hiển thị thông tin quan trọng liên quan đến sự cố (Incident).
- Các màn hình sử dụng bố cục và màu sắc thống nhất.
- Hạn chế thao tác không cần thiết trong quá trình xử lý sự cố.
- Các thao tác quan trọng phải có phản hồi rõ ràng.
- Giao diện cần hỗ trợ cập nhật dữ liệu theo thời gian thực (realtime).

## 3.2. Bố cục giao diện

Giao diện được chia thành các khu vực chính:

| Thành phần | Mô tả |
|---|---|
| Sidebar | Điều hướng giữa các màn hình |
| Header | Hiển thị tên trang, tài khoản và vai trò người dùng |
| Main Content | Hiển thị nội dung chính của màn hình |
| Filter/Search | Tìm kiếm và lọc dữ liệu |
| Status Indicator | Hiển thị trạng thái Incident và các tác vụ |
| Notification | Thông báo sự cố mới hoặc kết quả thao tác |
| Modal/Dialog | Xác nhận các thao tác quan trọng |

## 3.3. Quy ước màu sắc

Màu sắc được sử dụng để phân biệt mức độ nghiêm trọng và trạng thái xử lý.

| Màu sắc | Ý nghĩa |
|---|---|
| Đỏ | Sự cố nghiêm trọng (Critical), thao tác thất bại |
| Cam | Cảnh báo mức độ cao (High) |
| Vàng | Cảnh báo mức trung bình (Medium), đang chờ xử lý |
| Xanh lá | Thành công, sự cố đã được xử lý |
| Xanh dương | Thông tin, thao tác đang thực hiện |
| Xám | Chưa xử lý, không hoạt động hoặc dữ liệu phụ |

## 3.4. Quy ước trạng thái Incident

| Trạng thái | Ý nghĩa |
|---|---|
| New | Incident mới được phát hiện |
| Investigating | SRE đang điều tra |
| Pending Approval | Đang chờ phê duyệt |
| Approved | Đã được phê duyệt |
| Executing | Đang thực hiện khắc phục |
| Resolved | Sự cố đã được xử lý thành công |
| Failed | Quá trình khắc phục thất bại |
| Escalated | Sự cố được chuyển lên cấp xử lý cao hơn |

## 3.5. Quy ước thao tác

- Các nút thao tác chính cần được hiển thị rõ ràng.
- Những hành động có rủi ro phải yêu cầu xác nhận.
- Không cho phép người gửi đề xuất tự phê duyệt đề xuất của mình (Separation of Duties - SoD).
- Khi phê duyệt hoặc từ chối, hệ thống phải ghi nhận người thực hiện.
- Khi từ chối đề xuất, người phê duyệt phải cung cấp lý do.
- Các thao tác thực thi và rollback phải được ghi vào Audit Log.
- Nếu yêu cầu phê duyệt quá 15 phút, hệ thống chuyển sang trạng thái hết hạn.

## 3.6. Quy ước hiển thị kết quả RCA

Kết quả Root Cause Analysis (RCA) cần hiển thị:

- Nguyên nhân gốc được hệ thống dự đoán.
- Danh sách Top-5 nguyên nhân nghi ngờ (suspects).
- Bằng chứng liên quan (Evidence).
- Log và Metrics hỗ trợ phân tích.
- Mức độ tin cậy (Confidence).
- Đề xuất khắc phục tương ứng.

Quy tắc xử lý:

- Confidence cao hoặc trung bình: chuyển sang đề xuất khắc phục.
- Confidence thấp hoặc không chắc chắn: SRE tiếp tục điều tra.
- SRE có thể xem bằng chứng trước khi quyết định xử lý.

## 3.7. Quy ước thông báo và phản hồi

Hệ thống cần hiển thị phản hồi khi:

- Có Incident mới được phát hiện.
- Kết quả RCA được cập nhật.
- Đề xuất khắc phục được tạo.
- Yêu cầu phê duyệt được gửi.
- Đề xuất được phê duyệt hoặc từ chối.
- Kiểm tra Policy hoặc Dry-run thất bại.
- Thực thi khắc phục thành công hoặc thất bại.
- Yêu cầu phê duyệt hết hạn.

Thông báo cần ngắn gọn, dễ hiểu và thể hiện rõ trạng thái.

# 4. Ánh xạ màn hình với yêu cầu

## 4.1. Mục đích

Phần này mô tả mối liên hệ giữa các màn hình giao diện và
các chức năng cần triển khai trong hệ thống AIOps.

Mục tiêu:

- Đảm bảo mỗi màn hình phục vụ một hoặc nhiều yêu cầu chức năng.
- Giúp nhóm phát triển xác định phạm vi triển khai UI.
- Hỗ trợ kiểm tra và đánh giá các chức năng tại Gate 01.
- Làm cơ sở cho việc triển khai Frontend và Backend.

## 4.2. Bảng ánh xạ màn hình

| STT | Màn hình | Yêu cầu chức năng | Người sử dụng |
|---|---|---|---|
| 1 | Đăng nhập | Xác thực người dùng và phân quyền | SRE, Team Lead |
| 2 | Tổng quan (Dashboard) | Hiển thị tổng quan hệ thống và Incident mới realtime | SRE, Team Lead |
| 3 | Danh sách Incident | Xem, tìm kiếm và lọc Incident theo mức độ, service, trạng thái | SRE, Team Lead |
| 4 | Chi tiết Incident | Xem thông tin chi tiết và trạng thái xử lý sự cố | SRE, Team Lead |
| 5 | Đồ thị Topology | Hiển thị mối quan hệ giữa các service và thành phần hệ thống | SRE |
| 6 | Log / Metrics | Hiển thị log và metric gốc của node được chọn | SRE |
| 7 | Evidence & Suspects | Hiển thị bằng chứng và Top-5 nguyên nhân nghi ngờ | SRE |
| 8 | Kết quả RCA | Hiển thị nguyên nhân gốc và mức Confidence | SRE |
| 9 | Đề xuất khắc phục | Xem hoặc tạo đề xuất xử lý sự cố | SRE |
| 10 | Hàng chờ phê duyệt | Xem, phê duyệt hoặc từ chối đề xuất | Team Lead |
| 11 | Kiểm tra Policy & Dry-run | Kiểm tra điều kiện an toàn trước khi thực thi | Hệ thống |
| 12 | Thực thi & Audit Log | Thực hiện khắc phục và ghi nhận kết quả | Hệ thống |
| 13 | Rollback / Escalate | Xử lý khi quá trình khắc phục thất bại | Hệ thống, SRE |
| 14 | Post-mortem | Tổng hợp kết quả và báo cáo sau sự cố | SRE, Team Lead |

## 4.3. Ánh xạ theo luồng nghiệp vụ

### Luồng 1: Phát hiện và theo dõi Incident

**Màn hình liên quan:**
- Tổng quan
- Danh sách Incident
- Chi tiết Incident

**Luồng xử lý:**

1. Giám khảo tiêm sự cố vào hệ thống.
2. Hệ thống gom các Alert liên quan thành Incident.
3. Incident mới được cập nhật realtime trên Dashboard.
4. SRE truy cập danh sách Incident.
5. SRE lọc Incident theo mức độ, service hoặc trạng thái.
6. SRE chọn Incident để xem chi tiết.

### Luồng 2: Điều tra và phân tích RCA

**Màn hình liên quan:**
- Chi tiết Incident
- Đồ thị Topology
- Log / Metrics
- Evidence & Suspects
- Kết quả RCA

**Luồng xử lý:**

1. SRE mở màn hình chi tiết Incident.
2. SRE xem đồ thị Topology của hệ thống.
3. SRE chọn Node để kiểm tra Log và Metrics.
4. Hệ thống hiển thị Evidence và Top-5 Suspects.
5. SRE xem kết quả phân tích RCA.
6. Hệ thống hiển thị mức Confidence.
7. Nếu Confidence thấp, SRE tiếp tục điều tra.
8. Nếu Confidence cao hoặc trung bình, chuyển sang đề xuất khắc phục
### Luồng 3: Đề xuất và phê duyệt khắc phục

**Màn hình liên quan:**
- Đề xuất khắc phục
- Hàng chờ phê duyệt

**Luồng xử lý:**

1. Hệ thống tạo đề xuất khắc phục dựa trên kết quả RCA.
2. SRE có thể tạo đề xuất khắc phục sau khi điều tra.
3. Đề xuất được gửi vào hàng chờ phê duyệt.
4. Team Lead xem nội dung đề xuất.
5. Hệ thống kiểm tra Separation of Duties (SoD).
6. Người tạo đề xuất không được tự phê duyệt.
7. Team Lead phê duyệt hoặc từ chối kèm lý do.
8. Nếu quá 15 phút chưa được xử lý, yêu cầu chuyển sang hết hạn.
9. Nếu cần điều tra thêm, yêu cầu được chuyển về SRE.

### Luồng 4: Kiểm tra và thực thi khắc phục

**Màn hình liên quan:**
- Kiểm tra Policy & Dry-run
- Thực thi & Audit Log
- Rollback / Escalate

**Luồng xử lý:**

1. Đề xuất được Team Lead phê duyệt.
2. Hệ thống kiểm tra Policy và thực hiện Dry-run.
3. Nếu kiểm tra không đạt, quay lại đề xuất khắc phục.
4. Nếu kiểm tra đạt, hệ thống tiến hành thực thi.
5. Kết quả thực thi được ghi vào Audit Log.
6. Nếu thực thi thành công, chuyển sang Post-mortem.
7. Nếu thực thi thất bại, tiến hành Rollback hoặc Escalate.
8. Các thao tác xử lý thất bại được ghi vào Audit Log.

### Luồng 5: Tổng kết sau sự cố

**Màn hình liên quan:**
- Audit Log
- Post-mortem

**Luồng xử lý:**

1. Hệ thống thu thập lịch sử xử lý Incident.
2. Tổng hợp kết quả RCA và các hành động khắc phục.
3. Ghi nhận kết quả thực thi hoặc Rollback.
4. Tự động tạo nội dung Post-mortem từ Audit Log.
5. SRE và Team Lead xem lại báo cáo sau sự cố.

## 4.4. Liên kết tài liệu

| Tài liệu | Đường dẫn | Vai trò |
|---|---|---|
| Project Brief | `docs/g1/01-brief.md` | Mô tả tổng quan và phạm vi dự án |
| PRD | `docs/g1/prd.md` | Đặc tả yêu cầu sản phẩm |
| Wireframe & UI Flow | `docs/g1/03_wireframe_ui_flow.md` | Mô tả giao diện và luồng tương tác |
| GitHub Repo & AI Log | `docs/g1/04_github_repo_ai_log_setup.md` | Quản lý repository và AI Log |

## 4.5. Tiêu chí kiểm tra

- [ ] Các màn hình chính đã được xác định.
- [ ] Mỗi màn hình có mô tả chức năng rõ ràng.
- [ ] Luồng điều tra Incident được thể hiện đầy đủ.
- [ ] Luồng phân tích RCA có hiển thị Evidence và Confidence.
- [ ] Luồng phê duyệt có kiểm tra SoD.
- [ ] Luồng thực thi có Policy Check và Dry-run.
- [ ] Hệ thống hỗ trợ Rollback hoặc Escalate khi thất bại.
- [ ] Có cơ chế ghi Audit Log.
- [ ] Có luồng tạo Post-mortem sau sự cố.
- [ ] Các màn hình và chức năng được đối chiếu với PRD.