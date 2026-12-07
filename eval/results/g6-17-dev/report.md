

<!-- bench:start -->
## Benchmark RCAEval (số Train / Dev là số phát triển, chưa phải số Test)

Sinh bởi `eval/bench/run_bench.py`. AC@k kèm CI 95% bootstrap. Mốc t_A = alert_time (= inject_time).
Chấm theo `benchmark/scoring.py` của RCAEval 1.12.0. Dòng `test` chỉ xuất hiện sau lần chạy Test chính duy nhất (~10/12).
Tham số baseline: mặc định, chưa fit (fit Train / chọn Dev dời W3, cần Hiếu đồng ý).
`baro` = bản của nhóm, chỉ giữ 1 indicator mỗi service nên thiệt ở mức service+fault; `baro-rcaeval` = BARO của RCAEval 1.12.0, dữ liệu chuẩn bị theo `main.py`; `mmbaro` trên RE1 (không có log, trace) = chỉ metrics.
Cột `lỗi` > 0: case lỗi kỹ thuật tính là trượt — xem file predictions trước khi dùng số.

| Split | Phương thức | Bộ | n | lỗi | AC@1 service | AC@3 service | Avg@5 service | AC@1 service+fault | Avg@5 service+fault | git |
|---|---|---|---|---|---|---|---|---|---|---|
| dev | agent | re2-ob | 30 | 0 | 0.967 [0.90, 1.00] | 1.000 [1.00, 1.00] | 0.987 | 0.633 [0.47, 0.80] | 0.633 | unknown |

### Agent: chất lượng output

Cột `hợp lệ` (có ranking, không timeout / lỗi) khác cột `covered` của bảng trên. p = McNemar exact AC@1 service so với baseline cùng split (trong ngoặc: Holm); `—` = chưa có lần chạy baseline đủ split hoặc baseline có case lỗi kỹ thuật (xem `vs_rejected` trong summary). Holm nhân theo số baseline so được (≤ 4).

| Split | Phương thức | n | hợp lệ | uncertain | grounding | path hợp lệ | có citation | cost p50 / p90 / tổng (USD) | thời gian p50 / p90 (s) | p vs baro (Holm) | p vs baro-rcaeval (Holm) | p vs mmbaro (Holm) | p vs reference-agent (Holm) | git |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | agent | 30 | 30/30 | 2/30 | 1.000 | 0.967 | 20/30 | 0.004 / 0.005 / 0.128 | 51.132 / 72.240 | — | — | — | — | unknown |
<!-- bench:end -->
