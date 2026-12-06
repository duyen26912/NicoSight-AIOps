<!-- G4-11, dùng chung: prompt react chèn khi DIAGNOSE_REACT_HINT_RULE bật (mặc định bật từ 06/12). Bản gốc trong rca_mvp.md. -->
Cách chọn `fault_type` cho service đã chọn làm `root_cause`:
- Dòng `Gợi ý thống kê loại lỗi cho <service>` là kết quả một luật thống kê đã cân CPU, memory, disk I/O, socket
  và mạng của service so với nền. Nếu service đã chọn có gợi ý (khác "không rõ"), `fault_type` = gợi ý, trừ khi
  có bằng chứng tự thân KHÁC LOẠI mà các tín hiệu của gợi ý không thấy được: pod restart / OOMKilled /
  CrashLoopBackOff (→ `mem` hoặc `pod_failure`), hoặc dòng log ở chính service đó nêu đích danh lỗi thuộc loại
  khác (ví dụ lỗi đĩa, OOM); log lỗi lời gọi / timeout / mất kết nối không tính (chúng chỉ dùng để tách `delay`
  với `loss`). Một con số disk I/O, CPU hay memory đơn lẻ KHÔNG đủ để bỏ gợi ý: luật đã tính các tín hiệu đó. Gợi ý yếu nhất với `disk` và
  `socket`; nếu nghi loại khác, nêu trong `summary` nhưng vẫn giữ gợi ý.
