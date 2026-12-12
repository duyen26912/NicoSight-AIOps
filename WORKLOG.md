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
| Duyên | G3-21 checklist CP1, JOURNAL / WORKLOG, khung `eval/results/report.md` | ✅ Done | #107, `docs/cp1_checklist.md` |
| Duyên | G4-15 trang Kho tri thức (`/memory`) + Việt hoá toàn bộ giao diện; chỉnh trang Tổng quan | ✅ Done | #109, #110, #111 |
| Hiếu | G4-14 `/knowledge/summary` thêm số thẻ sự cố Train theo bộ × loại lỗi | ✅ Done | #108 |
| Hiếu | G4-18 `/version` phản ánh đúng bản đang chạy (commit, ngày commit, testing / production) + phiên bản frontend | ✅ Done | #113 |
| Hiếu | G4-19 infra theo target (`render.py`, `targets/*.env`); G4-20 app profile thay kiến thức Online Boutique cứng | ✅ Done | #114, #116 |
| Hoàng | G4-02 so `single` vs `react` trên 30 case Dev: chọn `react` làm mặc định | ✅ Done | #115 |
| Nhóm | Buổi chốt CP1; phát hành `v1.0.0` | ✅ Done | tag `v1.0.0` |

**Tổng kết ngày:** CP1; agent ReAct thành mặc định; backend chạy được ngoài Online Boutique bằng app profile.

---

## 2026-11-28

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G4-21.1 → G4-21.3 dọn template: xoá file không dùng, `.env.example` chỉ còn biến thật, pipeline chẩn đoán chạy trên LangGraph | ✅ Done | #117, #118, #119 |
| Duyên | UI Tổng quan: căn hàng 3 và các card danh sách | ✅ Done | #120 |

**Tổng kết ngày:** `graph.py` / `state.py` thành pipeline chẩn đoán thật (topology → rank → investigate → verify → finalize).

---

## 2026-11-29

| Member | Task | Status | Output |
|---|---|---|---|
| Hoàng | G4-12 prompt `rca_react.md` v2: dấu hiệu phân biệt loại lỗi + `search_knowledge` | ✅ Done | #122 |
| Hiếu | G4-24 Grafana cho xem ẩn danh (deeplink từ evidence); G4-25 công cụ giám sát trên subdomain production sau đăng nhập | ✅ Done | #121, #125 |
| Duyên | Thiết kế lại trang đăng nhập NicoSight | ✅ Done | #124, #127 |
| Nhóm | Phát hành `v1.1.0` | ✅ Done | tag `v1.1.0` |

**Tổng kết ngày:** công cụ giám sát dùng chung đăng nhập dashboard trên production.

---

## 2026-11-30

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G5-01 đổi scope: thông báo Slack thành mở rộng E.7 (chỉ thông báo) | ✅ Done | #129 |
| Duyên | G4-13 nhóm nguồn tham khảo RAG theo loại; sidebar thu gọn | ✅ Done | #130, #132 |
| Hoàng | Sửa cuộn trang chi tiết incident; G4-23 deeplink công cụ giám sát sửa được trong Cài đặt | ✅ Done | #131, #133 |
| Duyên | Tổng quan: lời chào theo tài khoản | ✅ Done | #134 |

**Tổng kết ngày:** trích dẫn RAG hiện theo nhóm nguồn trên trang incident.

---

## 2026-12-01

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G5-03 contract post-mortem + `GET /audit?incident_id=` | ✅ Done | #137 |
| Hiếu | G5-06, G5-07, G5-09 tool chỉ đọc cho Trợ lý AI (incident, alert, post-mortem, PromQL, log có che dữ liệu thẻ) | ✅ Done | #138 → #142 |
| Hiếu | G5-02 sổ chi phí LLM `llm_usage` (migration 007) | ✅ Done | #143 |
| Huân | G4-11 phân tích loại lỗi trên Dev; G4-01 anomaly robust z-score | ✅ Done | #145, #146 |
| Duyên | Trạng thái cập nhật dùng chung mọi trang; Nhật ký audit gọn lại | ✅ Done | #135, #136 |

**Tổng kết ngày:** nền cho Trợ lý AI chỉ đọc và sổ chi phí LLM.

---

## 2026-12-02

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | G5-08 trang `/agent` chỉ đọc; G5-18 stream chat (parser SSE, trạng thái theo chặng, nút Dừng) | ✅ Done | #144, #153, #154, #155 |
| Duyên | G5-05 tab Post-mortem + Hoạt động; G5-20 khung `no_action`; thông báo trên chuông; lỗi đăng nhập | ✅ Done | #150, #156, #149, #148 |
| Hoàng | G5-04 lọc audit theo incident, ghi lượt xem đầu tiên | ✅ Done | #147 |
| Hiếu | G5-17 `POST /chat/stream` (SSE); G5-19 `rca.no_action` | ✅ Done | #151, #152 |
| Hiếu | G5-21 Incident Commander; G5-22 trang incident "thông tin ngay" (`/context`) | ✅ Done | #159, #161, #162 |
| Hiếu | G5-23, G5-24 đăng nhập nhanh demo (backend + frontend) | ✅ Done | #160, #164 |
| Huân | G4-22 eval Trợ lý AI chỉ đọc (24 case + 2 self-test, chạy offline trong CI) | ✅ Done | #166 |
| Hiếu | G5-25 Cloudflare Turnstile trên trang login production | ✅ Done | #165 |
| Nhóm | Phát hành `v2.0.0` (post-mortem F8), `v2.1.0` | ✅ Done | tag |

**Tổng kết ngày:** post-mortem (F8) và Trợ lý AI có stream; demo login cho pilot.

---

## 2026-12-03

| Member | Task | Status | Output |
|---|---|---|---|
| Hoàng | G5-01 thông báo incident ra Slack; G5-11 guardrail chat; G5-15 trần chi phí chat theo ngày | ✅ Done | #168, #169, #170 |
| Huân | G5-12 giới hạn session chat (`BoundedMemorySaver`) | ✅ Done | #172 |
| Hiếu | G5-26.1 → G5-26.3 sổ thay đổi Deployment, agent dùng làm bằng chứng, kịch bản deploy lỗi | ✅ Done | #173 → #178, #181 |
| Hiếu | Đợt live `bd1` (3 lần deploy lỗi): plan chốt trước + kết quả | ✅ Done | #179, #180 |
| Duyên | Dòng trạng thái bảo mật dùng chung ở Audit | ✅ Done | #157 |
| Nhóm | Phát hành `v2.2.0`; quiet `q1` 8 giờ, 0 incident | ✅ Done | tag, G5-13 |

**Tổng kết ngày:** agent thấy được "thay đổi gần đây" trên cụm; chat có guardrail và trần chi phí.

---

## 2026-12-04

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G5-13 quiet ghi kết quả dần; G5-26 ghi giới hạn nguồn dữ liệu thay đổi | ✅ Done | #182, #183 |
| Hiếu | G5-27 HITL `rollout_undo` + fix; đợt live `bd2` | ✅ Done | #184, #186, #187 |
| Hiếu | G5-29.1 post-mortem đã lưu thành memory; G5-30 sổ quá trình chẩn đoán `agent_steps` | ✅ Done | #185, #189 |
| Hiếu | G5-33 trang incident tiến trình 5 bước; G5-35 blast radius | ✅ Done | #192, #194, #195 |
| Hiếu | CI: runner OCI, build song song test, tách safety matrix, pin OpenTelemetry | ✅ Done | #196, #197, #198, #201 |
| Hiếu | G5-34 chat theo incident; G5-36 UI/UX; G5-38 lịch sử phiên bản; G5-29.2; G5-37 mức SEV0–SEV3 | ✅ Done | #200, #202 → #205 |
| Duyên | G5-10 trang Chi phí LLM; giao diện monochrome; G5-32 trang chào mừng | ✅ Done | #171, #188, #190 |
| Nhóm | Phát hành `v2.3.0`, `v2.4.0` | ✅ Done | tag |

**Tổng kết ngày:** khắc phục deploy lỗi bằng `rollout_undo` qua HITL; blast radius (P1) xong.

---

## 2026-12-05

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | G5-31 tab "Quá trình chẩn đoán"; G5-40 sidebar; G5-41, G5-44, G5-45 UI | ✅ Done | #208 → #210, #214, #215, #220 → #222 |
| Hiếu | G5-42 bắt đăng nhập khi đọc incident / alert; G5-22 ghim khung chat incident | ✅ Done | #211, #217 |
| Huân | G5-14 script Cost & Performance; G5-16 chặng 1 live dev Trợ lý AI 27 case | ✅ Done | #199, #216 |
| Hiếu | G5-44 reference agent RCAEval làm baseline AI; G5-45 trang Đánh giá; G5-46 Dev ×3 react vs single | ✅ Done | #224, #223, #225 |
| Nhóm | Phát hành `v2.5.0`, `v2.6.0`, `v2.7.0` | ✅ Done | #206, #212, #218 |

**Tổng kết ngày:** có baseline AI (reference agent) cùng bộ chấm; Track B 123/123.

---

## 2026-12-06

| Member | Task | Status | Output |
|---|---|---|---|
| Duyên | Gate 3: mục lục `docs/g3`, video giới thiệu; G6-06 báo cáo pilot 10 người + log đã ẩn danh | ✅ Done | #228, #237, #248, #251, #252, #254 |
| Hoàng | G6-03 kiểm chứng guardrails, an toàn, audit log | ✅ Done | #229 |
| Hiếu | G6-01 báo cáo production; G6-04 độ ổn định và phục hồi; G6-08 log pilot | ✅ Done | #231, #232, #246, #253 |
| Huân | G6-02 báo cáo Evaluation Metrics; G6-05 Cost & Performance | ✅ Done | #249, #250 |
| Hiếu | Thí nghiệm RAG × react, self-consistency, reasoning effort trên Dev (tiêu chí ghi trước) | ✅ Done | #230 |
| Duyên | G5-39 tour hướng dẫn lần đầu đăng nhập | ✅ Done | #234, #238 |
| Hiếu | G6-11 chat hiểu SEV; G6-14 runbook pod failure; G6-15 tách AI / SRE ở bước Đề xuất; G6-16 bucket latency | ✅ Done | #255 → #257, #259, #260 |
| Hoàng | G6-09, G6-10 review post-mortem (Team Lead đóng / trả lại / mở lại) | ✅ Done | #258, #261 |
| Nhóm | Pilot với người dùng thật trên production; phát hành `v2.8.0` → `v2.10.1` | ✅ Done | #226, #233, #241, #242, #244 |

**Tổng kết ngày:** đủ bộ tài liệu G3 (deploy, metrics, safety, reliability, cost, pilot).

---

## 2026-12-07

| Member | Task | Status | Output |
|---|---|---|---|
| Hoàng | G6-12, G6-13 lưu lịch sử chat trong Postgres, frontend đọc lại | ✅ Done | #264, #265, #266 |
| Hiếu | G6-17 luật ≥ 2 nguồn chỉ đếm quan sát thật, Verifier kiểm cả `ruled_out` | ✅ Done | #267 |
| Hiếu | Post-mortem không bắt buộc cho mọi incident (PRD v2.39) | ✅ Done | #270 |
| Nhóm | Phát hành `v2.11.0`, `v2.12.0` | ✅ Done | #262, #268 |

**Tổng kết ngày:** chốt các sửa agent cuối trước freeze.

---

## 2026-12-08

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | Trang Phê duyệt đọc thẳng kho đề xuất; trang incident chỉ hiện thao tác đúng vai trò | ✅ Done | #271, #272 |
| Hoàng | Tour giới thiệu cho incident, chi phí LLM, chaos | ✅ Done | #274 |
| Duyên | G6-18 đồng bộ cỡ nút, ô nhập, thẻ, bảng | ✅ Done | #275, #276, #277 |
| Hiếu | G6-19 app profile theo bộ dữ liệu khi replay TrainTicket; G6-21 gom alert đến trễ, **freeze agent `v2.14.0`** | ✅ Done | #278 → #281, #283 |
| Huân | G6-20 khai báo trước lượt Test chính + Generalization | ✅ Done | #284 |
| Nhóm | Phát hành `v2.13.0`, `v2.14.0` (freeze) | ✅ Done | #280 |

**Tổng kết ngày:** agent freeze `v2.14.0`; chạy Test 60 + Generalization 120 một lần qua đêm.

---

## 2026-12-09

| Member | Task | Status | Output |
|---|---|---|---|
| Huân | G6-20 kết quả Test chính + Generalization | ✅ Done | #285 |
| Huân | G6-22 đợt live `b2` (nhãn chốt trước); G6-24 Track B 127/127 + chat live chính thức | ✅ Done | #288, #289 |
| Hiếu | Slack dạng card; G6-27 hiện lại mục Đánh giá; G6-28 chuyển tài khoản demo | ✅ Done | #286, #287, #290 |
| Duyên | G7-01 tách mã bằng chứng chưa xác minh khỏi đoạn giải thích | ✅ Done | #291, #292 |
| Nhóm | Phát hành `v2.15.0` | ✅ Done | #293 |

**Tổng kết ngày:** Test: AC@1 service 0.967, service + loại lỗi 0.767; `b2` PASS 15/15 ngưỡng.

---

## 2026-12-10

| Member | Task | Status | Output |
|---|---|---|---|
| Huân | G6-23 quiet `q2` 8 giờ, 0 incident; G6-25 điền số vào `report.md`, trang Đánh giá | ✅ Done | #296, #297, #298 |
| Duyên | G7-02 câu trả lời Trợ lý AI dễ quét; G7-03 Xem demo giữ trạng thái; G7-04 đồng bộ số liệu giữa các trang | ✅ Done | #295, #300, #301, #299 |

**Tổng kết ngày:** báo cáo đánh giá CP2 đủ số chính thức.

---

## 2026-12-11

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G7-06 thử lại lời gọi OpenAI tối đa 5 lần (sau freeze, không đổi logic chẩn đoán) | ✅ Done | #306, #307 |
| Duyên | Nút la bàn mở lại tour; robot Trợ lý AI 3D; tour theo từng trang; trang Tài liệu 10 chương | ✅ Done | #302, #303, #308, #309, #310 |
| Hiếu | Pitch deck v2 (15 slide, số bản freeze) | ✅ Done | bản nháp ngoài repo, đưa vào `presentation/` 12/12 |
| Nhóm | CP2; phát hành `v2.16.0` lên production | ✅ Done | #304 |

**Tổng kết ngày:** production `v2.16.0`; deck và video sẵn cho Demo Day.

---

## 2026-12-12

| Member | Task | Status | Output |
|---|---|---|---|
| Hiếu | G6-26 rà hồ sơ nộp bài: pitch deck vào repo (HTML + PDF), kịch bản demo, tài liệu kiểm thử, cập nhật sơ đồ kiến trúc, README, WORKLOG | 🔄 WIP | `docs/G6-26-deliverables` |

---

<!-- Format: copy block trên cho mỗi ngày làm việc -->
