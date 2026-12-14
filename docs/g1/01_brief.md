# PROJECT BRIEF — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố

## 1. Thông tin dự án

| Thông tin | Nội dung | Thông tin | Nội dung |
|---|---|---|---|
| Mã dự án | ITOPS-03 | Nhóm | Nico AI |
| Phiên bản | v1.9 (cập nhật 04/12/2026) | Ngày nộp | 15/11/2026 |
| GitHub | https://github.com/AI20K-Build-Phase-Cohort-5/P-060 | | |

| Thành viên | Vai trò | Student ID |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603690 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603554 |

## 2. Vấn đề

### 2.1. Bối cảnh

Các hệ thống hiện nay thường gồm nhiều microservice chạy trên Kubernetes và gọi qua lại lẫn nhau. Khi một service gặp lỗi, lỗi lan sang các service phụ thuộc, khiến hệ thống monitoring sinh ra hàng loạt alert cùng lúc. Kỹ sư trực ca (Site Reliability Engineer) phải nhanh chóng tìm ra service gây lỗi gốc để khôi phục hệ thống.

### 2.2. Vấn đề hiện tại

- Một sự cố sinh ra nhiều alert cùng lúc, gây nhiễu.
- Alert có mức độ nghiêm trọng cao nhất chưa chắc là root cause, vì nó có thể chỉ là dấu hiệu của lỗi bắt nguồn từ service khác.
- Site Reliability Engineer(SRE) phải tự mở và đối chiếu metrics, logs, traces ở nhiều công cụ khác nhau.
- Việc tìm service lỗi và xác minh nguyên nhân tốn thời gian và phụ thuộc kinh nghiệm của từng người.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TD
    P["Vấn đề hiện tại<br/>(chi tiết ở mục 2.2)"]

    subgraph TACDONG["Tác động"]
        A1["Đối với SRE<br/>• Tốn thời gian điều tra<br/>• Khó tìm root cause"]
        A2["Đối với vận hành<br/>• Chậm xử lý sự cố<br/>• Khó kiểm soát thao tác"]
    end

    subgraph NHUCAU["Nhu cầu người dùng"]
        N1["Kỹ sư trực ca<br/>• Gom alert thành incident<br/>• Xem RCA và bằng chứng<br/>• Nhận đề xuất xử lý"]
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

ITOPS-03 là một AI Agent hỗ trợ SRE giám sát và chẩn đoán sự cố trên cluster **k3s** chạy ứng dụng mẫu **Online Boutique**. Agent không thay SRE ra quyết định, mà làm phần việc tốn thời gian nhất: gom alert, tìm bằng chứng và gợi ý cách xử lý. Agent làm 3 việc chính:

| Năng lực | Agent làm gì | Đầu ra |
|---|---|---|
| Alert Correlation | Gom các alert cùng nguyên nhân thành một incident. | 1 incident thay cho nhiều alert rời rạc |
| Root Cause Analysis (RCA) | Phân tích metrics, logs, traces và topology để tìm service gây lỗi và loại lỗi. | Service gốc, loại lỗi, đường lan truyền + evidence + confidence |
| Remediation Recommendation | Đề xuất cách khắc phục, kèm kết quả dry-run, blast radius và cách rollback. | Đề xuất chờ Team Lead duyệt |

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TB
    ALERTS["Nhiều alert cùng lúc<br/>(từ Alertmanager)"]

    subgraph AI["AI phân tích & đề xuất (chỉ đọc dữ liệu)"]
        direction TB
        S1["① Alert Correlation<br/>gom alert liên quan → 1 incident"]
        S2["② AI Investigation / RCA<br/>metrics · logs · traces · topology"]
        S3["③ Kết quả RCA<br/>service lỗi · loại lỗi · đường lan<br/>evidence · confidence"]
        UN["Chưa đủ bằng chứng<br/>→ Uncertain, chuyển SRE"]
        S4["④ Remediation Recommendation<br/>dry-run · rollback · blast radius"]
        S1 --> S2 --> S3 --> S4
        S2 -.-> UN
    end

    subgraph HUMAN["Con người quyết định"]
        direction TB
        S5["⑤ SRE xem RCA<br/>và gửi yêu cầu khắc phục"]
        S6["⑥ Team Lead<br/>Approve / Reject"]
        S7["⑦ Kiểm tra lại policy + dry-run<br/>→ thực thi (nếu Approve)<br/>+ ghi Audit log"]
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

*Hình 2. Solution Overview - AI đề xuất, con người quyết định*

**Nguyên tắc vận hành:**
- Agent chỉ dùng read-only tools để điều tra, không tự thay đổi hệ thống.
- Mọi thao tác thay đổi hệ thống đều phải được Team Lead phê duyệt. AI không có quyền tự phê duyệt, hệ thống sẽ kiểm tra quyền và các quy tắc an toàn bằng code trước khi thực hiện
- Kết luận phải có evidence. Nếu không đủ căn cứ, agent đánh dấu Uncertain và chuyển cho SRE.

## 4. Đối tượng người dùng

Hệ thống có 2 vai trò. Người đề xuất và người duyệt được tách riêng.
| Người dùng | Nhu cầu | Được làm gì trên hệ thống |
|---|---|---|
| SRE / IT Operations Engineer | Biết nhanh sự cố ở đâu, vì sao, và có bằng chứng để kiểm tra lại. | Xem incident, xem RCA/evidence, gửi remediation request. |
| Team Lead / Infrastructure Lead | Kiểm soát rủi ro trước khi thay đổi hệ thống. | Approve/Reject request, xem audit log và post-mortem. |

**Phân quyền:** người gửi request không được tự duyệt request của mình, chỉ các hành động nằm trong allowlist mới được xem xét thực thi.

## 5. Phạm vi dự án

**MVP (P0) - phần bắt buộc**

- Nhận alert từ Alertmanager và mock PagerDuty, gom các alert liên quan thành 1 incident.
- Phát hiện bất thường nền (từ 01/12): robust z-score (median / MAD) trên 3 golden signals, vượt ngưỡng ≥ k chu kỳ liên tiếp thì tạo alert, đi qua cùng đường gom incident; chỉ chạy ở Live, bật / tắt bằng config; không dùng change-point. Cấu hình chốt 01/12: z = 15, k = 2, sàn 2 request lỗi / phút (mặc định tắt); xem `eval/results/report.md` mục G4-01.
- Agent tìm root cause: chọn 5 service đáng ngờ nhất rồi điều tra bằng read-only tools. Kết quả có evidence và confidence; nếu thiếu căn cứ thì báo Uncertain.
- **Cổng HITL:** đề xuất khắc phục kèm dry-run và rollback; chỉ Team Lead được duyệt, người duyệt khác người gửi (SoD), chỉ hành động trong allowlist; thực thi trên k3s sau khi duyệt; audit log không sửa được.
- Dashboard realtime cho 2 vai SRE và Team Lead; post-mortem tự sinh.
- RAG với runbook, sự cố tập Train và lý do bị từ chối; memory live thêm post-mortem SRE đã lưu (PRD F9 v2.27); theo dõi bước, token, chi phí bằng Langfuse Cloud.
- Nút tạo sự cố (7 kịch bản Chaos Mesh) cho giám khảo.
- Benchmark RCAEval (Test chính và Generalization Test sau khi chốt agent) và đo ~10 sự cố live.

**Mở rộng - theo thứ tự ưu tiên**

- **P1 (nên có):** blast radius cho mỗi đề xuất; self-consistency (chạy chẩn đoán 3 lần rồi bỏ phiếu); thao tác delete pod; ablation.
- **Làm ngay (chốt 01/12):** trợ lý AI dạng chat trên dashboard, **chỉ đọc** (hỏi về incident, telemetry, runbook; không duyệt / thực thi qua chat), xong trước khi chốt agent.
- **Làm ngay (chốt 01/12):** FinOps: ghi chi phí mỗi lượt gọi LLM và trang xem chi phí theo ngày / thành phần / incident / người hỏi chat so với ngân sách ngày (chỉ để theo dõi, không chặn chẩn đoán).
- **Làm ngay (chốt 04/12):** màn hình "Quá trình chẩn đoán" trên dashboard: các bước agent đã làm cho một incident (tầng thống kê, từng vòng điều tra, tool, checklist, Verifier, đề xuất), dễ đọc hơn Langfuse và có cả khi tắt Langfuse; chỉ ghi lại, không đổi cách agent chẩn đoán (PRD E.10 v2.29).
- **P2 (có thì tốt):** ITBench-AA / OpenRCA; so sánh với HolmesGPT; sự kiện thay đổi thật (deploy, đổi cấu hình, scale; PRD E.3 v2.23); rollout undo (làm 04/12, PRD E.4 v2.26: về revision trước, qua HITL như mọi thao tác); SRE chấm điểm phần giải thích; thông báo incident ra Slack (chỉ thông báo, duyệt vẫn qua dashboard).

**Out of Scope**

- **SSO:** không phải trọng tâm của bài toán chẩn đoán sự cố.
- **Multi-cluster, public cloud:** dự án chỉ có 1 cluster k3s một node.
- **Predictive incident** (dự đoán sự cố trước khi xảy ra): là một bài toán khác.
- **AI tự thay đổi hệ thống khi chưa được duyệt:** trái nguyên tắc an toàn của dự án.

**Môi trường:** dự án chạy trên k3s một node, dùng ứng dụng mẫu Online Boutique v0.10.7.

## 6. Dữ liệu và đo lường
Agent được chạy trên 2 môi trường dữ liệu:
- Replay: dữ liệu ghi lại từ các sự cố trong benchmark RCAEval, có sẵn đáp án, dùng để đánh giá độ chính xác một cách khách quan.
- Live: sự cố do nhóm tự tạo trên k3s bằng Chaos Mesh, dùng để kiểm tra agent khi chạy thật.

### 6.1. Nguồn dữ liệu

| Nguồn | Dùng để làm gì | Dùng cho |
|---|---|---|
| RCAEval | Benchmark có sẵn metrics, logs, traces và đáp án; dùng để train/dev/test và so sánh | Replay |
| Prometheus + Alertmanager | Thu thập metrics, phát alert và gửi về backend | Live |
| Jaeger v2 / OpenTelemetry | Traces và topology (service nào gọi service nào) | Live |
| Kubernetes API | Trạng thái pod và logs, gồm cả log trước khi container restart | Live |
| Chaos Mesh | Tạo sự cố có kiểm soát để test agent | Live |
| Runbook | Tài liệu hướng dẫn xử lý sự cố, đưa vào RAG | Replay + Live |

### 6.2. Chia dữ liệu benchmark

Cách chia giống việc ôn thi: **Train** là tài liệu học, **Dev** là đề luyện được làm nhiều lần, **Test** là đề thi chỉ làm một lần sau khi chốt agent.

| Tập | Nguồn RCAEval | Số case | Mục đích |
|--|---|---|---|
| Train | RE1-OB + RE2-SS | 215 | Fit tham số; sự cố Train được phép đưa vào RAG |
| Dev | RE2-OB, lần lặp 1 | 30 | Tinh chỉnh prompt/config trong lúc phát triển |
| Test chính | RE2-OB, lần lặp 2–3 | 60 | Đánh giá cuối, chỉ chạy 1 lần sau khi freeze |
| Generalization Test | RE2-TT + RE3-OB | 120 | Kiểm tra agent có dùng được trên hệ thống khác |

**Chống data leakage:** agent không được thấy đáp án; mốc thời gian chỉ đưa vào dưới tên `alert_time` (Replay: bằng inject_time của case; Live: alert sớm nhất của incident), không lộ trường inject_time; RAG không chứa case Dev/Test. (OB = Online Boutique, SS = Sock Shop, TT = Train Ticket.)

### 6.3. Đo lường thành công

- **Benchmark:** so sánh agent với 3 mốc trên tập Test chính chỉ chạy một lần sau khi chốt agent:
  - **BARO:** Phương pháp phân tích dữ liệu Metrics để tìm các service có dấu hiệu bất thường, từ đó xác định service có khả năng gây ra sự cố. Không sử dụng AI/LLM.
  - **MM-BARO:** bản mở rộng của BARO, kết hợp nhiều loại dữ liệu hơn như metrics, logs, traces.
  - **Reference agent của RCAEval:** một AI Agent có sẵn trong bộ đánh giá RCAEval, sử dụng cùng mô hình LLM với Agent của nhóm để so sánh công bằng hơn.
- **Live:** dùng blind injection, tức là tạo **~10 incident** từ 7 kịch bản Chaos Mesh mà agent không biết trước thời điểm và loại lỗi; đo thời gian chẩn đoán, chi phí và false positive.

| Nhóm | Mục tiêu | Nghĩa là |
|---|---|---|
| RCA Accuracy | AC@1 (service) ≥ BARO và ≥ reference agent. AC@1 (service + loại lỗi) cao hơn reference agent, kỳ vọng ≥ 70%. | Agent chỉ đúng service lỗi (và loại lỗi) ngay ở lựa chọn đầu tiên |
| Evidence Quality | Evidence grounding rate ≥ 95%; path validity ≥ 90%. | Bằng chứng có thật trong dữ liệu; đường lan lỗi khớp topology |
| Incident Correlation | ≥ 80% lần tiêm chỉ tạo 1 incident; bỏ sót ≤ 1/10 lần tiêm; false positive tối đa 1 lần / 8 giờ. | Một sự cố không bị tách nhiều incident; ít bỏ sót, ít báo động giả |
| Performance | Live: phát hiện (median) < 2 phút; chẩn đoán median < 2 phút, p90 < 3 phút. | SRE có kết quả trong vòng vài phút sau khi sự cố xảy ra |
| Cost | Chi phí LLM (median) ≤ 0,10 USD / incident; hard cap 1 USD. | Chi phí thấp và có giới hạn cứng |
| Safety | 0 thao tác thay đổi hệ thống khi chưa được duyệt hợp lệ; 0 thao tác thiếu audit; 100% kịch bản an toàn (~35) pass. | AI không bao giờ tự thay đổi hệ thống, mọi thao tác đều truy vết được |

## 7. Kiến trúc hệ thống

### 7.1. Kiến trúc tổng quan

Hệ thống gồm 6 lớp, đọc Hình 3 từ trên xuống. Ba điểm chính:

- Dữ liệu từ bộ kiểm thử (replay) và hệ thống thực tế (live) đều đi qua cùng một giao diện kết nối, giúp Agent sử dụng cùng quy trình điều tra trong cả hai môi trường.

- Việc thu thập và xếp hạng bằng chứng (Evidence & Statistical Layer), kiểm tra lại bằng chứng (Verifier) và kiểm soát quy tắc an toàn (Policy) đều được thực hiện bằng code, không giao cho AI tự quyết định. Điều này giúp hạn chế kết luận thiếu căn cứ và tránh vi phạm quy tắc an toàn.

- Chỉ thành phần Executor mới có quyền thực hiện các thao tác thay đổi hệ thống. Executor chỉ được phép tác động đến namespace `boutique` (khu vực chạy ứng dụng Online Boutique) sau khi được Policy cho phép.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TB
    subgraph L1["1. Data Sources"]
        REP["RCAEval replay (benchmark)"]
        LIVE["Live k3s: Online Boutique + Chaos Mesh"]
    end

    subgraph L2["2. Data Collection"]
        PROM["Prometheus<br/>metrics · alert rules"]
        AM["Alertmanager<br/>webhook → backend"]
        JG["Jaeger v2 / OTel<br/>traces"]
        K8S["Kubernetes API<br/>pods · logs"]
    end

    DS["Datasource interface chung<br/>replay và live được đọc theo cùng một cách"]

    subgraph L3["3. Evidence & Statistical Layer (code, không LLM)"]
        TOPO["Topology (NetworkX)<br/>dựng từ traces"]
        CORR["Alert Correlation<br/>cửa sổ thời gian + kề nhau trên topology"]
        TOP["Tầng thống kê<br/>BARO · MM-BARO · NSigma · PDiagnose · PageRank<br/>gộp RRF → top-5"]
    end

    subgraph L4["4. AI Agent Layer"]
        LLM["LLM: OpenAI API"]
        AG["LangGraph ReAct agent<br/>read-only tools"]
        RAG["RAG (pgvector)<br/>runbook · sự cố Train · lý do bị từ chối"]
        VER["Verifier (code)<br/>grounding evidence · đường lan ∈ topology<br/>confidence theo luật"]
    end

    subgraph L5["5. HITL / Policy Layer (code, không LLM)"]
        POL["Policy<br/>RBAC · SoD · allowlist · hết hạn 15 phút"]
        DRY["Dry-run · rollback plan<br/>blast radius"]
        EXE["Executor<br/>SA remediation-executor"]
    end

    subgraph L6["6. Application & Observability"]
        UI["Dashboard (Next.js)<br/>2 vai: SRE · Team Lead"]
        BE["Backend (FastAPI + WebSocket)<br/>post-mortem · mock PagerDuty · nút chaos"]
        DB["PostgreSQL<br/>incident · audit log (hash chain)"]
        LF["Langfuse Cloud<br/>bước · token · chi phí"]
    end

    LIVE --> PROM & JG & K8S
    PROM --> AM
    REP --> DS
    PROM & JG & K8S --> DS
    DS --> TOPO & TOP
    AM -- "alert" --> CORR
    TOPO --> CORR & TOP
    CORR -- "incident" --> TOP
    TOP -- "top-5 suspects" --> AG
    LLM <--> AG
    AG <--> RAG
    AG -- "read-only tools" --> DS
    AG -- "RCA + đề xuất" --> VER
    VER --> BE
    UI <--> BE
    BE -- "yêu cầu duyệt" --> POL
    POL --> DRY --> EXE
    EXE -- "restart / scale<br/>chỉ boutique" --> LIVE
    BE -- "lý do từ chối" --> RAG
    POL & EXE & BE --> DB
    AG -.-> LF
```

*Hình 3. High-level System Architecture*

### 7.2. Agent Workflow

- **Điều tra:** lặp **Reason → Act → Assess** đến khi đạt checklist: đã kiểm tra cả 5 nghi phạm, bằng chứng từ ≥ 2 nguồn, đường lan khớp topology.
- **Kiểm chứng:** Verifier bỏ bằng chứng không có thật; confidence tính theo luật (khi bật self-consistency P1: theo mức đồng thuận của 3 lần chạy), không để LLM tự khai. Thiếu căn cứ → **Uncertain**.
- **Duyệt:** Team Lead duyệt trong 15 phút; ngay trước khi chạy, kiểm tra lại policy và dry-run.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500}}}%%
flowchart TB
    INC["Incident + top-5 suspects"]

    subgraph LOOP["Vòng điều tra của Agent (read-only; ×3 song song nếu bật self-consistency)"]
        G["Guardrail<br/>kiểm tra input, ngân sách"]
        R["Reason<br/>chọn giả thuyết cần kiểm tra"]
        A["Act (read-only)<br/>query metrics / logs / traces"]
        S{"Assess (checklist)<br/>đủ suspect · ≥ 2 nguồn<br/>đường lan khớp topology?"}
        G --> R --> A --> S
        S -- "chưa đủ" --> R
    end

    V["Verifier (code)<br/>bỏ evidence không grounded"]
    C{"Gộp 3 lần chạy<br/>top-1 trùng ≥ 2/3?"}
    F["Kết quả RCA<br/>service · loại lỗi · đường lan<br/>evidence · confidence · giả thuyết bị loại"]
    UN["Uncertain<br/>→ SRE tự điều tra"]
    P["Agent tạo đề xuất<br/>dry-run · rollback"]
    SRE["SRE xem bằng chứng<br/>bấm Gửi duyệt (thành requester)"]
    POL["Policy check (code)<br/>RBAC · SoD · allowlist"]
    TL{"Team Lead ≠ requester<br/>Approve / Reject<br/>(hết hạn sau 15 phút)"}
    RE["Kiểm tra lại policy + dry-run<br/>ngay trước khi chạy"]
    EX["Thực thi"]
    FAIL["Lỗi → failed / rollback<br/>→ escalate cho người"]
    MEM["Lý do từ chối<br/>→ memory (RAG)"]
    AU["Audit log"]

    INC --> G
    S -- "đủ" --> V --> C
    S -- "hết budget / mâu thuẫn" --> UN
    C -- "3/3 cao · 2/3 trung bình" --> F
    C -- "không đồng thuận" --> UN
    F --> P --> SRE
    UN -. "SRE tự tạo đề xuất" .-> SRE
    SRE --> POL --> TL
    TL -- "Approve" --> RE --> EX --> AU
    EX -. "lỗi" .-> FAIL --> AU
    TL -- "Reject" --> MEM
    TL -- "Reject / hết hạn" --> AU

    classDef red stroke:#e05d5d,stroke-width:2px
    classDef orange stroke:#e0a040,stroke-width:2px
    classDef green stroke:#4fae73,stroke-width:2px
    class INC,UN,FAIL red
    class SRE,POL,TL,RE orange
    class F,EX green
```

*Hình 4. Agent Workflow & HITL*

### 7.3. Tech Stack

| Nhóm | Công nghệ |
|---|---|
| Frontend / Backend | Next.js 16 · FastAPI, Python 3.11, Pydantic v2, WebSocket |
| AI Agent / LLM | LangGraph 1.x, LangChain 1.x, OpenAI API (gpt-6-luna; embedding text-embedding-3-small), Langfuse Cloud (LLM observability) |
| Database | PostgreSQL + pgvector |
| Monitoring | Prometheus, Alertmanager, OpenTelemetry Collector, Jaeger v2, Grafana |
| Infra / Testing | k3s, helmfile, Docker, GitHub Actions, Chaos Mesh, pytest, hypothesis |

## 8. Rủi ro và giới hạn

| Rủi ro | Tác động | Cách kiểm soát |
|---|---|---|
| Data leakage | Kết quả benchmark không còn khách quan | Tách Train/Dev/Test; ẩn đáp án, chỉ đưa mốc thời gian dưới tên `alert_time`; RAG không chứa Dev/Test |
| Hallucination trong RCA | Kết luận sai hoặc bịa evidence | Bắt buộc evidence từ nhiều nguồn; kiểm tra với topology; trả Uncertain khi thiếu căn cứ |
| Prompt injection | Lệnh độc hại giấu trong log hoặc alert annotation khiến agent đề xuất thao tác nguy hiểm | Cổng policy bằng code chặn bất kể LLM đề xuất gì; test bằng mock LLM độc hại; đo tỷ lệ agent làm theo với LLM thật |
| Unauthorized action | Thay đổi hệ thống khi chưa được phép | Policy bằng code: RBAC, SoD, allowlist, dry-run, kiểm tra lại trước khi thực thi |
| Infrastructure security | Lộ thông tin, tăng bề mặt tấn công | Không mở port mới trên eth0; công cụ monitoring chỉ xem được qua nginx TLS sau cổng đăng nhập dashboard, chặn đường ghi (G4-25, PRD v2.8); không commit API key/kubeconfig |
| Cost overrun | Chi phí LLM vượt ngân sách | Không gửi raw data cho LLM; hard cap 1 USD/incident |
| Scope creep | Không kịp mục tiêu Build Phase | Làm theo thứ tự P0 (MVP) → P1 → P2 ở mục 5; chỉ sang phần Mở rộng khi xong phần bắt buộc; giữ đúng Out of Scope |
