# 2.2 Tổng quan

**Người dùng:** SRE, team lead · **Đi tới:** Chi tiết incident (bấm Xem) · Audit log (sau khi tiêm sự cố)

![Tổng quan](assets/02-overview.png)

+--------------------------------------------------------------------------------------------------------------------------+
| [ ] ITOPS-03   Giám sát hạ tầng & Chẩn đoán sự cố                                             ( SRE · sre1 )   Đăng xuất |
|==========================================================================================================================|
|                |                                                                                                         |
| > Tổng quan    | Tổng quan                                                                                               |
|   Incident     | =========                                                                                               |
|   Audit log    | Cập nhật realtime · lần cập nhật cuối [hh:mm:ss]                                                        |
|   Post-mortem  |                                                                                                         |
|                | +-------------------------------+  +-------------------------------+  +-------------------------------+ |
|                | | Tình trạng hệ thống           |  | Incident đang mở              |  | Chờ duyệt                     | |
|                | |                               |  |                               |  |                               | |
|                | | [Bình thường / Có sự cố]      |  | [N]                           |  | [N]                           | |
|                | +-------------------------------+  +-------------------------------+  +-------------------------------+ |
|                |                                                                                                         |
|                | +--------------------------------------------------------+  +-----------------------------------------+ |
|                | | Topology  [SỬA]                                        |  | Tiêm sự cố (cho giám khảo)  [MỚI]       | |
|                | |                                                        |  |                                         | |
|                | | [ frontend ]  [ checkout ]  [# payment NGHI LỖI #]     |  | Kịch bản                                | |
|                | | . currency .  . shipping .  . email .                  |  | [ payment-memory-leak               v ] | |
|                | | . cart .  . redis-cart .  . productcatalog .           |  | 7 kịch bản: payment-memory-leak ·       | |
|                | | . recommendation .  . ad .                             |  | productcatalog-delay ·                  | |
|                | |                                                        |  | currency-cpu-stress ·                   | |
|                | | Hiện đủ ~11 service của Online Boutique. Service nghi  |  | redis-network-loss ·                    | |
|                | | lỗi viền đậm [# #]; propagation path payment →         |  | checkout-payment-partition ·            | |
|                | | checkout → frontend viền vừa [ ]; còn lại mờ . .       |  | cart-pod-kill ·                         | |
|                | +--------------------------------------------------------+  | recommendation-pod-failure              | |
|                |                                                             |                                         | |
|                |                                                             | [[ Tiêm sự cố ]]  [ Reset môi trường ]  | |
|                |                                                             | Reset: chỉ team lead thấy               | |
|                |                                                             |                                         | |
|                |                                                             | +- - - - - - - - - - - - - - - - - - -+ | |
|                |                                                             | : Đang chạy: payment-memory-leak · tự : | |
|                |                                                             | : xóa sau 07:12                       : | |
|                |                                                             | +- - - - - - - - - - - - - - - - - - -+ | |
|                |                                                             |                                         | |
|                |                                                             | 1 sự cố mỗi lần · tự xóa sau 10' · tối  | |
|                |                                                             | đa 1 lần / 5' mỗi tài khoản · chỉ ns    | |
|                |                                                             | boutique · ghi audit log                | |
|                |                                                             +-----------------------------------------+ |
|                |                                                                                                         |
|                | +-----------------------------------------------------------------------------------------------------+ |
|                | | Incident mới nhất                                                                                   | |
|                | |                                                                                                     | |
|                | | Incident                  Mức độ    Service bị ảnh     Bắt đầu  Confidence  Trạng thái              | |
|                | |                                     hưởng                                                           | |
|                | | =================================================================================================== | |
|                | | payment memory leak,      [Mức độ]  payment,           [hh:mm]  Cao (3/3)   ((Chờ duyệt))     _Xem_ | |
|                | | frontend 5xx                        checkout,                                                       | |
|                | |                                     frontend                                                        | |
|                | | --------------------------------------------------------------------------------------------------- | |
|                | | [Tên incident]            [Mức độ]  [Service]          [hh:mm]  —           (Đang chẩn đoán)  _Xem_ | |
|                | | --------------------------------------------------------------------------------------------------- | |
|                | | [Tên incident]            [Mức độ]  [Service]          [hh:mm]  Không chắc  (~Không chắc~)    _Xem_ | |
|                | +-----------------------------------------------------------------------------------------------------+ |
|                |                                                                                                         |
+--------------------------------------------------------------------------------------------------------------------------+
