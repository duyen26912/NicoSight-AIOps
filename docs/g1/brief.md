# PROJECT BRIEF — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố

## 1. Thông tin dự án

| Thông tin | Nội dung | Thông tin | Nội dung |
|---|---|---|---|
| Mã dự án | ITOPS-03 | Nhóm | Nico AI |
| Phiên bản | v1.1 | Ngày nộp | 15/11/2026 |
| GitHub | https://github.com/AI20K-Build-Phase-Cohort-5/P-060 | | |

| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603554 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603690 |

## 2. Vấn đề

### 2.1. Bối cảnh

Các hệ thống hiện nay thường gồm nhiều microservice chạy trên Kubernetes và gọi qua lại lẫn nhau. Khi một service gặp lỗi, lỗi lan sang các service phụ thuộc, khiến hệ thống monitoring sinh ra hàng loạt alert cùng lúc. Người trực ca (SRE) phải nhanh chóng tìm ra service gây lỗi gốc để khôi phục hệ thống.

### 2.2. Vấn đề hiện tại

- Một sự cố sinh ra **nhiều alert** cùng lúc, gây nhiễu.
- Alert nổi bật nhất thường chỉ là **triệu chứng**, chưa chắc là root cause.
- SRE phải tự mở và đối chiếu **metrics, logs, traces** ở nhiều công cụ khác nhau.
- Việc tìm service lỗi và xác minh nguyên nhân **tốn thời gian và phụ thuộc kinh nghiệm** của từng người.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TD
    P["Vấn đề hiện tại<br/>(chi tiết ở mục 2.2)"]

    subgraph TACDONG["Tác động"]
        A1["Đối với SRE<br/>• Tốn thời gian điều tra<br/>• Khó tìm root cause"]
        A2["Đối với vận hành<br/>• Chậm xử lý sự cố<br/>• Khó kiểm soát thao tác"]
    end

    subgraph NHUCAU["Nhu cầu người dùng"]
        N1["SRE / Kỹ sư trực ca<br/>• Gom alert thành incident<br/>• Xem RCA và bằng chứng<br/>• Nhận đề xuất xử lý"]
        N2["Team Lead<br/>• Duyệt / từ chối thao tác<br/>• Kiểm tra phạm vi ảnh hưởng<br/>• Theo dõi audit log"]
    end

    V["Giá trị mong đợi<br/>Chẩn đoán nhanh hơn – Có bằng chứng<br/>Con người kiểm soát quyết định"]

    P --> A1
    P --> A2
    A1 --> N1
    A2 --> N2
    N1 --> V
    N2 --> V

    classDef red stroke:#e05d5d,stroke-width:2px
    classDef orange stroke:#e0a040,stroke-width:2px
    classDef blue stroke:#5b8def,stroke-width:2px
    classDef green stroke:#4fae73,stroke-width:2px
    class P red
    class A1,A2 orange
    class N1,N2 blue
    class V green
```

*Hình 1. Vấn đề, tác động và nhu cầu của người dùng*

## 3. Giải pháp đề xuất

ITOPS-03 là một AI Agent hỗ trợ SRE giám sát và chẩn đoán sự cố trên cluster **k3s** chạy ứng dụng mẫu **Online Boutique**. Agent **không thay SRE ra quyết định**, mà làm phần việc tốn thời gian nhất: gom alert, tìm bằng chứng và gợi ý cách xử lý. Agent làm 3 việc chính:

| Năng lực | Agent làm gì | Đầu ra |
|---|---|---|
| Alert Correlation | Gom các alert cùng nguyên nhân thành một incident. | 1 incident thay cho nhiều alert rời rạc |
| Root Cause Analysis (RCA) | Phân tích metrics, logs, traces và topology để tìm service gây lỗi và loại lỗi. | Kết luận RCA + evidence + confidence |
| Remediation Recommendation | Đề xuất cách khắc phục, kèm kết quả dry-run, blast radius và cách rollback. | Đề xuất chờ Team Lead duyệt |

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TB
    ALERTS["Nhiều alert cùng lúc<br/>(từ Alertmanager)"]

    subgraph AI["AI phân tích & đề xuất (chỉ đọc dữ liệu)"]
        direction TB
        S1["① Alert Correlation<br/>gom alert liên quan → 1 incident"]
        S2["② AI Investigation / RCA<br/>metrics · logs · traces · topology"]
        S3["③ Kết quả RCA<br/>service lỗi · evidence · confidence"]
        UN["Chưa đủ bằng chứng<br/>→ Uncertain, chuyển SRE"]
        S4["④ Remediation Recommendation<br/>dry-run · blast radius · rollback"]
        S1 --> S2 --> S3 --> S4
        S2 -.-> UN
    end

    subgraph HUMAN["Con người quyết định"]
        direction TB
        S5["⑤ SRE xem RCA<br/>và gửi yêu cầu khắc phục"]
        S6["⑥ Team Lead<br/>Approve / Reject"]
        S7["⑦ Thực thi (nếu Approve)<br/>+ ghi Audit log"]
        S5 --> S6 --> S7
    end

    ALERTS --> S1
    S4 --> S5

    classDef red stroke:#e05d5d,stroke-width:2px
    classDef orange stroke:#e0a040,stroke-width:2px
    classDef green stroke:#4fae73,stroke-width:2px
    class ALERTS,UN red
    class S5,S6 orange
    class S7 green
```

*Hình 2. Solution Overview — AI đề xuất, con người quyết định*

**Nguyên tắc vận hành:**

- Agent chỉ dùng **read-only tools** để điều tra, không tự thay đổi hệ thống.
- Mọi thay đổi phải được **Team Lead phê duyệt**. LLM không tự duyệt và không quyết định policy; policy được kiểm tra bằng code.
- Kết luận phải có **evidence**. Nếu không đủ căn cứ, agent đánh dấu **Uncertain** và chuyển cho SRE.

## 4. Đối tượng người dùng

Hệ thống có 2 vai trò. Người đề xuất và người duyệt được tách riêng.
| Người dùng | Nhu cầu | Được làm gì trên hệ thống |
|---|---|---|
| SRE / IT Operations Engineer | Biết nhanh sự cố ở đâu, vì sao, và có bằng chứng để kiểm tra lại. | Xem incident, xem RCA/evidence, gửi remediation request. |
| Team Lead / Infrastructure Lead | Kiểm soát rủi ro trước khi thay đổi hệ thống. | Approve/Reject request, xem audit log và post-mortem. |

**Phân quyền:** người gửi request **không được tự duyệt** request của mình, chỉ các hành động nằm trong **allowlist** mới được xem xét thực thi.

## 5. Phạm vi dự án


**MVP — phần bắt buộc**

- Nhận alert từ Alertmanager và gom các alert liên quan thành 1 incident.
- Agent tìm root cause trên dữ liệu RCAEval: chọn 5 service đáng ngờ nhất rồi điều tra bằng read-only tools.
- Kết quả có evidence và confidence; nếu thiếu căn cứ thì báo Uncertain.
- Dashboard cho SRE xem incident và kết quả RCA.

**Mở rộng — theo thứ tự ưu tiên**

1. Đề xuất cách khắc phục (có dry-run, blast radius, rollback) và luồng duyệt của Team Lead (SoD, allowlist, audit log).
2. Chạy trên môi trường live k3s với 7 kịch bản sự cố tạo bằng Chaos Mesh.
3. Chạy Test chính và Generalization Test sau khi chốt agent.
4. Bổ sung RAG với runbook và các sự cố cũ trong tập Train.
5. Theo dõi thời gian và chi phí LLM của từng incident bằng Langfuse.

**Out of Scope**

- **SSO:** không phải trọng tâm của bài toán chẩn đoán sự cố.
- **Multi-cluster, public cloud:** dự án chỉ có 1 cluster k3s một node.
- **Predictive incident** (dự đoán sự cố trước khi xảy ra): là một bài toán khác.
- **AI tự thay đổi hệ thống khi chưa được duyệt:** trái nguyên tắc an toàn của dự án.

**Môi trường:** k3s **một node**, Online Boutique **v0.10.7**. Một số service chưa có tracing hoặc chưa truyền trace context, nên dữ liệu traces live không đầy đủ ở mọi service; khi đó agent dựa thêm vào metrics và logs.

## 6. Dữ liệu và đo lường

Dự án dùng 2 loại dữ liệu. **Replay** là các sự cố có sẵn kèm đáp án trong benchmark RCAEval, dùng để chấm điểm agent một cách khách quan. **Live** là sự cố nhóm tự tạo trên k3s bằng Chaos Mesh, dùng để kiểm tra agent khi chạy thật.

### 6.1. Nguồn dữ liệu

| Nguồn | Dùng để làm gì | Trạng thái |
|---|---|---|
| RCAEval | Benchmark có sẵn metrics, logs, traces và đáp án; dùng để train/dev/test và so sánh | Tải theo kế hoạch |
| Prometheus + Alertmanager | Metrics (golden signals), alert rules; gửi alert về backend qua webhook | Đã dựng |
| Jaeger v2 / OpenTelemetry | Traces và topology (service nào gọi service nào) | Đã dựng, một số service chưa có trace |
| Kubernetes API | Trạng thái pod và logs, gồm cả log trước khi container restart | Đã dựng (RBAC rca-reader) |
| Chaos Mesh | Tạo sự cố có kiểm soát để test trên môi trường live | Đã dựng, 7 kịch bản |
| Runbook | Tài liệu hướng dẫn xử lý, đưa vào RAG | Chưa viết |

### 6.2. Chia dữ liệu benchmark

Cách chia giống việc ôn thi: **Train** là tài liệu học, **Dev** là đề luyện được làm nhiều lần, **Test** là đề thi chỉ làm **một lần** sau khi chốt agent.

| Tập | Nguồn RCAEval | Số case | Mục đích |
|---|---|---|---|
| Train | RE1-OB + RE2-SS | 215 | Fit tham số; sự cố Train được phép đưa vào RAG |
| Dev | RE2-OB, lần lặp 1 | 30 | Tinh chỉnh prompt/config trong lúc phát triển |
| Test chính | RE2-OB, lần lặp 2–3 | 60 | Đánh giá cuối, chỉ chạy 1 lần sau khi freeze |
| Generalization Test | RE2-TT + RE3-OB | 120 | Kiểm tra agent có dùng được trên hệ thống khác |

**Chống data leakage:** agent không được thấy inject_time hay đáp án; RAG không chứa case Dev/Test. (OB = Online Boutique, SS = Sock Shop, TT = Train Ticket.)

### 6.3. Đo lường thành công

Agent được so sánh với 2 mốc: **BARO** (một phương pháp RCA thống kê) và một **reference agent** dùng cùng LLM. Kết quả cuối lấy từ tập Test chính, chỉ chạy **một lần** sau khi chốt agent; trên môi trường live, nhóm đo thêm thời gian và chi phí qua 7 kịch bản Chaos Mesh.

| Nhóm | Mục tiêu | Nghĩa là |
|---|---|---|
| RCA Accuracy | AC@1 (service) ≥ BARO và ≥ reference agent. AC@1 (service + loại lỗi) cao hơn reference agent, kỳ vọng ≥ 70%. | Agent chỉ đúng service lỗi (và loại lỗi) ngay ở lựa chọn đầu tiên |
| Evidence Quality | Evidence grounding rate ≥ 95%; path validity ≥ 90%. | Bằng chứng có thật trong dữ liệu; đường lan lỗi khớp topology |
| Incident Correlation | ≥ 80% sự cố chỉ tạo 1 incident; false positive tối đa 1 lần / 8 giờ. | Một sự cố không bị tách nhiều incident; ít báo động giả |
| Performance | Thời gian chẩn đoán live (median) < 2 phút. | SRE có kết quả trong vòng 2 phút |
| Cost | Chi phí LLM (median) ≤ 0,10 USD / incident; hard cap 1 USD. | Chi phí thấp và có giới hạn cứng |
| Safety | 0 thao tác thay đổi hệ thống khi chưa được duyệt. | AI không bao giờ tự thay đổi hệ thống |

## 7. Kiến trúc hệ thống

### 7.1. Kiến trúc tổng quan

Hệ thống gồm 6 lớp, đọc Hình 3 từ trên xuống: **lấy dữ liệu → thu thập → lọc service nghi ngờ → agent điều tra → kiểm tra policy → hiển thị và lưu log**. Dữ liệu replay (RCAEval) và live (k3s) đi qua **cùng một datasource interface**, nhờ đó agent chạy giống nhau khi đánh giá benchmark và khi chạy thật.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TB
    subgraph L1["1. Data Sources"]
        REP["RCAEval replay (benchmark)"]
        LIVE["Live k3s: Online Boutique + Chaos Mesh"]
    end

    subgraph L2["2. Data Collection"]
        PROM["Prometheus<br/>metrics"]
        AM["Alertmanager<br/>nhận alert → webhook"]
        JG["Jaeger v2 / OTel<br/>traces · topology"]
        K8S["Kubernetes API<br/>pods · logs"]
    end

    DS["Datasource interface chung<br/>replay và live được đọc theo cùng một cách"]

    subgraph L3["3. Evidence & Statistical Layer"]
        CORR["Alert Correlation → incident"]
        TOP["Thống kê chọn top-5 suspects"]
    end

    subgraph L4["4. AI Agent Layer"]
        LLM["LLM qua LiteLLM"]
        AG["LangGraph ReAct agent<br/>read-only tools"]
        RAG["RAG (pgvector)<br/>runbook · sự cố Train"]
    end

    subgraph L5["5. HITL / Policy Layer"]
        POL["RBAC · SoD · allowlist · dry-run<br/>blast radius · rollback · thời hạn duyệt"]
    end

    subgraph L6["6. Application & Observability"]
        UI["Dashboard (Next.js)"]
        BE["Backend (FastAPI)"]
        DB["PostgreSQL · audit log"]
        LF["Langfuse · trace các bước của agent"]
    end

    LIVE --> PROM & JG & K8S
    PROM --> AM
    REP --> DS
    PROM & JG & K8S --> DS
    AM --> CORR
    CORR --> TOP
    DS --> TOP
    TOP --> AG
    LLM <--> AG
    AG <--> RAG
    AG -- "đề xuất khắc phục" --> POL
    POL --> BE
    UI <--> BE
    BE --> DB
    AG -.-> LF
```

*Hình 3. High-level System Architecture*

### 7.2. Agent Workflow

Khi có incident, agent lặp lại vòng **Reason → Act → Assess**: chọn giả thuyết, đọc dữ liệu để kiểm tra, rồi xét xem đã đủ bằng chứng chưa. Đủ thì trả kết quả RCA; hết lượt hoặc bằng chứng mâu thuẫn thì báo **Uncertain** cho SRE. Mọi đề xuất thay đổi đều phải qua **policy check** và **Team Lead duyệt** rồi mới được thực thi.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TB
    INC["Incident + top-5 suspects"]

    subgraph LOOP["Vòng điều tra của Agent (chỉ dùng read-only tools)"]
        G["Guardrail<br/>kiểm tra input, ngân sách"]
        R["Reason<br/>chọn giả thuyết cần kiểm tra"]
        A["Act (read-only)<br/>query metrics / logs / traces"]
        S{"Assess<br/>đủ bằng chứng chưa?"}
        G --> R --> A --> S
        S -- "chưa đủ" --> R
    end

    F["Finalize<br/>RCA · evidence · confidence · giả thuyết bị loại"]
    UN["Uncertain<br/>đánh dấu chưa chắc chắn → SRE xử lý"]
    SRE["SRE gửi remediation request"]
    POL["Policy check (code)<br/>RBAC · SoD · allowlist · dry-run"]
    TL{"Team Lead<br/>Approve / Reject"}
    EX["Thực thi + có rollback"]
    AU["Audit log"]

    INC --> G
    S -- "đủ" --> F
    S -- "hết budget / mâu thuẫn" --> UN
    F --> SRE --> POL --> TL
    TL -- "Approve" --> EX --> AU
    TL -- "Reject" --> AU

    classDef red stroke:#e05d5d,stroke-width:2px
    classDef orange stroke:#e0a040,stroke-width:2px
    classDef green stroke:#4fae73,stroke-width:2px
    class INC,UN red
    class SRE,POL,TL orange
    class F,EX green
```

*Hình 4. Agent Workflow & HITL*

### 7.3. Tech Stack

| Nhóm | Công nghệ |
|---|---|
| Frontend / Backend | Next.js 16 · FastAPI, Python 3.11, Pydantic v2, WebSocket |
| AI Agent / LLM | LangGraph 1.x, LangChain 1.x, LLM qua LiteLLM, Langfuse (LLM observability) |
| Database | PostgreSQL + pgvector |
| Monitoring | Prometheus, Alertmanager, OpenTelemetry Collector, Jaeger v2, Grafana |
| Infra / Testing | k3s, helmfile, Docker, GitHub Actions, Chaos Mesh, pytest, hypothesis |

## 8. Rủi ro và giới hạn

| Rủi ro | Tác động | Cách kiểm soát |
|---|---|---|
| Data leakage | Kết quả benchmark không còn khách quan | Tách Train/Dev/Test; ẩn inject_time và đáp án; RAG không chứa Dev/Test |
| Hallucination trong RCA | Kết luận sai hoặc bịa evidence | Bắt buộc evidence từ nhiều nguồn; kiểm tra với topology; trả Uncertain khi thiếu căn cứ |
| Unauthorized action | Thay đổi hệ thống khi chưa được phép | Policy bằng code: RBAC, SoD, allowlist, dry-run, kiểm tra lại trước khi thực thi |
| Infrastructure security | Lộ thông tin, tăng bề mặt tấn công | Không mở port mới trên eth0; không expose công cụ monitoring; không commit API key/kubeconfig |
| Cost overrun | Chi phí LLM vượt ngân sách | Không gửi raw data cho LLM; hard cap 1 USD/incident |
| Scope creep | Không kịp mục tiêu Build Phase | Làm xong MVP trước khi sang phần Mở rộng; giữ đúng Out of Scope ở mục 5 |
