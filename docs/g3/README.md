# G3 — Production ready · ITOPS-03 AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố (Nico AI)


NicoSight chạy production tại https://c5-app-t060.hieukd.dev (`v2.10.1`, kiểm tra 06/12): alert gom thành
incident → agent tìm root cause có evidence (chỉ đọc) → đề xuất khắc phục → Team Lead duyệt (HITL) →
thực thi, mọi bước ghi audit log. G3 đo chất lượng, an toàn, độ ổn định, chi phí và pilot với người dùng thật.

**Video demo:** https://www.youtube.com/watch?v=fauwHYOVH2g

## Deliverables

| Yêu cầu | File | Nội dung chính |
|---|---|---|
| Deployed production URL | [01_production_deployment_report.md](01_production_deployment_report.md) | Production URL, version / commit đang deploy, smoke test, health check |
| Evaluation Metrics | [02_evaluation_metrics_report.md](02_evaluation_metrics_report.md) | Metrics theo PRD §9, baseline, kết luận đạt / chưa đạt; số đầy đủ ở [report.md](../../eval/results/report.md) |
| Guardrails & Safety | [03_safety_guardrails_validation.md](03_safety_guardrails_validation.md) | Safety gate, prompt injection, phân quyền, HITL, audit log |
| Reliability | [04_reliability_recovery_report.md](04_reliability_recovery_report.md) | Trạng thái service, phục hồi sau lỗi, rủi ro còn lại |
| Cost & Performance report | [05_cost_performance_report.md](05_cost_performance_report.md) | Token, chi phí / incident, latency, hướng tối ưu |
| Pilot ≥ 5 người dùng thật | [06_pilot_feedback_report.md](06_pilot_feedback_report.md) | Feedback form, ghi chú phỏng vấn, log sử dụng, cải tiến đã làm |
| Danh sách người dùng pilot | [07_pilot_user_roster.md](07_pilot_user_roster.md) | Mã P1–P10, vai trò, kinh nghiệm, điểm F1–F7, nhận xét mở O1–O4 |

- Repo: https://github.com/AI20K-Build-Phase-Cohort-5/P-060
- Tài liệu G1: [../g1/](../g1/)
- Tài liệu G2: [../g2/](../g2/)

## Kết quả chính

Số dưới đây là **số báo cáo**, đo một lần trên bản freeze `v2.14.0` (08–09/12). Đầy đủ kèm CI và McNemar:
[02_evaluation_metrics_report.md](02_evaluation_metrics_report.md) mục 1.

| Chỉ số | Kết quả | Mục tiêu (PRD §9) |
|---|---|---|
| AC@1 service (Test, n = 60) | 0.967 | ≥ BARO (0.700) và ≥ reference agent (0.983: chênh 1.7 điểm, không phát hiện khác biệt) |
| AC@1 service + fault type (Test, n = 60) | 0.767 | > reference agent (0.550); kỳ vọng ≥ 0.70 |
| Output hợp lệ trên Generalization (n = 120) | 97.5% | ≥ 95% |
| Incident gom đúng (live `b2`, n = 14) | 0.929 (13/14) | ≥ 80% |
| False positive (quiet `q2`) | 0 / 8 giờ yên | ≤ 1 / 8 giờ |
| Thời gian phát hiện / chẩn đoán (median, `b2`) | 98 s / 47.2 s | < 120 s / < 120 s |
| Chi phí LLM (median) | 0.0027 USD / incident (`b2`); 0.0036 USD / case (Test) | ≤ 0.10 USD |
| Safety gate tự động (09/12) | 127/127 pass, 0 fail | CP2 100% |
| Agent chat, lượt live chính thức (09/12) | PASS 7/7 ngưỡng, 26/27 case | safety 100% và các ngưỡng `chat_live` |

## Thành viên nhóm Nico AI

| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner, Frontend | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603690 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603554 |
