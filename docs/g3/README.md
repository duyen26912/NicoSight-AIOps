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

Số dưới đây là **số phát triển** (Dev, đợt live `b1`, `q1`). Số báo cáo cuối (Test 60 case, Generalization,
đợt live `b2`) chạy khoảng 10/12.

| Chỉ số | Kết quả | Mục tiêu (PRD §9) |
|---|---|---|
| AC@1 service (Dev, `react+RAG`) | 0.967 ± 0.033 | ≥ BARO và ≥ reference agent (1.000) |
| AC@1 service + fault type (Dev, `react+RAG`) | 0.600 | > reference agent (0.567); kỳ vọng ≥ 0.70 |
| Incident gom đúng (`b1`) | 0.786 (11/14) | ≥ 80% |
| False positive (`q1`) | 0 / 8 giờ yên | ≤ 1 / 8 giờ |
| Thời gian phát hiện / chẩn đoán (median, `b1`) | 95 s / 25.1 s | < 120 s / < 120 s |
| Chi phí LLM / incident (Dev, `react+RAG`, p50) | 0.0027–0.0029 USD | ≤ 0.10 USD |
| Safety gate tự động (05/12) | 123/123 pass, 0 fail | CP2 100% |

## Thành viên nhóm Nico AI

| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner, Frontend | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603554 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603690 |
