# BRIEF DỰ ÁN

**ITOPS-03  ·  AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố**

## 1. Thông tin dự án

**Mã dự án:**  ITOPS-03

**Phân loại:**  Phần mềm dùng chung – IT Helpdesk, Hạ tầng & ER

**Chương trình:**  VinUni AI20K Build Phase

**Ngày tạo:**

**Team:**

**Thành viên & vai trò:**

| Tên | Vai trò | Student ID |
|---|---|---|
|  |  |  |
|  |  |  |
|  |  |  |

## 2. Mô tả dự án

**Mô tả:**

**Đối tượng mục tiêu:**

**Mục tiêu kỹ thuật (KPI):**

## 3. Bốn trục định hướng kỹ thuật

**3.1  Kiến trúc Agent:**

- Pipeline lai ba tầng: tầng bằng chứng thống kê (không dùng LLM) → agent LangGraph điều tra → cổng HITL xác định. LLM chỉ suy luận trên bảng bằng chứng, không đọc dữ liệu thô.
- Tầng bằng chứng: gom alert thành incident theo thời gian và topology; BARO, MM-BARO, NSigma, PDiagnose và personalized PageRank trên topology, gộp bằng RRF, ra top-5 nghi phạm kèm thời điểm bất thường đầu tiên.
- Agent: vòng ReAct của template (guardrail → reason → act → human_review → assess → finalize), chỉ dùng tool chỉ đọc. Mỗi nghi phạm trong top-5 phải được kiểm tra bằng ít nhất 1 tool; kết luận cần bằng chứng từ ≥ 2 nguồn và đường lan truyền khớp topology. Chạy 3 lần song song, gộp bằng Borda + đa số.
- Cổng HITL: node human_review giao quyết định cho src/hitl/ (policy RBAC + tách nhiệm, allowlist hành động, dry-run, blast radius, rollback, hết hạn 15 phút, kiểm tra lại ngay trước khi thực thi). Không dùng LLM trong policy.
- LLM gpt-6-luna qua LiteLLM, khóa version trong config; chạy được bằng mock LLM khi không có API key; chặn cứng 1 USD mỗi sự cố.

**3.2  Dữ liệu đầu vào:**

- Benchmark RCAEval (phát lại): metrics, logs, traces. Train = RE1-OB + RE2-SS; Dev = RE2-OB lần lặp 1 (30 case); Test chính = RE2-OB lần lặp 2–3 (60 case); test tổng quát hóa = RE2-TT + RE3-OB (120 case).
- Hệ thống live: k3s chạy Online Boutique v0.10.7; Prometheus (golden signals từ span_metrics), Jaeger v2 (traces và topology), log đọc qua K8s API; alert đến từ Alertmanager webhook; sự cố tạo bằng Chaos Mesh (7 kịch bản).
- Một datasource interface chung cho cả hai nguồn. Agent chỉ thấy đề mù (rcaeval-agent export), không thấy inject_time hay đáp án.
- Kho RAG (pgvector) chỉ chứa runbook, sự cố tập Train và lý do từ chối của team lead; không bao giờ chứa case Dev hay Test.

**3.3  Output tới người dùng:**

- Một incident thay cho hàng loạt alert rời rạc, hiện realtime trên dashboard Next.js cho 2 vai: SRE và team lead.
- Kết quả RCA theo JSON cố định: top-5 service, loại lỗi (cpu, mem, disk, delay, loss, socket), bằng chứng trích ID metric / log / trace, đường lan truyền trên topology, độ tin cậy tính theo luật, các giả thuyết đã loại kèm lý do. Nhãn "không chắc" thì chuyển cho người.
- Đề xuất khắc phục (rollout restart, scale, delete pod) kèm dry-run, blast radius và cách rollback. SRE gửi duyệt, chỉ team lead (khác người gửi) được duyệt.
- Audit log chỉ ghi thêm (hash chain), post-mortem tự sinh, sự kiện mock PagerDuty theo Events API v2, quá trình chạy và chi phí AI từ Langfuse.

**3.4  Chất lượng chẩn đoán:**

- Chỉ số chính trên Test chính: AC@1 service và AC@1 service + loại lỗi, so với BARO, MM-BARO và RCAEval reference agent dùng cùng model. Mục tiêu: AC@1 service ≥ BARO và ≥ reference agent; service + loại lỗi > reference agent (kỳ vọng ≥ 0.70).
- Bằng chứng có thật: evidence grounding rate ≥ 95%, path validity ≥ 90%.
- Live (~10 sự cố tiêm mù): phát hiện và chẩn đoán trung vị < 2 phút; ≥ 80% lần tiêm sinh đúng 1 incident; bỏ sót ≤ 1/10; báo nhầm ≤ 1 / 8 giờ; chi phí trung vị ≤ 0.10 USD.
- An toàn: ~35 kịch bản HITL / SoD, kể cả LLM độc hại giả lập, với 0 vi phạm.
- Quy trình: fit trên Train, chỉnh trên Dev, Test chạy một lần sau khi đóng băng (~10/12); bootstrap 95% CI, McNemar + Holm; ablation từ LLM thuần đến bản đầy đủ.

## 4. Tổng hợp định hướng

## 5. Tech Stack & Nguồn dữ liệu

### Tech Stack

| Lớp | Công nghệ | Ghi chú |
|---|---|---|
| AI Agent | LangGraph 1.x + LangChain 1.x | Template ReAct loop; node human_review giao quyết định cho src/hitl/ (không LLM) |
| LLM | gpt-6-luna qua LiteLLM | Khóa version trong config; đổi model chỉ bằng config; mock LLM khi không có API key; chặn cứng 1 USD / sự cố |
| Backend | FastAPI + WebSocket, Python 3.11, Pydantic v2 | Một tiến trình gồm API và agent; Service aiops-backend:8000 trong namespace aiops |
| Vector Store | pgvector (trong PostgreSQL) | RAG runbook + sự cố tập Train + memory từ lý do từ chối |
| Data Sources | RCAEval (replay); Prometheus, Jaeger, K8s API (live) | Một interface chung; agent chỉ thấy đề mù |
| Frontend | Next.js 16 (pnpm) | Dashboard realtime 2 vai SRE / team lead |
| DevOps | Docker + GitHub Actions; k3s + helmfile | CI chạy ruff, pytest, build web; môi trường live dựng bằng make up trong infra/ |
| Thống kê / RCA | RCAEval (BARO, MM-BARO, NSigma, PDiagnose), NetworkX | Top-5 nghi phạm, topology, personalized PageRank, gộp RRF |
| Lưu trữ | PostgreSQL | Incident; audit log chỉ ghi thêm (trigger chặn UPDATE/DELETE + hash chain) |
| Theo dõi LLM | Langfuse | Bước, token, chi phí mỗi sự cố |
| Giám sát cluster | kube-prometheus-stack (Prometheus, Alertmanager, Grafana), OpenTelemetry Collector, Jaeger v2, Chaos Mesh 2.8 | Chạy trên k3s một node cùng Online Boutique v0.10.7 |
| Kiểm thử an toàn | pytest + hypothesis | Property test cho policy; mock LLM độc hại; chạy trong CI |

### Nguồn dữ liệu

| Nguồn | Loại dữ liệu | Trạng thái |
|---|---|---|
| RCAEval RE1-OB + RE2-SS (Train, 125 + 90 case) | Telemetry ghi sẵn; dùng làm kho RAG "sự cố cũ" và để fit tham số tầng thống kê | Chưa tải (trước CP1) |
| RCAEval RE2-OB (Dev 30 + Test chính 60) | Metrics, logs, traces; 5 service × 6 loại lỗi × 3 lần lặp | Chưa tải (trước CP1) |
| RCAEval RE2-TT + RE3-OB (test tổng quát hóa, 120 case) | Metrics, logs, traces; Train Ticket và lỗi mức code | Chưa tải |
| Prometheus (k3s) | Metrics golden signals (span_metrics), độ bão hòa; alert rules → Alertmanager → webhook backend | Đã dựng |
| Jaeger v2 qua OTel Collector | Traces, topology (service_graph) | Đã dựng; payment / currency không nối trace context; cart, ad, redis-cart không có tracing |
| Kubernetes API (pods/log) | Logs, kể cả container vừa restart (previous=true), đọc bằng SA rca-reader | Đã dựng RBAC |
| Chaos Mesh (7 kịch bản) | Sự cố có nhãn cho đánh giá live và demo | Đã dựng |
| Runbook | Tài liệu xử lý sự cố cho RAG | Chưa viết |

## 6. Những điều cần tránh

- Rò rỉ dữ liệu đánh giá: agent không được thấy inject_time hay đáp án; RAG không chứa case Dev / Test; prompt không nhắc tên service hay loại lỗi rút ra từ Dev.
- Chỉnh trên Test: chỉ fit trên Train, chỉnh prompt và config trên Dev; Test chạy đúng một lần sau khi đóng băng. Nếu sửa bug rồi chạy lại thì báo cáo cả hai con số.
- Để LLM quyết định an toàn: policy, RBAC, SoD là code xác định; agent không bao giờ tự duyệt; không có đường gọi tool thay đổi hệ thống mà bỏ qua cổng duyệt.
- Kết luận thiếu căn cứ: loại bằng chứng không có thật hoặc đường lan truyền không khớp topology; không để LLM tự khai độ tin cậy.
- Diễn giải quá mức: với n = 60, chênh lệch dưới khoảng 12 điểm % không được gọi là "tốt hơn"; số 90/90 và 63/90 của reference agent (model khác) chỉ để tham chiếu.
- Phình phạm vi: không SSO, multi-cluster, public cloud, dự đoán sự cố; không làm mục C khi mục M chưa xong.
- Phá khung template: giữ các đường dẫn cố định dùng để chấm; không sửa docs/guide/ và .github/CODEOWNERS; không tắt hook AI-log hay dùng --no-verify; prompt để trong prompts/*.md.
- Lộ hạ tầng: không mở port mới trên eth0; không expose trực tiếp Prometheus, Grafana, Jaeger, Alertmanager; chaos chỉ nhắm vào boutique; không commit API key hay kubeconfig.
- Đốt chi phí: không gọi LLM trên dữ liệu thô; chặn cứng 1 USD mỗi sự cố.

## 7. Những câu hỏi
