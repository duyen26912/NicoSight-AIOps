# 2.5 Đề xuất khắc phục

**Người dùng:** SRE · **Đi tới:** Phê duyệt & thực thi (sau khi Gửi duyệt) · Chi tiết incident (Xem lại evidence)

![Đề xuất khắc phục](assets/05-remediation.png)

+--------------------------------------------------------------------------------------------------------------------------+
| [ ] ITOPS-03   Giám sát hạ tầng & Chẩn đoán sự cố                                             ( SRE · sre1 )   Đăng xuất |
|==========================================================================================================================|
|                |                                                                                                         |
|   Tổng quan    | Đề xuất khắc phục  [MỚI]                                                                                |
| > Incident     | ========================                                                                                |
|   Audit log    | Màn hình của SRE: xem đề xuất của agent, hoặc tự tạo đề xuất, rồi gửi team lead duyệt                   |
|   Post-mortem  |                                                                                                         |
|                | +-------------------------------------------------------------+  +------------------------------------+ |
|                | | Đề xuất #[ID]                                               |  | Trạng thái đề xuất                 | |
|                | |                                                             |  |                                    | |
|                | | Incident    #[ID] · payment memory leak, frontend 5xx       |  | Agent tạo đề xuất          [hh:mm] | |
|                | | Tạo bởi     Agent (từ kết luận Confidence: Cao)             |  | ---------------------------------- | |
|                | | Thao tác    rollout restart deployment/payment  ((Thay đổi  |  | sre1 gửi duyệt (requester) [hh:mm] | |
|                | |             hệ thống))                                      |  | ---------------------------------- | |
|                | |                                                             |  | Chờ team lead duyệt      còn 14:32 | |
|                | | Dry-run                       Blast radius                  |  | ---------------------------------- | |
|                | | +- - - - - - - - - - - - - -+ +- - - - - - - - - - - - - -+ |  |                                    | |
|                | | :                           : : checkout, frontend · 1    : |  | Đề xuất hết hạn sau 15' kể từ lúc  | |
|                | | : kubectl --dry-run=server: : : pod · gián đoạn ~10s      : |  | gửi.                               | |
|                | | : OK                        : +- - - - - - - - - - - - - -+ |  +------------------------------------+ |
|                | | :                           :                               |                                         |
|                | | +- - - - - - - - - - - - - -+                               |  +- - - - - - - - - - - - - - - - - - + |
|                | |                                                             |  : Trạng thái: SRE bấm "Duyệt" → bị   : |
|                | | Rollback                                                    |  : chặn                               : |
|                | | +- - - - - - - - - - - - - - - - - - - - - - - - - - - - -+ |  :                                    : |
|                | | : Không cần đổi spec; theo dõi rollout, lỗi thì escalate  : |  : Thông báo: "Không thể duyệt: chỉ   : |
|                | | : cho người                                               : |  : team lead được duyệt và người      : |
|                | | +- - - - - - - - - - - - - - - - - - - - - - - - - - - - -+ |  : duyệt phải khác người gửi (SoD)."  : |
|                | |                                                             |  :                                    : |
|                | | +---------------------------------------------------------+ |  : Lần thử này được ghi vào audit     : |
|                | | | Tự tạo đề xuất (dùng khi AI không chắc)                 | |  : log. Đây là bước 3 trong kịch bản  : |
|                | | |                                                         | |  : demo.                              : |
|                | | | Thao tác               Deployment                       | |  +- - - - - - - - - - - - - - - - - - + |
|                | | | [ rollout restart v ]  [ [chọn trong boutique] v ]      | |                                         |
|                | | | Replicas (nếu scale)                                    | |                                         |
|                | | | [ 1–3               ]                                   | |                                         |
|                | | |                                                         | |                                         |
|                | | | Chỉ có: rollout restart · scale (1 ≤ replicas ≤ 3) ·    | |                                         |
|                | | | delete pod (1 pod / lần, không áp dụng redis-cart)      | |                                         |
|                | | +---------------------------------------------------------+ |                                         |
|                | |                                                             |                                         |
|                | | [[ Gửi duyệt ]]  [ Xem lại evidence ]                       |                                         |
|                | +-------------------------------------------------------------+                                         |
|                |                                                                                                         |
+--------------------------------------------------------------------------------------------------------------------------+

