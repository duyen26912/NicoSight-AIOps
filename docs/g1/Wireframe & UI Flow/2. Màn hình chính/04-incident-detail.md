# 2.4 Chi tiết incident

**Người dùng:** SRE, team lead · **Đi tới:** Đề xuất khắc phục (Confidence Cao/TB, hoặc SRE tự tạo khi Không chắc)

![Chi tiết incident](assets/04-incident-detail.png)

+--------------------------------------------------------------------------------------------------------------------------+
| [ ] ITOPS-03   Giám sát hạ tầng & Chẩn đoán sự cố                                             ( SRE · sre1 )   Đăng xuất |
|==========================================================================================================================|
|                |                                                                                                         |
|   Tổng quan    | Incident #[ID] · payment memory leak, frontend 5xx                              [Mức độ]  ((Chờ duyệt)) |
| > Incident     | ==================================================                                                      |
|   Audit log    | Bắt đầu [hh:mm] · [N] alert đã gom · nguồn: Alertmanager, mock PagerDuty                                |
|   Post-mortem  |                                                                                                         |
|                | +--------------------------------------------------------+  +-----------------------------------------+ |
|                | | Topology                                               |  | Kết luận của AI                         | |
|                | |                                                        |  |                                         | |
|                | | [ frontend ] ← [ checkout ] ← [# payment · NGHI LỖI #] |  | Root cause        payment               | |
|                | |                                                        |  | Fault type        mem (memory leak)     | |
|                | | Mũi tên chỉ hướng lỗi lan. Click service để xem        |  | Confidence [SỬA]  Cao · 3/3 lần chạy    | |
|                | | metrics của service đó.                                |  |                   cùng kết luận         | |
|                | +--------------------------------------------------------+  | Propagation path  payment → checkout →  | |
|                |                                                             |                   frontend              | |
|                | +--------------------------------------------------------+  | Nguồn evidence    metrics, logs, traces | |
|                | | Alert đã gom                                           |  |                   (≥ 2 nguồn)           | |
|                | |                                                        |  |                                         | |
|                | | Alert                           Service       Lúc      |  | Top-5 suspects  [MỚI]                   | |
|                | | ====================================================== |  | #   Service       Điểm    Đã kiểm tra   | |
|                | | Memory cao (91% > 85%)          payment       [hh:mm]  |  | =====================================   | |
|                | | ------------------------------------------------------ |  | 1   payment       0.92    ✓ 3 tool      | |
|                | | p99 latency tăng                checkout      [hh:mm]  |  | -------------------------------------   | |
|                | | ------------------------------------------------------ |  | 2   checkout      0.71    ✓ 2 tool      | |
|                | | Tỷ lệ 5xx tăng                  frontend      [hh:mm]  |  | -------------------------------------   | |
|                | | ------------------------------------------------------ |  | 3   frontend      0.55    ✓ 1 tool      | |
|                | | ... +[N] alert khác                                    |  | -------------------------------------   | |
|                | +--------------------------------------------------------+  | 4   currency      0.31    ✓ 1 tool      | |
|                |                                                             | -------------------------------------   | |
|                | +--------------------------------------------------------+  | 5   cart          0.22    ✓ 1 tool      | |
|                | | Evidence  [SỬA]                                        |  |                                         | |
|                | |                                                        |  | Giả thuyết đã loại                      | |
|                | | Metrics           Logs              Traces             |  | • checkout: latency tăng sau payment,   | |
|                | | +- - - - - - - -+ +- - - - - - - -+ +- - - - - - - -+  |  | là hậu quả                              | |
|                | | : Biểu đồ       : : payment bị    : : checkout →    :  |  | • frontend: 5xx do gọi checkout lỗi     | |
|                | | : memory        : : OOMKilled ×3  : : payment chậm  :  |  |                                         | |
|                | | : payment tăng  : +- - - - - - - -+ : 2.1s          :  |  | [[ Xem đề xuất khắc phục ]]             | |
|                | | : dần từ        : `log #L-1042`     +- - - - - - - -+  |  | [ Chạy lại chẩn đoán ]                  | |
|                | | : [hh:mm]       : `log #L-1057`     `trace 7f3a…c21`   |  |                                         | |
|                | | +- - - - - - - -+                                      |  | _Xem quá trình chạy và chi phí AI       | |
|                | | `metric:                                               |  | (Langfuse)_ · [$0.0x]                   | |
|                | | memory{payment}`                                       |  +-----------------------------------------+ |
|                | |                                                        |                                              |
|                | | Mỗi evidence có ID để kiểm tra lại. Evidence không có  |  +- - - - - - - - - - - - - - - - - - - - -+ |
|                | | thật trong dữ liệu sẽ bị loại (grounding check).       |  : Khi Confidence = Không chắc: 3 lần chạy : |
|                | +--------------------------------------------------------+  : cho kết quả khác nhau. Không có đề xuất : |
|                |                                                             : tự động. SRE điều tra tiếp và có thể tự : |
|                |                                                             : tạo đề xuất từ danh sách thao tác cho   : |
|                |                                                             : phép.                                   : |
|                |                                                             +- - - - - - - - - - - - - - - - - - - - -+ |
|                |                                                                                                         |
+--------------------------------------------------------------------------------------------------------------------------+

