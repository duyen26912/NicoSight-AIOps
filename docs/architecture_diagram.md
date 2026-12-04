# Architecture Diagram — ITOPS-03 (bản MVP)

AI agent hỗ trợ SRE trực sự cố trên cụm k3s một node: gom alert thành incident, tìm root cause có bằng
chứng, đề xuất khắc phục; **mọi thao tác thay đổi hệ thống đi qua con người duyệt**. App mục tiêu để demo
là Online Boutique v0.10.7; agent chỉ đọc telemetry chuẩn (metrics, traces, trạng thái Kubernetes). Phần
riêng cho app chỉ là call graph công khai của Online Boutique (service nào gọi service nào), dùng để bổ
sung những lời gọi mà traces không ghi lại được vì vài service của app không gửi trace. Thiết kế đích: brief §7 và PRD §8.

Trang này vẽ **những gì code đang chạy**. Ký hiệu: khối / mũi tên nét liền = đã chạy; nét đứt = chưa có
(sau MVP); khối viền cam = trọng tâm. Chi tiết trạng thái ở [mục 5](#5-trạng-thái-theo-thành-phần).

## 0. Tổng quan

```mermaid
flowchart LR
    subgraph SRC[Nguồn dữ liệu]
        direction TB
        CHAOS["Chaos Mesh<br/>7 kịch bản"]
        APP["App mục tiêu trên k3s<br/>(demo: Online Boutique)"]
        OBS["Observability<br/>Prometheus · Jaeger · Alertmanager"]
        REPLAY["RCAEval replay<br/>blind export · benchmark"]:::todo
        CHAOS -->|tiêm lỗi| APP
        APP -->|traces · metrics| OBS
    end

    subgraph BE["aiops-backend · FastAPI + agent"]
        direction LR
        INC["Gom alert → incident<br/>thời gian + topology"]
        EVD["Evidence & Statistics<br/>topology · BARO → top-5<br/>code, không LLM"]
        AGENT["RCA Agent<br/>thu bằng chứng chỉ đọc<br/>1 lời gọi LLM · Verifier"]:::focus
        HITL["HITL / Policy<br/>RBAC · SoD · allowlist<br/>hạn 15 phút · dry-run"]:::focus
        EXEC["Executor<br/>restart · scale 1–3 · delete 1 pod<br/>rollback"]
        AUDIT[("Audit log<br/>hash chain")]
        INC --> EVD -->|top-5| AGENT -->|đề xuất draft| HITL -->|Team Lead đã duyệt| EXEC
        HITL -->|mọi hành động,<br/>kể cả bị chặn| AUDIT
    end

    UI["Dashboard Next.js<br/>SRE · Team Lead · Giám khảo"]
    LLM[["gpt-6-luna"]]
    LF[["Langfuse Cloud"]]
    PG[("PostgreSQL + pgvector<br/>incident · RAG")]:::todo

    OBS -->|alert webhook| INC
    OBS -->|PromQL · traces · K8s API, chỉ đọc| EVD
    REPLAY -.-> EVD
    AGENT -->|1 lời gọi / incident| LLM
    AGENT -->|trace · token · cost| LF
    AGENT -.->|RAG · memory| PG
    AGENT -->|incident · RCA| UI
    UI -->|gửi duyệt · duyệt / từ chối| HITL
    UI -->|tạo sự cố, qua backend| CHAOS
    EXEC -->|restart / scale| APP

    classDef focus fill:#fbe9e3,stroke:#bf4520,stroke-width:2px,color:#2d3142
    classDef todo stroke-dasharray:5 5
```

Chẩn đoán chỉ đọc; LLM không có tool, không giữ quyền và không quyết định confidence. Thay đổi duy nhất lên
cụm là restart / scale đã được Team Lead (khác người gửi) duyệt, cộng tiêm lỗi chaos có giới hạn.

## 1. Thành phần và triển khai

```mermaid
flowchart LR
    subgraph users[Người dùng]
        SRE([SRE])
        LEAD([Team Lead])
        JUDGE([Giám khảo])
    end

    subgraph host[k3s một node]
        NGINX["nginx của host<br/>một URL, TLS"]

        subgraph aiops[namespace aiops]
            WEB["aiops-web<br/>Next.js 16"]
            BE["aiops-backend<br/>FastAPI + agent"]
            PG[("PostgreSQL 16 + pgvector")]
        end

        subgraph mon[namespace monitoring]
            OTEL["OTel Collector<br/>span metrics · service graph"]
            PROM[Prometheus]
            AM[Alertmanager]
            JAEGER[Jaeger v2]
            GRAF[Grafana]
        end

        subgraph app["namespace boutique · app mục tiêu"]
            OB["Online Boutique v0.10.7<br/>(app demo)"]
        end

        CHAOS["Chaos Mesh<br/>chỉ nhắm boutique"]
        RUNNER[GitHub runner self-hosted]
    end

    LLM[["gpt-6-luna<br/>API tương thích OpenAI"]]
    LF[["Langfuse Cloud"]]
    GH[["GitHub Actions + GHCR"]]

    SRE & LEAD & JUDGE -->|HTTPS| NGINX --> WEB
    WEB -->|/api/*| BE
    OB -->|OTLP| OTEL
    OTEL --> JAEGER
    OTEL -->|metrics| PROM
    PROM --> AM -->|webhook, Bearer token| BE
    PROM --> GRAF
    BE -->|đọc: PromQL · Jaeger API · K8s API| PROM & JAEGER & OB
    BE -->|restart / scale đã duyệt| OB
    BE -->|tạo / xoá sự cố| CHAOS --> OB
    BE --> LLM
    BE --> LF
    BE -.->|G3-13| PG
    GH -->|image sha-commit| RUNNER -->|deploy aiops| aiops
```

- Chỉ dashboard ra ngoài qua nginx; Prometheus, Grafana, Jaeger chỉ mở qua mạng nội bộ (Tailscale).
- Incident, đề xuất hiện lưu trong bộ nhớ backend (`replicas: 1`), audit thêm file JSONL; PostgreSQL đã
  triển khai, backend chuyển sang dùng ở G3-13.
- CI/CD: `ci.yml` (ruff, pytest, build, smoke test, push GHCR) → `deploy.yml` trên runner self-hosted.
  Tên Secret, port, ServiceAccount deploy: `infra/README.md`.

<a id="luong-demo"></a>

## 2. Luồng demo: tạo sự cố → chẩn đoán → duyệt → khắc phục

```mermaid
sequenceDiagram
    autonumber
    actor J as Giám khảo / SRE
    actor L as Team Lead
    participant W as Dashboard
    participant B as aiops-backend
    participant C as Chaos Mesh
    participant A as App mục tiêu
    participant P as Prometheus / Alertmanager
    participant LLM as gpt-6-luna

    J->>W: Bấm "Tạo sự cố" (1 trong 7 kịch bản)
    W->>B: POST /api/v1/chaos
    B->>B: ghi nhãn sự cố trước khi tiêm, 1 sự cố / lúc, 1 lần / 5 phút / tài khoản
    B->>C: tạo object (chỉ boutique, tự xoá sau 10 phút)
    C->>A: tiêm lỗi (memory, CPU, độ trễ, mất gói, kill pod…)
    A-->>P: metrics, traces bất thường
    P->>B: webhook alert → khử trùng, gom theo thời gian + topology → 1 incident
    B->>B: incident mới → chẩn đoán nền: top-5 nghi phạm + thu bằng chứng chỉ đọc
    B->>LLM: 1 lời gọi: bằng chứng có ID → JSON kết luận
    LLM-->>B: root cause, loại lỗi, đường lan truyền, ID bằng chứng, gợi ý
    B->>B: Verifier bằng code → confidence hoặc Uncertain
    B-->>W: incident awaiting_approval + đề xuất draft (hoặc uncertain → giao SRE)
    J->>W: SRE xem bằng chứng, bấm "Gửi duyệt"
    W->>B: POST /proposals/{id}/submit (SRE thành requester)
    L->>W: Team Lead duyệt (hoặc từ chối kèm lý do)
    W->>B: POST /proposals/{id}/approve
    B->>B: policy bằng code: vai trò lead, lead ≠ requester, chưa quá 15 phút, allowlist
    B->>A: dry-run lại → restart / scale → theo dõi rollout
    B-->>W: executed / rolled_back / escalated, mọi bước ghi audit
```

## 3. Bên trong bước chẩn đoán (`src/agents/diagnose.py`)

```mermaid
flowchart TB
    IN["incident + alert đã gom<br/>cửa sổ 15 phút gần nhất"] --> TOPO
    TOPO["Topology: service nào gọi service nào<br/>dựng từ traces · evidence/topology.py<br/>+ lời gọi traces không thấy, lấy từ call graph công khai của app"]
    TOPO --> RANK["Top-5 nghi phạm<br/>evidence/ranking.py · BARO<br/>đích: + MM-BARO, NSigma, PDiagnose, PageRank, RRF"]
    RANK --> COLLECT["Thu bằng chứng, chỉ đọc, không LLM<br/>agents/collect.py<br/>golden signals · CPU / memory / restart · trạng thái pod<br/>log lỗi · trace · cạnh gọi lỗi · alert"]
    COLLECT --> LEDGER[("EvidenceLedger<br/>mỗi quan sát một ID: m-1, l-2, t-3")]
    LEDGER --> LLM["1 lời gọi gpt-6-luna<br/>agents/investigator.py · prompts/rca_mvp*.md<br/>ép JSON, sai schema thì sửa tối đa 1 lần"]
    LLM --> VERIFY{"Verifier bằng code<br/>evidence/grounding.py"}
    VERIFY -->|ID không có trong sổ| DROP[bỏ, ghi vào summary]
    VERIFY -->|"< 2 nguồn về service liên quan,<br/>path ngoài topology,<br/>vượt 1 USD hoặc quá giờ"| UNC["Uncertain → giao SRE<br/>không gợi ý khắc phục"]
    VERIFY -->|đạt| OK["confidence theo luật<br/>1 lần chạy: medium"]
    OK --> REC["gợi ý restart / scale 1–3 / delete pod<br/>chỉ giữ khi target là service có thật, không bị cấm"]
    REC --> OUT[RCAResult]
    UNC --> OUT
```

Mỗi lần chẩn đoán là một trace Langfuse (span topology, ranking, collect, LLM có token + cost, grounding).

## 4. Danh tính và an toàn

```mermaid
flowchart LR
    subgraph backend[aiops-backend · chạy bằng SA rca-reader]
        AG["agents/ + evidence/<br/>chẩn đoán"]
        HITL["hitl/policy · proposals"]
        EX[hitl/executor.py]
        CH[services/chaos.py]
    end
    RR[["rca-reader<br/>get/list/watch toàn cụm<br/>không đọc secret"]]
    RE[["remediation-executor<br/>patch deployments, deployments/scale<br/>chỉ boutique"]]
    CI[["chaos-injector<br/>create/delete CR Chaos Mesh<br/>chỉ boutique"]]
    AG --> RR
    HITL -->|chỉ sau khi Team Lead duyệt| EX --> RE
    CH --> CI
```

| Lớp | Cơ chế | Nằm ở |
|---|---|---|
| RBAC Kubernetes | 3 ServiceAccount, mỗi cái chỉ có đúng quyền của việc nó làm | `infra/manifests/rbac/rbac.yaml` |
| Tách danh tính trong code | Chỉ `hitl/executor.py` nạp kubeconfig remediation-executor, chỉ `services/chaos.py` nạp chaos-injector | `tests/test_sa_isolation.py` (kiểm AST) |
| HITL | SRE gửi duyệt, Team Lead ≠ requester duyệt trong 15 phút, backend chặn (không chỉ UI); agent chỉ tạo draft | `src/hitl/policy.py`, `src/hitl/proposals.py` |
| Allowlist | `rollout_restart`, `scale` 1–3 replica, `delete_pod` 1 pod (G4-16), `rollout_undo` về revision ngay trước (G5-27, JSON patch có `test` revision), chỉ namespace `boutique`; cấm mọi thao tác lên `loadgenerator`, scale / delete pod `redis-cart`; khai một chỗ ở `models/proposal.py`, kiểm ở schema, policy và lần nữa trong executor | `models/proposal.py`, `hitl/policy.py`, `hitl/executor.py` |
| Dry-run | Cùng patch gửi với `dryRun=All` lúc tạo đề xuất và ngay trước khi chạy | `hitl/dry_run.py`, `hitl/executor.py` |
| Rollback | Scale lỗi → về số replica cũ; restart / hoàn tác lỗi → escalate cho người | `hitl/rollback.py`, `hitl/executor.py` |
| Audit | Append-only, hash chain, ghi cả lần bị chặn; script kiểm chuỗi | `hitl/audit.py`, `scripts/verify_audit_chain.py` |
| Chaos | 7 manifest cố định chỉ nhắm `boutique`, 1 sự cố / lúc, 1 lần / 5 phút / tài khoản, tự xoá 10 phút, reset chỉ lead | `services/chaos.py` |
| Webhook | Alertmanager phải gửi Bearer token | `api/alerts.py` |
| Không LLM ở cổng quyết định | `hitl/` và `evidence/` không import LLM | `tests/test_import_rules.py` |
| Kịch bản an toàn | 46 kịch bản (sai vai trò, tự duyệt, vượt allowlist…) chạy tự động | `tests/safety/` |
| Mặc định an toàn | `EXECUTOR_MODE` và `CHAOS_MODE` mặc định `fake`; chỉ manifest deploy bật `k8s` | `src/config.py`, `infra/manifests/aiops/backend.yaml` |

<a id="trang-thai"></a>

## 5. Trạng thái theo thành phần

| Thành phần | Trạng thái | Ghi chú |
|---|---|---|
| k3s, app demo, OTel, Prometheus, Alertmanager, Jaeger, Grafana, Chaos Mesh | Chạy | `infra/` |
| CI/CD (GHCR, runner self-hosted) | Chạy | `.github/workflows/` |
| Webhook Alertmanager + mock PagerDuty → gom incident | Chạy | `api/alerts.py`, `services/incident_service.py` |
| Top-5 bằng BARO | Chạy | `evidence/baro.py`; các phương pháp khác + RRF sau |
| Agent RCA (thu bằng chứng + 1 lời gọi LLM + Verifier) + Langfuse | Chạy | `agents/`, `services/tracing.py` |
| Tự chẩn đoán khi có incident → đề xuất draft | Chạy | `services/diagnosis_pipeline.py` |
| Đăng nhập 3 tài khoản cố định | Chạy | `api/auth.py`, `services/auth.py` |
| Gửi duyệt / duyệt / từ chối + SoD + audit hash chain | Chạy | `src/hitl/`, `api/proposals.py` |
| Executor restart / scale / delete pod + dry-run + rollback | Chạy | `hitl/executor.py` |
| Dashboard: tổng quan, incident, audit, nút tạo sự cố | Chạy | `web/app/` |
| PostgreSQL lưu incident / proposal / audit | Đang làm — G3-13 | DB đã triển khai, backend chưa dùng |
| WebSocket realtime (G3-20) | Chạy (local), chờ đo trên k3s | `api/ws.py`, `services/events.py`, `web/lib/realtime.ts` |
| RAG + memory trên pgvector (F9), post-mortem (F8) | Chưa có | `services/vector_store.py`, `services/postmortem.py` |
| Replay RCAEval + benchmark (track A) | Chưa có, trước CP1 | `datasources/replay.py`, `eval/bench/` |
| Self-consistency ×3 (F11), blast radius | Sau MVP (P1) | Luật 3 lần chạy đã có trong `grounding.py` |
