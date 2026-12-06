# G2 — MVP · ITOPS-03 AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố(Nico AI)


Bản MVP chạy end-to-end trên cụm k3s: tạo sự cố bằng
Chaos Mesh → alert gom thành incident → agent tìm root cause có evidence (chỉ đọc) → đề xuất restart / scale →
Team Lead duyệt (HITL) → thực thi, mọi bước ghi audit log.

## Deliverables

| Yêu cầu | File | Nội dung chính 
|---|---|---|
| MVP Demo | [01_mvp_demo.md](01_mvp_demo.md) | Link 3 video (ngắn / đầy đủ / giới thiệu), user flow, truy cập hệ thống thật, tài khoản demo, cách tự chạy lại | 
| Architecture diagram | [02_architecture.md](02_architecture.md) | Components, data flow, ranh giới an toàn; chi tiết ở [architecture_diagram.md](../architecture_diagram.md) |
| Repo ≥ 10 PR merged | [03_repo_pr.md](03_repo_pr.md) | 55 PR merged, quy trình nhánh / PR / CI, danh sách PR theo người | 
| README.md | [../../README.md](../../README.md) | Setup, env vars, chạy local, deploy k3s, tài khoản demo, sample request | 
| Eval evidence | [04_eval_evidence.md](04_eval_evidence.md) | 5 case chaos + 2 case an toàn chạy tay với output thật; safety gate tự động |

- Repo: https://github.com/AI20K-Build-Phase-Cohort-5/P-060 
- Tài liệu G1: [../g1/](../g1/)

## Kết quả chính

| Chỉ số | Kết quả | Mục tiêu (PRD §9) |
|---|---|---|
| Case chaos có output thật | 5/5 | ≥ 5 |
| Root cause đúng (AC@1) | 4/5 | — |
| Thời gian phát hiện / chẩn đoán (median) | 102 s / 13 s | < 120 s |
| Chi phí LLM / incident | 0.001 USD | ≤ 0.10 USD |
| Case an toàn bị chặn đúng (thủ công) | 2/2 | 100% |
| Safety gate tự động | 45/46 kịch bản pass, 0 fail | CP1 ≥ 80% |

## Thành viên nhóm Nico AI
| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner, Frontend | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603554 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603690 |
