# BRIEF DỰ ÁN

**ITOPS-03  ·  AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố**

Phần mềm dùng chung – IT Helpdesk, Hạ tầng & ERP  ·  VinUni AI20K Build Phase

## 1. Tổng quan dự án

**Mã dự án:**  ITOPS-03

**Tên dự án:**  AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố (Infra Monitoring Agent) · Phần mềm dùng chung – IT Helpdesk, Hạ tầng & ERP

**Chương trình:**  VinUni AI20K Build Phase

**Ngày tạo:**  13/11/2026

**Team:**  Nico AI

**Thành viên & vai trò:**

| Tên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603554 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603690 |

## 2. Mô tả dự án

**Mô tả:**

Khi hệ thống gặp sự cố, người trực ca thường nhận hàng chục alert cùng lúc và phải tự mở nhiều công cụ để tìm nguyên nhân. Dự án xây dựng một AI Agent hỗ trợ việc này trên cluster Kubernetes (k3s chạy ứng dụng mẫu Online Boutique). Agent làm 3 việc:

- Gom các alert cùng một nguyên nhân thành 1 incident.
- Tự điều tra trên metrics, logs, traces (chỉ đọc, không thay đổi hệ thống) để tìm root cause: service nào lỗi, lỗi loại gì, bằng chứng là gì.
- Đề xuất cách xử lý (restart, scale), kèm kết quả dry-run và cách rollback.

Agent không tự sửa hệ thống. Mọi thao tác thay đổi đều phải được team lead duyệt (HITL) và được ghi vào audit log.

Vì sao không để AI tự xử lý: các model mạnh nhất hiện nay chỉ tìm đúng root cause khoảng một nửa số trường hợp (ITBench-AA: cao nhất ~56%). Vì vậy AI đóng vai trợ lý điều tra, con người ra quyết định.

**Đối tượng mục tiêu:**

- **SRE / kỹ sư trực ca (IT Helpdesk):** xem incident, kiểm tra bằng chứng agent đưa ra, gửi đề xuất xử lý đi duyệt.
- **Team lead vận hành (Hạ tầng & ERP):** duyệt hoặc từ chối thao tác thay đổi hệ thống, xem audit log và post-mortem.

**Mục tiêu kỹ thuật (KPI):**

- **Chẩn đoán đúng:** trên 60 case test của benchmark RCAEval, tỷ lệ tìm đúng service gây lỗi (AC@1) phải bằng hoặc cao hơn BARO (phương pháp thống kê) và reference agent dùng cùng model. Tìm đúng cả service lẫn loại lỗi: cao hơn reference agent cùng model (kỳ vọng ≥ 70%).
- **Không bịa bằng chứng:** ≥ 95% bằng chứng agent trích dẫn phải có thật trong dữ liệu.
- **An toàn:** không có thao tác thay đổi hệ thống nào chạy khi chưa được duyệt; thao tác nào cũng có audit log.
- **Nhanh và rẻ** (đo trên 10 sự cố tạo thật trên k3s): có kết quả chẩn đoán trong khoảng 2 phút; chi phí LLM khoảng $0.10 / incident, tối đa $1.
- **Gom alert đúng:** ≥ 80% sự cố chỉ sinh ra 1 incident; false positive tối đa 1 lần / 8 giờ.

## 3. Bốn trục định hướng kỹ thuật

**3.1  Kiến trúc Agent:**

- Pipeline lai ba tầng: tầng bằng chứng thống kê (không dùng LLM) → agent LangGraph điều tra → cổng HITL xác định. LLM không tự đọc toàn bộ dữ liệu thô: bắt đầu từ bảng bằng chứng, rồi truy vấn có mục tiêu bằng tool chỉ đọc.
- Tầng bằng chứng: gom alert thành incident theo thời gian và topology; chọn phương pháp thống kê theo AC@5 từ các ứng viên BARO, MM-BARO, NSigma, PDiagnose và personalized PageRank trên topology, gộp bằng RRF (nhiều nhất 3 trọng số), ra top-5 nghi phạm kèm thời điểm bất thường đầu tiên.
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

Ý tưởng chính: AI điều tra, con người quyết định. Kết quả phải đo được trên benchmark công khai.

- **Kết hợp thống kê và LLM:** thuật toán thống kê (BARO và các phương pháp tương tự) chọn ra 5 service đáng nghi nhất. LLM kiểm tra từng service đó và giải thích. Cách này rẻ hơn và ít sai hơn so với để LLM tự đọc toàn bộ dữ liệu thô.
- **Kết luận phải có bằng chứng:** mỗi kết luận cần bằng chứng từ ít nhất 2 nguồn (metrics, logs, traces) và phải khớp với topology (sơ đồ service nào gọi service nào). Agent không chắc thì chuyển cho người, không đoán.
- **An toàn không dựa vào AI:** quyền duyệt được kiểm tra bằng code cố định: người đề xuất không được tự duyệt (SoD), chỉ cho phép một số thao tác, bắt buộc dry-run trước khi chạy. Nhóm test cả trường hợp AI cố tình đề xuất lệnh nguy hiểm.
- **Đánh giá công bằng:** dữ liệu RCAEval chia Train / Dev / Test. Nhóm chỉ chỉnh agent trên Dev; Test chạy đúng 1 lần ở cuối để số liệu không bị "đẹp giả". Kết quả so với BARO và reference agent.
- **Khác sản phẩm thương mại:** các công cụ như PagerDuty, Datadog không công bố độ chính xác. Dự án công bố số liệu trên benchmark công khai và có bộ test an toàn riêng.
- **Lịch 5 tuần:** CP1 ~27/11 (xong 80%) → chốt agent ~09/12 → chạy Test ~10/12 → CP2 ~11/12 (xong 100%) → bảo vệ ~17–18/12.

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
| Jaeger v2 qua OTel Collector | Traces, topology (service_graph) | Đã dựng; payment / currency không nối trace context; cart, ad, redis-cart, shipping không có tracing |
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
- Đốt chi phí: không đưa toàn bộ dữ liệu thô cho LLM; chặn cứng 1 USD mỗi sự cố.
