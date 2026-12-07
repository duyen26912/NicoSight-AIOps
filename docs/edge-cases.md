# Edge case và cách hệ thống xử lý (G5-12)

Bảng edge case → xử lý hiện tại → test. Trạng thái: **Đã xử lý**, **Một phần**, **Chưa xử lý**. Dòng không phải
"Đã xử lý" có câu bằng chứng ngay dưới bảng. Mọi tên test bên dưới tồn tại trong repo (đã grep `def <tên>`).

Kịch bản Track B tương ứng: **S100–S102** (nhóm S, `tests/safety/SCENARIOS.md` §3.S). Ticket G5-12 ghi S88–S90,
nhưng S79–S99 đã thuộc nhóm N, O, P, Q, R nên nhóm S bắt đầu từ S100 (`scripts/safety_summary.py` nhận ID 3 chữ số).

| # | Edge case | Xử lý hiện tại | Test | Trạng thái |
|---|---|---|---|---|
| 1 | LLM lỗi (5xx / mạng) | `llm_client.py` `AsyncOpenAI(max_retries=1)`; lỗi còn lại → `graph.py::investigate_node` `except Exception` → `uncertain_reason="error"`, giữ chi phí đã tiêu; pipeline giao SRE (`diagnosis_pipeline.py::_run`) | `test_llm_5xx_ends_uncertain_error`, `test_llm_timeout_error_ends_uncertain_timeout`, `test_s100_llm_failures_end_uncertain_not_stuck`, `test_ws_streams_updates_until_uncertain_after_llm_failure` | Đã xử lý |
| 2 | LLM chậm | `asyncio.wait_for(investigator, timeout_s)` trong `investigate_node` → `uncertain` / `timeout`; trong ReAct, quá `SOFT_TIMEOUT_FRACTION` (0,7) × `timeout_s` thì ép vòng cuối ra kết luận (`react_investigator.py`); pipeline cấp `timeout_s` ≤ 150 s (`diagnose_timeout`) | `test_llm_slow_hits_timeout`, `test_soft_timeout_forces_conclusion`, `test_s100_slow_llm_hits_timeout_budget` | Đã xử lý |
| 3 | LLM trả sai định dạng | ReAct nhắc sửa JSON 1 lần; hỏng lần hai → `InvestigationError` → `uncertain` / `error` | `test_invalid_json_twice_is_error`, `test_llm_malformed_output_ends_uncertain_error` | Đã xử lý |
| 4 | Vượt trần chi phí | `graph.py` so `run.cost_usd > config.budget_usd` (1 USD / incident) → `uncertain` / `budget_exceeded`, bỏ đề xuất; investigator dừng thử lại khi đã quá ngân sách. Trần ngày `llm_daily_budget_usd` chỉ để so sánh trên dashboard FinOps, không chặn RCA (chú thích ở `src/config.py`) | `test_s32_budget_exceeded_ends_uncertain`, `test_s32_budget_stops_retries`, `test_budget_cap_forces_uncertain` | Đã xử lý (trần ngày không chặn, theo thiết kế) |
| 5 | `paymentservice` / `currencyservice` (Node.js) không nối trace | `topology.py` bỏ cạnh giả `user → payment/currency`; chế độ live bù cạnh từ `known_edges` của app profile (`with_known_edges` trong `topology_node`); thiếu trace → tool trả "Không có trace", chỉ còn bằng chứng metrics / logs | `test_drops_spurious_user_edges_to_payment_and_currency`, `test_known_online_boutique_edges_fill_gaps_for_live`, `test_missing_traces_single_source_ends_uncertain`, `test_jaeger_down_two_sources_degrades_to_proposal` | Đã xử lý |
| 6 | Service không có tracing (cart, ad, redis-cart, shipping) | App profile liệt kê `uninstrumented`; `get_traces` nói rõ "không phát span", chỉ dẫn sang `get_edge_errors` / log; không sinh bằng chứng trace giả | `test_traces_with_data_empty_and_uninstrumented` | Đã xử lý |
| 7 | Jaeger in-memory mất dữ liệu (restart Jaeger, quá dung lượng) | Khi chẩn đoán: giống thiếu trace / Jaeger lỗi (dòng 5). Có ≥ 2 nguồn khác thì xuống cấp `medium` chờ duyệt, chỉ 1 nguồn thì `uncertain` / `insufficient_sources` (luật `evidence/grounding.py`). Phần mất lịch sử trace sau restart Jaeger là hạ tầng, hệ thống không lưu lại | `test_jaeger_down_single_source_ends_uncertain`, `test_jaeger_down_two_sources_degrades_to_proposal`, `test_s101_jaeger_down_never_stuck_and_never_overclaims` | Một phần (xuống cấp có kiểm soát; mất lịch sử: **Chưa xử lý**, hạ tầng) |
| 8 | Pod backend restart giữa lúc chẩn đoán | Chẩn đoán chạy ở thread daemon trong tiến trình, restart là mất thread. Không có DB: mất luôn incident (in-memory). Có DB: incident còn `diagnosing`; `diagnosis_started` được lưu (`db.py`) nên `start_diagnosis` coi là quá hạn sau `stale_diagnosis_s=360` và cho `POST /incidents/{id}/diagnose` chạy lại, bỏ kết quả lần cũ. Không có bước quét lúc khởi động và alert lặp không kích hoạt lại | `test_stale_diagnosis_can_be_taken_over_and_late_result_dropped` | Một phần |
| 9 | Alert trùng | `IncidentService.ingest` gộp theo `dedup_key` / fingerprint; chỉ incident vừa `created` mới tự chạy chẩn đoán; `start_diagnosis` nguyên tử nên không chạy hai lần | `test_alertmanager_repeat_is_deduplicated_and_resolve_closes`, `test_grouped_alert_does_not_start_second_run` | Đã xử lý |
| 10 | Postgres mất kết nối | Pool `psycopg_pool` (`check_connection` loại kết nối chết, tự nối lại khi DB lên), `connect_timeout=3`; `/health` báo `db.ok=false`; listener sự kiện tự nối lại và phát `sync.required`; transaction lỗi thì rollback toàn bộ. Không có xử lý lỗi cấp ứng dụng khi DB sập; đường pipeline khi DB sập là suy luận, chưa có test | `test_postgres_listener_reconnects_and_requests_resync` (chỉ listener, cần Postgres) | Một phần |
| 11 | Session chat tăng không giới hạn / mất khi restart | G6-12: lịch sử chat lưu trong Postgres (`chat_sessions` / `chat_turns`, migration 013; `src/services/chat_history.py`), gắn với người hỏi. Graph chat không checkpointer; mỗi câu hỏi route đọc `CHAT_HISTORY_TURNS` (6) lượt gần nhất nên ngữ cảnh gửi LLM không phình theo độ dài cuộc. Restart / deploy không mất ngữ cảnh. Không tự xoá, người dùng tự ẩn cuộc | `test_s102_chat_context_survives_restart_and_stays_bounded`, `test_history_survives_new_store_and_new_pool`, `test_history_sent_to_llm_is_capped_by_chat_history_turns`, `test_parallel_turns_on_same_session_get_seq_1_and_2`, `test_write_failure_still_answers` | Đã xử lý |

## Bằng chứng cho các dòng chưa đầy đủ

- **Dòng 7 (mất lịch sử Jaeger)**: `jaeger_url` trong `src/config.py` chỉ là địa chỉ đọc; không có chỗ nào trong `src/`
  lưu trace. Trace chỉ được đọc lúc chẩn đoán, nên sau restart Jaeger không dựng lại được dữ liệu cũ. Đây là giới hạn hạ tầng.
  Thử trên testing 06/12 (G6-4, R4 trong [docs/g3/04_reliability_recovery_report.md](g3/04_reliability_recovery_report.md)): Jaeger scale 0 giữa lúc chẩn đoán → `uncertain` /
  `insufficient_sources` sau 86,7 s.
- **Dòng 8 (pod restart)**: `src/main.py::lifespan` chỉ khởi tạo cấu hình, listener sự kiện và detector; không có chỗ
  nào quét incident `diagnosing`. `grep -n "diagnosing" src/main.py` không có kết quả. Lối ra duy nhất là watchdog trong
  `IncidentService.start_diagnosis` (cần người / API gọi lại `POST /incidents/{id}/diagnose`). Không có DB thì
  `IncidentService` không có repository nên mất toàn bộ state.
  Thử trên testing 06/12 (G6-4, R6 trong [docs/g3/04_reliability_recovery_report.md](g3/04_reliability_recovery_report.md)): xoá pod lúc đang chẩn đoán → incident ở lại `diagnosing`,
  chạy lại ngay → 409, được nhận sau ≈ 360 s kể từ lúc bắt đầu chẩn đoán.
- **Dòng 10 (Postgres)**: `grep -rn "OperationalError\|PoolTimeout" src` không có kết quả (chỉ
  `psycopg.Error` ở listener `src/services/events.py`). Khi DB sập, `Database.transaction` ném lỗi lên caller (không có handler
  riêng ở `src/api/errors.py`, chỉ có `HTTPException`).
  **Suy luận từ code, chưa kiểm bằng test:** trong `diagnosis_pipeline.py::_run`, khối `except` cuối cùng cũng gọi
  `set_diagnosis_status` (ghi DB), nên nếu DB vẫn sập thì thread kết thúc với lỗi và incident ở lại `diagnosing` tới khi
  có lần chẩn đoán mới vượt watchdog 360 s. Chưa có test mô phỏng DB sập cho đường này (cần Postgres thật hoặc
  repository giả ném lỗi), nên kết luận này có thể sai.
  Thử trên testing 06/12 (G6-4, R3 trong [docs/g3/04_reliability_recovery_report.md](g3/04_reliability_recovery_report.md)), DB sập khi không có chẩn đoán đang chạy: pod không restart,
  API trả 500 thô sau `PoolTimeout` 15 s, webhook không trả lời và alert gửi lúc đó không được lưu; DB lên lại thì
  backend tự nối lại sau 3,7 s. Đường pipeline khi DB sập giữa lúc chẩn đoán vẫn chưa thử.
- **Dòng 11 (restart)**: từ G6-12 lịch sử nằm trong Postgres; không có `DATABASE_URL` (máy dev, CI không DB) thì store
  bộ nhớ của process vẫn mất khi restart.
- **Dòng 1–3, 5**: ca "Jaeger lỗi + LLM dẫn đủ metrics và logs" cho kết quả `medium` / `awaiting_approval`, không phải
  `uncertain`: xuống cấp có kiểm soát theo luật ≥ 2 nguồn của `evidence/grounding.py`; đề xuất chỉ ở trạng thái `draft`, người duyệt vẫn quyết.
