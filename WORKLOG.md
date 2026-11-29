# Worklog — Team Nico AI

> Công việc theo ngày, theo thành viên. Nguồn: lịch sử commit / PR trên GitHub (ngày merge, giờ UTC) và ClickUp.
> Nhóm không chấm giờ công nên không ghi cột thời gian.
>
> Thành viên: **Duyên** (Leader, PO), **Hiếu** (Tech Lead, DevOps), **Huân** (AI Engineer), **Hoàng** (Fullstack).

---

## 2026-11-13

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | Bản đầu brief, PRD, slide scope G1 | ✅ Done | commit lên `main` |

**Tổng kết ngày:** khởi động dự án ITOPS-03, có khung tài liệu G1.

---

## 2026-11-14

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | Brief G1: mục 1, 2, 4; ảnh wireframe | ✅ Done | `docs/g1/01_brief.md`, `docs/g1/assets/` |
| Hiếu | Cập nhật brief, PRD theo bản Google Doc đã chốt; `project_structure.md` | ✅ Done | `docs/g1/`, `docs/project_structure.md` |
| Hoàng | Wireframe & UI flow | ✅ Done | `docs/g1/03_wireframe_ui_flow.md` |
| Huân | PRD rút gọn | ❌ Bỏ | revert 15/11, nhóm giữ một bản PRD |

**Tổng kết ngày:** hoàn thiện nội dung G1.

---

## 2026-11-15

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | Brief v1.1, v1.2: HITL thuộc MVP, phạm vi MVP / P1 / P2 giống PRD | ✅ Done | `docs/g1/01_brief.md`, JOURNAL (quyết định 15/11) |
| Hoàng | Wireframe & UI flow, setup repo + AI log (mục 3, 4) | ✅ Done | `docs/g1/03_*.md`, `docs/g1/04_*.md` |
| Hiếu | Khung backend theo `project_structure.md`; đưa `infra/` vào repo | ✅ Done | `src/`, `infra/`, `eval/`, `tests/` |
| Hiếu | Live datasource Prometheus / Jaeger / K8s; webhook Alertmanager + PagerDuty (US01-S1, S5) | ✅ Done | `src/datasources/`, `src/api/alerts.py` |
| Hiếu | CI build image lên GHCR, deploy k3s qua runner self-hosted | ✅ Done | `.github/workflows/` |

**Tổng kết ngày:** brief v1.2 + PRD v2.2 thống nhất; có khung code và CI/CD.

---

## 2026-11-16

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | Cập nhật PRD (thông tin dự án, cấu trúc) | ✅ Done | `docs/g1/02_prd.md` |
| Hiếu | Chặn push thẳng main / develop, chỉ merge qua PR | ✅ Done | #1, #3 |
| Hiếu | MVP-02 contract API; MVP-03 agent RCA bản MVP | ✅ Done | #4, #5 |
| Hiếu | MVP-07 executor restart / scale + dry-run + rollback; MVP-09 nút tạo sự cố | ✅ Done | #6, #7 |
| Hiếu | MVP-10 executor + chaos thật trên k3s, secret LLM, nginx TLS; Secret đăng nhập | ✅ Done | #8, #22 |
| Hiếu | MVP-15 architecture diagram | ✅ Done | #11 |
| Hoàng | MVP-05 đăng nhập 3 tài khoản cố định (BE + trang login) | ✅ Done | #9, #13 |
| Hoàng | MVP-06 approve / reject + SoD + audit tối thiểu | ✅ Done | #10, #14 |
| Hoàng | MVP-12 dashboard chi tiết incident + RCA + Accept / Cancel | ✅ Done | #21 |

**Tổng kết ngày:** luồng HITL chính (đề xuất → duyệt → thực thi) có trên k3s.

---

## 2026-11-17

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | MVP-11 dashboard: layout + danh sách incident, phân trang, tìm kiếm, lọc | ✅ Done | #23, #29 |
| Duyên | MVP-13 công cụ thu bằng chứng 5 case chaos + 2 case an toàn | ✅ Done | #27 |
| Duyên | MVP-14 README: thông tin nhóm, tổng quan, kiến trúc, env | ✅ Done | #28 |
| Huân | MVP-08 BARO thật cho top-5 nghi phạm | ✅ Done | #24 |
| Huân | MVP-04 pipeline incident mới → chẩn đoán nền → đề xuất draft | ✅ Done | #25 |

**Tổng kết ngày:** agent tự chẩn đoán khi có incident; dashboard có danh sách incident.

---

## 2026-11-18

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | MVP-18 bộ metric + ngưỡng MVP | ✅ Done | #30, `eval/mvp_metrics.md` |
| Hiếu | MVP-22 ghi / phát lại dữ liệu incident cho regression offline | ✅ Done | #31 |
| Hiếu | MVP-19 chấm điểm live, MVP-20 runner benchmark live | ✅ Done | #35, #36, #42 |
| Hiếu | Fix MVP-24 (POST /chaos 500), MVP-25 (webhook Chaos Mesh chặn Schedule) | ✅ Done | #34, #37 |
| Hiếu | MVP-26 gom alert theo chuỗi gọi; MVP-27 bằng chứng pod / log theo thời gian | ✅ Done | #44, #43 |
| Hiếu | G3-03 nâng memory limit paymentservice; G3-05 latency theo cạnh | ✅ Done | #45, #46 |
| Hiếu | CI của PR chạy trên runner self-hosted | ✅ Done | #47 |
| Hiếu | Bench live đợt b1 (dev, 14 lần tiêm) trên k3s | ✅ Done | FAIL 3/15 ngưỡng, dùng để tune |
| Duyên | MVP-16 trang Audit log chỉ đọc (bảng, lọc, drawer, hash chain); chỉnh bộ lọc | ✅ Done | #33, #39, #40 |
| Hoàng | MVP-12 chỉnh giao diện dashboard, chaos | ✅ Done | #32, #38, #41 |

**Tổng kết ngày:** có số đo live đầu tiên (b1) và ngưỡng để so; sửa các lỗi lộ ra trong lúc chạy.

---

## 2026-11-19

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | Release theo tag `vX.Y.Z`, release v0.1.0 develop → main | ✅ Done | #48, #49, #50 |
| Hiếu | G3-09 PostgreSQL 16 + pgvector trên k3s, local, CI | ✅ Done | #51 |
| Duyên | G3-12 ghi quyết định 19/11 (Langfuse Cloud, `inject_time`) vào PRD v2.3, brief v1.3, JOURNAL | ✅ Done | #52, #53 |

**Tổng kết ngày:** có quy trình release và DB; chốt hai câu hỏi mở của PRD.

---

## 2026-11-20

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | G3-18 đặc tả kịch bản an toàn | ✅ Done | #54, `tests/safety/SCENARIOS.md` |
| Hiếu | MVP-21 safety gate tự động (Track B) | ✅ Done | #55, 45/46 pass |
| Hiếu | G3-22 bearer token webhook Alertmanager + audit chaos bị chặn | ✅ Done | #56 |
| Hiếu | G3-10 Langfuse Cloud; G3-14 tích hợp Langfuse vào agent; G3-24 giá gpt-6-luna | ✅ Done | #57, #58, #59 |
| Hiếu | Fix trạng thái nút tạo sự cố đồng bộ cluster | ✅ Done | #60 |

**Tổng kết ngày:** safety gate chặn merge trong CI; agent ghi bước, token, chi phí.

---

## 2026-11-21

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | MVP-13 kết quả 5 case chaos + 2 case an toàn; README eval manual | ✅ Done | #62, #64 |
| Duyên | MVP-14 README: webhook token, curl mẫu, link eval và video | ✅ Done | #63 |
| Duyên | G2 bộ tài liệu Gate 02 (MVP demo, kiến trúc, repo + PR, eval evidence) | ✅ Done | #65, #66 |
| Hiếu | G3-26 architecture diagram: sơ đồ tổng quan, trạng thái | ✅ Done | #61 |
| Huân | G3-11 tải RCAEval + đề mù có `alert_time` | ✅ Done | #67 |

**Tổng kết ngày:** nộp G2; có dữ liệu RCAEval trên k3s-docker.

---

## 2026-11-22

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | G2: đồng bộ README và docs/g2 theo eval thật, tài khoản demo, video ngắn + user flow | ✅ Done | #69 → #74 |
| Huân | G3-15 ReplayDataSource đọc đề mù RCAEval | ✅ Done | #68 |
| Huân | MVP-23 commit file chia tập RCAEval | ✅ Done | #75, `eval/splits/rcaeval.json` |

**Tổng kết ngày:** split commit trước mọi tinh chỉnh trên Dev.

---

## 2026-11-23

| Member | Task | Status | Output |
|---|---|---|---|
| Huân | G3-16 baseline Track A (baro, baro-rcaeval, mmbaro) trên Train / Dev | ✅ Done | #76 |
| Huân | G3-17 code chạy agent trên split + McNemar | ✅ Done | #77, #78 |
| Hoàng | G3-13 backend lưu incident / proposal / audit vào Postgres | ✅ Done | #79 |

**Tổng kết ngày:** có số baseline Train / Dev; backend dùng DB.

---

## 2026-11-24

| Member | Task | Status | Output |
|---|---|---|---|
| Huân | G3-17 agent trên 30 case Dev | ✅ Done | #80, 29/30 hợp lệ, AC@1 service 0.967 |
| Hiếu | G3-13 CD tự chạy migration DB (init container) | ✅ Done | #82, #83 |

**Tổng kết ngày:** đạt điều kiện CP1 về Dev (≥ 24/30 hợp lệ); deploy develop xanh trở lại.

---

## 2026-11-25

| Member | Task | Status | Output |
|---|---|---|---|
| Huân | G3-04 runner chờ về nền, tách chặng phát hiện, `env_resets` | ✅ Done | #81 |
| Huân | G3-06 kết quả bench b1 vào repo (dữ liệu, findings, report) | ✅ Done | #84 |
| Hiếu | G3-25 hủy LiteLLM, gọi thẳng OpenAI API | ✅ Done | quyết định trên ClickUp |
| Nhóm | Hoãn đợt b2 + quiet 8 giờ | 🔄 Hoãn | JOURNAL 25/11 |

**Tổng kết ngày:** dữ liệu b1 có trong repo, chấm lại được.

---

## 2026-11-26

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G4-06 kho tri thức RAG (pgvector, ingest runbook) | ✅ Done | #88 |
| Hiếu | G4-07 thẻ sự cố Train; G4-08 RAG + citation trong investigator | ✅ Done | #89, #90 |
| Hiếu | G4-09 chống rò rỉ đề đánh giá vào RAG (S47–S51) | ✅ Done | #92 |
| Hiếu | G4-10 memory lý do reject; G4-14 API kho tri thức + thu hồi lý do reject | ✅ Done | #95, #99 |
| Hiếu | G4-17 fix merge #94 làm mất code G4-10; G4-16 delete pod + chặn target nguy hiểm | ✅ Done | #103, #104 |
| Huân | G3-06 chấm lại b1 sau G3-04; G3-07 tỉ lệ lỗi theo cạnh có so nền | ✅ Done | #85, #86 |
| Hoàng | G3-20 WebSocket đẩy incident realtime | ✅ Done | #87 |
| Hoàng | G4-02 agent ReAct có giới hạn; quyết định giữ investigator single | ✅ Done | #94 |
| Duyên | G3-28 → G3-32 frontend: app shell + cài đặt, chat với agent, quy trình xử lý sự cố, dashboard / incident / audit, realtime | ✅ Done | #96, #97, #100, #101, #102 |

**Tổng kết ngày:** RAG + memory (F9) và realtime (F3) lên k3s; Dev 30/30 hợp lệ, service + fault 0.433.

---

## 2026-11-27

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | G3-21 checklist CP1, JOURNAL / WORKLOG, khung `eval/results/report.md` | 🔄 WIP | `docs/cp1_checklist.md` |
| Nhóm | Buổi chốt CP1 | 🔄 WIP | |
| Hiếu | G4-18 `/version` phản ánh đúng bản đang chạy (commit, ngày commit, testing / production) + phiên bản frontend | 🔄 WIP | `feat/G4-18` |
| Hiếu | G4-20 app profile thay kiến thức Online Boutique cứng trong code/prompt + allowlist namespace từ config | 🔄 WIP | `feat/G4-20` |

<!-- Format: copy block trên cho mỗi ngày làm việc -->
