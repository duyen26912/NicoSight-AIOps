# Đợt b2 (G6-22) — đợt live báo cáo Track C trên bản freeze `v2.14.0`

Viết và commit TRƯỚC lần tiêm đầu, cùng `plan.yaml` (nhãn, seed `20261209`, purpose `report`, 7 kịch bản × 2 = 14 case,
`eval/mvp_metrics.md` §1). Không sửa hai file này sau khi đã thấy kết quả. Nhánh `eval/G6-22-b2` không rebase, squash
hay force-push; xung đột với `develop` thì merge `develop` vào nhánh.

## Môi trường

- Máy: `k3s-docker` (testing / bench, không CD). Chỉ namespace `boutique` bị tiêm.
- Backend + web: image `v2.14.0` (tag release freeze, `21ebf7b`, G6-21). Code `eval/live/` và `src/` ở `develop`
  `206de6d` giống hệt tag (`git diff v2.14.0 206de6d -- eval/live src` rỗng).
- Agent chạy trong backend với cấu hình freeze (model, prompt, luật gom alert trễ G6-21 `INCIDENT_LATE_ALERT_MINUTES`
  = 3, memory live G5-29.1). Langfuse project `ncs-bench` (Secret `aiops-langfuse` cập nhật trước đợt; giờ restart
  backend ghi ở JOURNAL).
- Runner: bản clone riêng `~/doan/bench-g622` ở commit chứa file này, cây sạch.
  `python3 eval/live/run_bench.py run --batch b2 --user sre2`, tuần tự. Runner KHÔNG gửi duyệt / approve đề xuất (giữ
  HITL); chaos tự gỡ khi hết hạn.
- Không chạy cùng lúc bench khác (G6-20 đã xong): `pgrep -af "run_bench|quiet|compare.py|run_heldout"` rỗng trước khi chạy.

## Điều kiện bắt đầu

- 0 object Chaos Mesh; 0 incident `open` / `diagnosing`; không incident resolved trong 30 phút gần nhất; boutique đủ pod
  Running; ≥ 30 phút yên sau lần restart backend (baseline 30 phút không bị `suspect`, kiểm `baseline.json`).
- Bắt đầu muộn nhất 19:00 (+07) 09/12; muộn hơn thì hỏi Hiếu trước.

## Luật chạy lại (viết trước)

1. Case bị `measure.py` loại (`clean_before = false` hoặc backend restart trong case) → `run --redo <case>`. Backend
   restart do chính agent (vd. OOM) vẫn chạy lại nhưng ghi vào findings.
2. `case_error` của runner (case chưa `case_done`) → chạy lại `run` (resume), không cần `--redo`.
3. **Không** chạy lại vì kết quả chẩn đoán sai, vì `baseline: timeout` hay `env_reset` (không bị loại; report nêu).
4. Runner lỗi cần sửa code → dừng, báo Hiếu, không sửa giữa đợt.

Mỗi lần chạy lại ghi JOURNAL (case, lý do, giờ).

## Mốc cắt

Không bắt đầu case mới sau 02:45 (+07) 10/12. Cần dừng: chờ case đang chạy `case_done`, dừng runner, kiểm 0 object
Chaos Mesh và `/chaos` không còn lần tiêm đang chạy, chấm phần đã có (INSUFFICIENT nếu < 14 case hợp lệ), báo Hiếu.

## Chấm

- `python eval/live/measure.py eval/live/runs/b2 --quiet eval/live/runs/q1` (15 chỉ số `eval/thresholds.yaml`).
  **FP / 8 giờ yên là số tạm**: `q1` chạy 03/12 trên `sha-29cf2b6`, trước freeze và trước luật gom trễ G6-21; số FP
  báo cáo chốt khi đợt quiet `q2` (G6-23) xong, chấm lại bằng `--quiet eval/live/runs/q2`.
- Báo thêm (không có ngưỡng trong `thresholds.yaml`): p90 thời gian chẩn đoán (ticket: p90 < 3 phút), median thời gian
  phát hiện tới backend (`stages.total_s`), model + phiên bản prompt, `env_resets`, case tiêm khi tín hiệu chưa về nền.
- **Path validity live (báo riêng, PRD §9)**: `eval.bench.metrics.path_valid` trên incident đầu của mỗi case không bị
  loại, mẫu số = số RCA hợp lệ theo `is_valid_output` (cùng cách Track A). `path_valid` chỉ kiểm cờ verifier và
  đường lan không rỗng, không đối chiếu topology live.

## Dữ liệu nhạy cảm trước khi commit

- `cases/*.json`: `trace_url` → `"[masked]"` (đọc / ghi bằng `json`, `measure.py` không dùng trường này).
- `recordings/*.json.gz`: che số thẻ, CVV, hạn thẻ trong log (loadgenerator dùng thẻ giả, như b1).
- Kiểm sau khi che: grep ra 0 cho số thẻ / CVV / hạn thẻ / `trace_url` có URL / `pk-lf` / `sk-lf` / IP Tailscale;
  `measure.py --no-report` trước và sau khi che cho `score.json` giống nhau; `eval/live/regress.py … --mock` đủ N/N.
