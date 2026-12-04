# Lịch sử phiên bản NicoSight

Các thay đổi mới ghi ở mục **Chưa phát hành**. Trong PR release, chuyển các mục đã chọn sang tiêu đề `## [vX.Y.Z] – dd/mm/yyyy` và giữ mục Chưa phát hành ở đầu. Dùng các nhóm Thêm, Thay đổi, Sửa lỗi và An toàn khi phù hợp.

## [Chưa phát hành]

### Thêm

- Mở “Có gì mới” từ sidebar hoặc Cài đặt để xem lịch sử phát hành và nhận biết bản đang chạy (G5-38).
- Trợ lý AI đọc quá trình chẩn đoán và tìm các incident live tương tự đã kết thúc, kèm kết quả xử lý (G5-34, #200).
- Đề xuất khắc phục cho biết service và số pod bị ảnh hưởng, nguy cơ rớt request và thời gian dự kiến (G5-35).

### Thay đổi

- Sắp xếp lại menu, thêm lối tắt Duyệt đề xuất, rút gọn thông tin phiên bản và hiển thị mã SEV0–SEV3 trên dashboard (G5-36, #202).
- Làm gọn trang chi tiết incident, màn hình đăng nhập và luồng chọn kịch bản chaos (G5-36, #202).

### Sửa lỗi

- Bỏ hiện tượng nháy form đăng nhập khi người dùng còn phiên hợp lệ (G5-36, #202).

## [v2.4.0] – 04/12/2026

### Thêm

- Theo dõi incident qua năm bước: Phát hiện, Chẩn đoán, Đề xuất, Duyệt và Khắc phục. Chọn một bước để xem chi tiết (G5-33).
- Dùng ô hỏi nhanh để hỏi Trợ lý AI về incident, lý do đề xuất, kết quả chạy thử và phương án hoàn tác (G5-33).

### Thay đổi

- Trang incident có chế độ NicoSight và chế độ Chi tiết kỹ thuật. Có tab Đề xuất riêng và nút sao chép lệnh (G5-33, #192).

## [v2.3.0] – 04/12/2026

### Thêm

- Trang chào mừng NicoSight ở đường dẫn gốc. Bảng Tổng quan chuyển sang `/dashboard` (G5-32, #190).
- Ghi lại từng bước của quá trình chẩn đoán, kèm thời gian, chi phí và kết quả kiểm tra bằng chứng (G5-30).
- Sổ thay đổi triển khai cung cấp thêm bằng chứng cho chẩn đoán live và post-mortem (G5-26).
- Cho phép lưu post-mortem đã xác nhận làm kinh nghiệm cho lần xử lý live sau (G5-29.1).
- Gửi thông báo incident sang Slack qua Incoming Webhook (G5-01).

### Thay đổi

- Chat trả thông báo khi chạm ngân sách ngày. Trang FinOps cho phép xem chi phí LLM theo ngày, model, incident và người sử dụng (G5-10, G5-15).

### Sửa lỗi

- Khi nguồn giám sát hoặc LLM lỗi, incident vẫn thoát trạng thái đang chẩn đoán và dashboard nhận sự kiện cập nhật (G5-12).

### An toàn

- Chặn các chỉ thị chèn lộ liễu bằng tiếng Việt, che dữ liệu nhạy cảm ở câu trả lời và giới hạn số câu hỏi mỗi phút (G5-11).
- Có thể đề xuất quay về revision triển khai trước qua luồng duyệt. Chạy thử sẽ chặn nếu revision đã thay đổi sau khi tạo đề xuất (G5-27, #186).

## [v2.2.0] – 03/12/2026

### Thêm

- Chọn một trong ba tài khoản trên trang đăng nhập khi bật chế độ demo (G5-24).

### An toàn

- Bổ sung Turnstile trên trang đăng nhập production (G5-25).

## [v2.1.0] – 02/12/2026

### Thêm

- Chỉ định SRE điều phối incident, chuyển giao khi cần và lọc danh sách theo người phụ trách (G5-21).
- Xem ảnh hưởng, độ phủ dữ liệu và những thay đổi gần đây ở tab Tổng quan của incident. Cột chat mở sẵn ngữ cảnh incident (G5-22).
- Bật đăng nhập nhanh cho buổi demo, tự hết hạn theo cấu hình (G5-23).

### An toàn

- Chỉ SRE đang điều phối được gửi đề xuất của incident để Team Lead duyệt. Việc nhận và chuyển người phụ trách được ghi audit (G5-21).

## [v2.0.0] – 02/12/2026

### Thêm

- Trợ lý AI trả lời câu hỏi vận hành từ incident, telemetry và kho tri thức, đồng thời hiện tiến độ tra cứu theo thời gian thực (G5-06, G5-07, G5-08, G5-17, G5-18).
- Soạn, sửa và lưu post-mortem trên trang incident. Tab Hoạt động cho phép xem audit của incident đó (G5-03, G5-04, G5-05).
- Ghi chi phí gọi LLM và phát hiện bất thường từ số liệu live để tạo cảnh báo (G5-02, G4-01).
- Mở công cụ giám sát từ bằng chứng qua địa chỉ có thể cấu hình trong Cài đặt (G4-23).

### Thay đổi

- Với RCA đã có kết luận nhưng chưa có thao tác an toàn, giao diện hiển thị “Cần người xử lý”, lý do và bước xử lý tiếp theo (G5-19, G5-20).

### An toàn

- Dữ liệu nhạy cảm trong log được che trước khi Trợ lý AI đọc. Các công cụ chat có quyền chỉ đọc (G5-07, G5-09).

## [v1.1.0] – 29/11/2026

### Thêm

- Xem phiên bản, commit, môi trường và thời gian hoạt động của dashboard trong Cài đặt (G4-18).
- Bổ sung cấu hình theo cụm để triển khai NicoSight với ứng dụng sẵn có ngoài Online Boutique (G4-19, G4-20).

### Thay đổi

- Dùng điều tra ReAct có giới hạn làm mặc định. Agent có thể tra runbook, sự cố Train và lý do từ chối phù hợp (G4-02, G4-12).
- Trang đăng nhập tiếng Việt có nút hiện hoặc ẩn mật khẩu.

### An toàn

- Công cụ giám sát production dùng phiên đăng nhập dashboard và chặn các đường dẫn ghi (G4-25).

## [v1.0.0] – 27/11/2026

### Thêm

- Dashboard cập nhật incident theo thời gian thực và có trang Kho tri thức để xem runbook, sự cố Train và lý do từ chối (G3-20, G4-14, G4-15).
- Incident, đề xuất và audit được lưu vào PostgreSQL. Có thể theo dõi thời gian và chi phí chẩn đoán trên Langfuse (G3-13, G3-14).
- Cho phép đề xuất xóa một pod để khôi phục service trong phạm vi policy (G4-16).

### Sửa lỗi

- Nút tạo sự cố đồng bộ trạng thái khi kịch bản chaos được xóa từ cụm hoặc khi backend khởi động lại.

### An toàn

- Audit trên cơ sở dữ liệu chỉ cho thêm bản ghi. Kho tri thức kiểm tra dữ liệu trước khi nhận thẻ sự cố Train (G3-13, G4-09).

## [v0.1.0] – 19/11/2026

### Thêm

- Bản MVP nhận cảnh báo Alertmanager, gom cảnh báo liên quan thành incident và chẩn đoán từ metrics, traces và dữ liệu Kubernetes (#5, #25).
- Dashboard cho SRE và Team Lead xem incident, đề xuất khắc phục và lịch sử audit.
- Có bảy kịch bản thử nghiệm sự cố trên Online Boutique (#7, #34).

### An toàn

- SRE gửi đề xuất khởi động lại hoặc đổi số replica, sau đó một Team Lead khác người gửi duyệt. Hệ thống chạy thử trước khi thực hiện và hết hạn duyệt sau 15 phút.
