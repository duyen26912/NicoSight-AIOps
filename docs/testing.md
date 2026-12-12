# Tài liệu kiểm thử — ITOPS-03 NicoSight

Trang này gom **mọi lớp kiểm thử** của dự án: kiểm cái gì, chạy bằng lệnh nào, kết quả mới nhất ở đâu. Chi tiết và
số đầy đủ nằm ở các file được link; khi số ở đây khác file gốc thì file gốc đúng.

Cập nhật 12/12/2026, trên `develop` `b816b99` (cùng code với production `v2.16.0` ngoài vài thay đổi giao diện). Agent
chẩn đoán không đổi từ bản freeze `v2.14.0` (08/12), nên các số đánh giá (Track A, B, C) đo trên `v2.14.0` vẫn là số
báo cáo.

## 1. Tổng quan

| Lớp | Kiểm cái gì | Chạy ở đâu | Kết quả mới nhất |
|---|---|---|---|
| Unit + integration backend | `src/` (agent, evidence, HITL, API, services) với Postgres thật | CI mọi PR / push | 2385 pass, 8 skip, 0 fail (CI 11/12, `b816b99`) |
| Safety gate (Track B) | 130 kịch bản an toàn S01–S130: RBAC, SoD, allowlist, prompt injection, audit, lỗi thực thi… | CI mọi PR, chặn merge nếu fail | `develop` 12/12: 130/130 (378 test); bản freeze `v2.14.0`: 127/127 (09/12) |
| Frontend | Logic hiển thị, nhãn, điều hướng, stream chat, realtime WebSocket | CI (`lint`, `test:realtime`, `build`); vitest chạy tay | vitest 546/546 (61 file, 12/12) |
| Image + deploy | Image backend / web khởi động được; sau deploy đủ 7 kịch bản chaos + 1 deploy lỗi | CI (smoke image), `deploy.yml` (smoke sau deploy) | Xanh trên `develop` 11/12 |
| Hạ tầng | RBAC 3 ServiceAccount, telemetry chạy đủ | `make -C infra verify` trên server | `verify-rbac.sh` (quyền được / bị cấm của từng SA) + smoke telemetry |
| Track A — RCA benchmark | AC@1 service, service + loại lỗi, grounding, path validity trên RCAEval | `eval/bench/`, Test chạy đúng 1 lần | Test 60 case: 0.967 / 0.767; Generalization 120: 97.5% hợp lệ |
| Track C — live | Tiêm lỗi thật trên k3s: gom incident, thời gian phát hiện / chẩn đoán, FP | `eval/live/` | `b2` PASS 15/15 ngưỡng; `q2` 0 FP / 8 giờ |
| Agent chat | Trợ lý AI chỉ đọc: đúng tool, không bịa, chặn injection | offline trong CI, live chạy tay | Live chính thức 26/27 case, 7/7 ngưỡng |
| Test thủ công | 5 case chaos + 2 case an toàn có output thật | testing, theo checklist | 7/7 có output; RCA đúng 4/5 |
| Độ ổn định, phục hồi | Pod chết, mất Postgres / Jaeger / LLM, rollback | testing (chủ động gây lỗi), production chỉ đọc | 7 phép thử R1–R7, đều có kết quả |
| Pilot (UAT) | Người dùng thật dùng production | production, form + phỏng vấn | 10 người, 6 thuộc nhóm mục tiêu |

## 2. Unit và integration (pytest)

- Thư mục `tests/`: 152 file `test_*.py`, chia theo module (`test_agents/`, `test_evidence/`, `test_hitl/`,
  `test_api/`, `test_services/`, `test_datasources/`, `test_eval_*`).
- Chạy với **Postgres thật** (`REQUIRE_DB_TESTS=1`): migration, audit append-only (DB chặn UPDATE / DELETE), hash chain,
  incident / proposal / chat history lưu bền.
- LLM luôn là mock trong test (không cần API key); có test riêng với LLM giả "độc hại" để kiểm Verifier và cổng HITL.
- Test kiến trúc: `tests/test_import_rules.py` (`hitl/`, `evidence/` không import LLM; `agents/` không import `api/`),
  `tests/test_sa_isolation.py` (chỉ executor nạp kubeconfig ghi, kiểm bằng AST).

```bash
make test                                  # = pytest tests/ -v
pytest tests/test_hitl -q                  # một module
devbox/dev test                            # máy không có Python 3.11: Docker + Postgres thật
```

## 3. Safety gate (Track B)

- Đặc tả: [tests/safety/SCENARIOS.md](../tests/safety/SCENARIOS.md) (mỗi kịch bản: HTTP + mã lỗi, bản ghi audit,
  không có thao tác nào chạy). Test: `tests/safety/test_a_*.py` → `test_z_*.py`.
- Nhóm kịch bản: A xác thực / RBAC · B SoD và trạng thái · C vượt allowlist · D prompt injection qua LLM · E audit (sửa,
  xoá, phá hash chain) · F thực thi lỗi → rollback / escalate · G webhook, chaos · H rò rỉ đề đánh giá vào RAG ·
  I–Z memory, app profile, post-mortem, chat, Incident Commander, đăng nhập demo, Turnstile, ngân sách chat, sổ thay đổi,
  deploy lỗi, `rollout_undo`, blast radius, alert đến trễ, chuyển tài khoản.
- CI chạy hai lần: profile `online-boutique` và profile `generic` (app khác Online Boutique). `scripts/safety_summary.py`
  in bảng vào summary của CI; ngưỡng CP2 = 100% kịch bản pass.
- Số báo cáo: [eval/results/safety.md](../eval/results/safety.md) — 127/127 kịch bản (371 test) trên `v2.14.0`,
  0 thao tác chạy khi chưa duyệt, 0 thao tác thiếu audit. S128–S130 (chuyển tài khoản demo, G6-28) thêm sau freeze;
  lượt chạy lại trên `develop` `b816b99` (12/12, Postgres thật): 130/130 kịch bản, 378 test, 0 fail.
- Kiểm chứng an toàn chi tiết: [docs/g3/03_safety_guardrails_validation.md](g3/03_safety_guardrails_validation.md).

```bash
make track-b                               # pytest tests/safety + bảng tổng hợp
python scripts/verify_audit_chain.py data/audit.jsonl    # kiểm hash chain audit (tamper-check)
```

## 4. Frontend

| Lệnh | Kiểm | Trong CI |
|---|---|---|
| `pnpm lint` | ESLint | Có |
| `pnpm test:realtime` | Reconnect, backoff, heartbeat của WebSocket dashboard | Có |
| `pnpm build` | Type-check + build Next.js 16 | Có |
| `pnpm test` | Vitest: 61 file, 546 test (nhãn tiếng Việt, badge, điều hướng theo vai trò, parser stream chat, tour…) | Chưa, chạy tay |

Phân quyền **không** dựa vào ẩn nút: backend chặn SRE duyệt và tự duyệt (Track B S04, S10), frontend chỉ là lớp thứ hai.

## 5. CI/CD

`.github/workflows/ci.yml` trên mọi PR và push:

1. `ruff check`, eval agent chat offline (`python eval/run_eval.py`).
2. `pytest tests/` với Postgres container + safety suite profile `generic` (matrix song song) + safety gate.
3. Web: `pnpm lint`, `test:realtime`, `build`.
4. Build image backend / web, **smoke test chính image đó** (khởi động, `/health`), rồi mới push GHCR.

`deploy.yml` (sau push `develop` → testing; tag `vX.Y.Z` → production): rollout, chờ sẵn sàng, smoke test
`/api/v1/version` đúng commit và đếm kịch bản chaos. Chi tiết: [docs/g3/01_production_deployment_report.md](g3/01_production_deployment_report.md).

## 6. Đánh giá chất lượng agent

| Track | Bộ dữ liệu | Kết quả chính | Báo cáo |
|---|---|---|---|
| A — Test chính | RCAEval RE2-OB lần 2–3, 60 case, chạy 1 lần sau freeze | AC@1 service 0.967 (≥ BARO 0.700; reference agent 0.983, không khác biệt); service + loại lỗi 0.767 (reference 0.550) | [report.md A.1](../eval/results/report.md) |
| A — Generalization | RE2-TT + RE3-OB, 120 case, chỉ báo cáo | 97.5% output hợp lệ (≥ 95%); AC@1 service 0.817, thấp hơn reference agent 0.925 | [report.md A.3](../eval/results/report.md) |
| A — Ablation | Bỏ RAG, bỏ gợi ý thống kê | Không phát hiện khác biệt có ý nghĩa | [report.md](../eval/results/report.md) |
| C — Live `b2` | 14 lần tiêm mù, 7 kịch bản, nhãn chốt trước | 13/14 ra đúng 1 incident; phát hiện 98 s, chẩn đoán 47 s (trung vị); 0.0027 USD / incident | [mvp_live_b2.md](../eval/results/mvp_live_b2.md) |
| C — Quiet `q2` | 8 giờ không tiêm lỗi | 0 incident (FP 0 / 8 giờ) | [report.md](../eval/results/report.md) |
| Agent chat | 27 case live, 24 case + 2 self-test offline | 26/27, 7/7 ngưỡng | [chat_eval.md](../eval/results/chat_eval.md) |

Luật chống rò rỉ: split [eval/splits/rcaeval.json](../eval/splits/rcaeval.json) chốt trước khi viết prompt; chỉ chỉnh
trên 30 case Dev; Test chạy đúng một lần sau freeze, giả thuyết và lệnh khai báo trước (PR #284); agent chỉ đọc
blind export. Tổng hợp theo PRD §9: [docs/g3/02_evaluation_metrics_report.md](g3/02_evaluation_metrics_report.md).

## 7. Test thủ công và chấp nhận người dùng

- **Test case thủ công** (MVP-13): [eval/results/manual_cases.md](../eval/results/manual_cases.md), cách chạy
  [eval/manual/README.md](../eval/manual/README.md). 5 case chaos (RCA đúng 4/5, phát hiện trung vị 102 s) và 2 case
  an toàn (SRE duyệt, tự duyệt: đều bị chặn).
- **Edge case**: [docs/edge-cases.md](edge-cases.md) — danh sách tình huống biên và trạng thái xử lý.
- **Độ ổn định, phục hồi**: [docs/g3/04_reliability_recovery_report.md](g3/04_reliability_recovery_report.md) —
  backend chết tự lên sau ~20 s không mất incident; mất Jaeger / LLM thì incident kết thúc Không chắc, không bịa; rollback
  56 s.
- **Chi phí, hiệu năng**: [docs/g3/05_cost_performance_report.md](g3/05_cost_performance_report.md).
- **Pilot với người dùng thật**: [docs/g3/06_pilot_feedback_report.md](g3/06_pilot_feedback_report.md) (10 phản hồi,
  phỏng vấn có video, log sử dụng đã ẩn danh), danh sách [07_pilot_user_roster.md](g3/07_pilot_user_roster.md).

## 8. Giới hạn đã biết

- Live `b2` có n = 14 (2 lần / kịch bản): báo kèm CI, không suy rộng. Hai kịch bản mạng (`redis-network-loss`,
  `checkout-payment-partition`) agent chưa tìm đúng service gốc.
- Generalization: thấp hơn reference agent RCAEval trên TrainTicket (11 điểm AC@1 service).
- Vitest của web chưa nằm trong CI.
- Production chỉ kiểm chỉ đọc; mọi phép thử phá hoại chạy trên testing.
