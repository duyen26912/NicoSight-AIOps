# 2.6 Phê duyệt & thực thi

**Người dùng:** team lead · **Đi tới:** Audit log (mọi quyết định) · Post-mortem (sau khi thực thi xong)

![Phê duyệt & thực thi](assets/06-approval.png)

+--------------------------------------------------------------------------------------------------------------------------+
| [ ] ITOPS-03   Giám sát hạ tầng & Chẩn đoán sự cố                                      ( Team lead · lead1 )   Đăng xuất |
|==========================================================================================================================|
|                |                                                                                                         |
|   Tổng quan    | Phê duyệt & thực thi  [SỬA]                                                                             |
| > Incident     | ===========================                                                                             |
|   Audit log    | Màn hình của team lead                                                                                  |
|   Post-mortem  |                                                                                                         |
|                | +-------------------------------------------------------------+  +====================================+ |
|                | | Đề xuất #[ID]                                               |  | Quyết định                         | |
|                | |                                                             |  |                                    | |
|                | | Incident    #[ID] · payment memory leak, frontend 5xx       |  | ( Hết hạn sau 12:41 )  [MỚI]       | |
|                | | Requester   sre1 (SRE)                                      |  |                                    | |
|                | | Lý do       Root cause payment, fault type mem, Confidence: |  | Lý do (bắt buộc khi từ chối)       | |
|                | |             Cao (3/3)                                       |  | +- - - - - - - - - - - - - - - - + | |
|                | | Thao tác    rollout restart deployment/payment  ((Thay đổi  |  | :                                : | |
|                | |             hệ thống))                                      |  | :                                : | |
|                | |                                                             |  | :                                : | |
|                | | Dry-run             Blast radius        Rollback            |  | :                                : | |
|                | | +- - - - - - - - -+ +- - - - - - - - -+ +- - - - - - - - -+ |  | +- - - - - - - - - - - - - - - - + | |
|                | | : server dry-run: : : checkout,       : : [Kế hoạch       : |  |                                    | |
|                | | : OK              : : frontend · 1    : : rollback]       : |  | [[ Duyệt ]]  [ Từ chối ]           | |
|                | | +- - - - - - - - -+ : pod · ~10s      : +- - - - - - - - -+ |  |                                    | |
|                | |                     +- - - - - - - - -+                     |  | > Chỉ team lead thấy khu vực này.  | |
|                | |                                                             |  | > Người duyệt phải khác requester. | |
|                | | [ Xem lại evidence ]                                        |  | > Lý do từ chối được lưu làm       | |
|                | |                                                             |  | > memory để agent tham khảo ở      | |
|                | | +---------------------------------------------------------+ |  | > incident sau. Mọi quyết định đều | |
|                | | | Sau khi duyệt  [MỚI]                                    | |  | > ghi audit log.                   | |
|                | | |                                                         | |  +====================================+ |
|                | | | 1. Kiểm tra lại policy (quyền, allowlist, target      ✓ | |                                         |
|                | | | trong boutique, chưa hết hạn)                           | |  +- - - - - - - - - - - - - - - - - - + |
|                | | | ------------------------------------------------------- | |  : Trạng thái hết hạn: quá 15' chưa   : |
|                | | | 2. Chạy lại dry-run ngay trước khi thực thi           ✓ | |  : có quyết định → đề xuất chuyển     : |
|                | | | ------------------------------------------------------- | |  : "Hết hạn", nút Duyệt bị khóa. SRE  : |
|                | | | 3. Thực thi (executor)                     Đang chạy... | |  : phải gửi lại.                      : |
|                | | | ------------------------------------------------------- | |  +- - - - - - - - - - - - - - - - - - + |
|                | | | 4. Kết quả                                              | |                                         |
|                | | |           [Thành công / Thất bại → rollback / escalate] | |                                         |
|                | | | ------------------------------------------------------- | |                                         |
|                | | | Bước 1 hoặc 2 không đạt thì dừng, không thực thi, ghi   | |                                         |
|                | | | audit log.                                              | |                                         |
|                | | +---------------------------------------------------------+ |                                         |
|                | +-------------------------------------------------------------+                                         |
|                |                                                                                                         |
+--------------------------------------------------------------------------------------------------------------------------+

