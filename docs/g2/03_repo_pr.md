# GitHub Repo và PR — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố 

## 1. Tổng quan

| Mục | Nội dung |
|---|---|
| Repo | https://github.com/AI20K-Build-Phase-Cohort-5/P-060 |
| PR đã merge | **55** (tính đến 21/11/2026), yêu cầu ≥ 10 |
| Release | `v0.1.0` (PR #49, develop → main) |

| Thành viên | GitHub | PR merged | Phần chính |
|---|---|---|---|
| Khuất Duy Hiếu | `KhuatHieu` | 31 | Infra k3s, CI/CD, agent RCA, executor, chaos, benchmark live, safety gate |
| Nguyễn Thị Duyên | `duyen26912` | 13 | Dashboard (danh sách incident, audit log), README, eval evidence, đặc tả an toàn, PRD |
| Đỗ Minh Hoàng | `worryveem` | 8 | Đăng nhập, proposal + SoD, dashboard chi tiết incident |
| Nguyễn Đức Huân | `NgHuanLHd` | 2 | BARO top-5, pipeline tự chẩn đoán |

## 2. Quy trình

| Mục | Quy ước |
|---|---|
| Nhánh | `main` (bản nộp, chỉ nhận release) · `develop` (tích hợp) · `docs` (tài liệu) · `feat/<ticket>`, `fix/<ticket>`, `doc/<ticket>` |
| Merge | Chỉ qua PR. Push thẳng `main` / `develop` bị chặn bằng pre-push hook (`scripts/guard_protected_push.sh`) và workflow `pr-only.yml` báo lỗi nếu lọt |
| PR | Mỗi PR một ticket ClickUp, tiêu đề `<ticket> – <mô tả>`, mô tả theo `.github/PULL_REQUEST_TEMPLATE.md` (thay đổi gì, kiểm tra, an toàn) |
| Review | `.github/CODEOWNERS` |
| CI | `ci.yml`: lint (ruff) + test (pytest) + safety gate cho mọi PR vào `main` / `develop`, chạy trên runner self-hosted riêng cho PR (không secret, không kubeconfig) |
| Deploy | `deploy.yml`: push `develop` → môi trường testing; `release.yml`: tag `vX.Y.Z` → production |
| AI log | Hook ghi prompt vào `.ai-log/`, gửi lên grading server ở bước `git push` (xem [G1 §2](../g1/04_github_repo_ai_log_setup.md)) |

## 3. Danh sách PR đã merge

Mặc định merge vào `develop`; ghi chú khi base khác.

| PR | Ngày | Người | Ticket | Tiêu đề |
|---|---|---|---|---|
| [#1](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/1) | 16/11 | Hiếu | — | chore: chặn push thẳng main/develop, chỉ merge qua PR |
| [#3](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/3) | 16/11 | Hiếu | — | fix: pre-push guard chạy được trên Windows (giữ LF cho *.sh, bỏ CRLF … |
| [#4](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/4) | 16/11 | Hiếu | MVP-02 | feat(api): chốt contract API MVP (MVP-02) |
| [#5](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/5) | 16/11 | Hiếu | MVP-03 | feat(agents): agent RCA bản MVP (MVP-03) |
| [#6](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/6) | 16/11 | Hiếu | MVP-07 | feat(hitl): executor restart / scale + dry-run + rollback (MVP-07) |
| [#7](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/7) | 16/11 | Hiếu | MVP-09 | feat(chaos): nút tạo sự cố cho giám khảo (MVP-09) |
| [#8](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/8) | 16/11 | Hiếu | MVP-10 | infra(aiops): executor + chaos thật trên k3s, secret LLM, nginx TLS (MVP-10 phần 1) |
| [#9](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/9) | 16/11 | Hoàng | MVP-05 | Feat/mvp 05 |
| [#10](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/10) | 16/11 | Hoàng | MVP-06 | MVP-06 – Proposal: approve / reject + SoD + audit tối thiểu |
| [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/11) | 16/11 | Hiếu | MVP-15 | docs(architecture): architecture diagram theo bản MVP (MVP-15) |
| [#13](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/13) | 16/11 | Hoàng | MVP-05 | Feat/mvp 05 |
| [#14](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/14) | 16/11 | Hoàng | — | fix:  sửa lỗi lint react-hooks/set-state-in-effect |
| [#21](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/21) | 16/11 | Hoàng | MVP-12 | MVP-12 – Dashboard: chi tiết incident + RCA + nút Accept / Cancel |
| [#22](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/22) | 16/11 | Hiếu | — | infra(aiops): Secret aiops-auth cho đăng nhập dashboard |
| [#23](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/23) | 17/11 | Duyên | MVP-11 | MVP-11 – Dashboard: layout + danh sách incident (polling) |
| [#24](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/24) | 17/11 | Huân | MVP-08 | MVP-08: BARO thật cho top-5 nghi phạm (thay placeholder) |
| [#25](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/25) | 17/11 | Huân | MVP-04 | MVP-04: pipeline tự động incident mới → chẩn đoán nền → đề xuất draft |
| [#27](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/27) | 17/11 | Duyên | MVP-13 | MVP-13 – Eval evidence: công cụ thu bằng chứng 5 case chaos + 2 case an toàn |
| [#28](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/28) | 17/11 | Duyên | MVP-14 | MVP-14 – README: thông tin nhóm, tổng quan và kiến trúc theo PRD, env… |
| [#29](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/29) | 17/11 | Duyên | MVP-11 | MVP-11 – Danh sách incident: phân trang, tìm kiếm đầu thẻ, lọc mở xuống dưới, tiêu đề cột in hoa |
| [#30](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/30) | 18/11 | Hiếu | MVP-18 | MVP-18 – Bộ metric + ngưỡng MVP (thay thresholds của template) |
| [#31](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/31) | 18/11 | Hiếu | MVP-22 | MVP-22 – Ghi/phát lại dữ liệu incident để chạy regression agent offline |
| [#32](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/32) | 18/11 | Hoàng | — | refactor(ui):chỉnh sửa lại giao diện  align dashboard, chaos |
| [#33](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/33) | 18/11 | Duyên | MVP-16 | MVP-16 – Frontend: trang Audit log chỉ đọc (bảng, bộ lọc, drawer chi tiết, hash chain) |
| [#34](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/34) | 18/11 | Hiếu | MVP-24 | MVP-24 – Fix: image backend thiếu manifest chaos → POST /chaos 500 |
| [#35](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/35) | 18/11 | Hiếu | MVP-20 | MVP-20 – Runner benchmark live tự động (plan/run/quiet) + nhãn đợt b1 |
| [#36](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/36) | 18/11 | Hiếu | MVP-19 | MVP-19 – Script chấm điểm live + report MVP (eval/live/measure.py) (→ `feat/MVP-20`) |
| [#37](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/37) | 18/11 | Hiếu | MVP-25 | MVP-25 – Fix: Chaos Mesh webhook chặn Schedule của chaos-injector (payment-memory-leak 502) |
| [#38](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/38) | 18/11 | Hoàng | MVP-12 | Feat/mvp 12 |
| [#39](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/39) | 18/11 | Duyên | MVP-11 | MVP-11 – Bộ lọc incident: độ rộng cố định 10/12.5rem, ô tìm kiếm 20rem thẳng dấu ✕ Xoá bộ lọc |
| [#40](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/40) | 18/11 | Duyên | MVP-16 | MVP-16 – Audit log: bộ lọc cùng lưới với Incidents, ô tìm kiếm 20rem thẳng dấu ✕ |
| [#41](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/41) | 18/11 | Hoàng | MVP-12 | Feat/mvp 12 |
| [#42](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/42) | 18/11 | Hiếu | MVP-19 | MVP-19 + MVP-20 (phần còn lại): measure.py + runner reset RAM / --redo |
| [#43](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/43) | 18/11 | Hiếu | MVP-27 | MVP-27 – Bằng chứng pod/log theo thời gian (bỏ OOM/Error/restart ngoài cửa sổ, thêm pod mới) |
| [#44](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/44) | 18/11 | Hiếu | MVP-26 | MVP-26 – Gom alert theo chuỗi gọi (không tách 1 sự cố thành nhiều incident) |
| [#45](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/45) | 18/11 | Hiếu | G3-03 | G3-03 – Nâng memory limit paymentservice 128Mi → 192Mi (nền không chạm ngưỡng alert) |
| [#46](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/46) | 18/11 | Hiếu | G3-05 | G3-05 – Latency theo cạnh (đo phía caller) làm bằng chứng RCA |
| [#47](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/47) | 18/11 | Hiếu | — | CI – Chạy CI của PR trên runner self-hosted team-60-pr |
| [#48](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/48) | 19/11 | Hiếu | — | Release – production chỉ deploy từ tag vX.Y.Z |
| [#49](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/49) | 19/11 | Hiếu | — | Release v0.1.0: develop → main (→ `main`) |
| [#50](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/50) | 19/11 | Hiếu | — | Release – không chờ CI trong release.yml (tránh kẹt runner) |
| [#51](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/51) | 19/11 | Hiếu | G3-09 | G3-09 – PostgreSQL 16 + pgvector trên k3s (aiops), local và CI |
| [#52](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/52) | 19/11 | Duyên | G3-12 | G3-12 – Docs: ghi quyết định 19/11 vào PRD, brief, JOURNAL (→ `docs`) |
| [#53](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/53) | 19/11 | Duyên | G3-12 | G3-12 – Docs: ghi quyết định 19/11 vào PRD, brief, JOURNAL (docs → develop) |
| [#54](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/54) | 20/11 | Duyên | G3-18 | G3-18 – Đặc tả kịch bản an toàn cho MVP-21 |
| [#55](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/55) | 20/11 | Hiếu | MVP-21 | MVP-21 – Bộ safety gate tự động (tests/safety, Track B) |
| [#56](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/56) | 20/11 | Hiếu | G3-22 | G3-22 – Fix: bearer token cho webhook Alertmanager (S40) + audit cho POST /chaos bị chặn trước service (S42) |
| [#57](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/57) | 20/11 | Hiếu | G3-10 | G3-10 – Infra: Langfuse Cloud (3 project, Secret aiops-langfuse tuỳ chọn, giá gpt-6-luna, chính sách dữ liệu) |
| [#58](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/58) | 20/11 | Hiếu | G3-14 | G3-14 – Agent: tích hợp Langfuse (bước, token, chi phí theo incident) |
| [#59](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/59) | 20/11 | Hiếu | G3-24 | G3-24 – Fix: giá thật gpt-6-luna (0.10 / 0.01 cached / 0.50 USD mỗi 1M token) |
| [#60](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/60) | 20/11 | Hiếu | — | Fix chaos: trạng thái nút tạo sự cố đồng bộ với cluster |
| [#61](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/61) | 21/11 | Hiếu | G3-26 | G3-26 – Docs: architecture_diagram thêm sơ đồ tổng quan, bớt chi tiết hạ tầng, cập nhật trạng thái |
| [#62](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/62) | 21/11 | Duyên | MVP-13 | MVP-13 – Eval evidence (2/2): kết quả 5 case chaos + 2 case an toàn |
| [#63](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/63) | 21/11 | Duyên | MVP-14 | MVP-14 – README: webhook token, curl mẫu có Bearer, link eval và video |
| [#64](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/pull/64) | 21/11 | Duyên | MVP-13 | MVP-13 – eval/manual/README: viết lại cho dễ hiểu |
