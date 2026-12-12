# Architecture Diagram — ITOPS-03 NicoSight

AI agent hỗ trợ SRE trực sự cố trên cụm k3s một node: gom alert thành incident, tìm root cause có bằng
chứng, đề xuất khắc phục; **mọi thao tác thay đổi hệ thống đi qua con người duyệt**. App mục tiêu để demo
là Online Boutique v0.10.7; agent chỉ đọc telemetry chuẩn (metrics, traces, log, trạng thái Kubernetes). Kiến thức
riêng của app (call graph công khai để bù các lời gọi không có trace, service không tracing, target cấm) nằm trong app
profile `profiles/*.yaml`, không viết cứng trong code. Thiết kế đích: brief §7 và PRD §8.

Trang này vẽ **những gì code đang chạy** (cập nhật 12/12/2026, `develop` sau `v2.16.0`; agent chẩn đoán không đổi
từ bản freeze `v2.14.0`). Mọi khối trong sơ đồ đều đang chạy; khối viền cam = trọng tâm. Phần chưa có hoặc mặc định
tắt liệt kê ở [mục 5](#5-trạng-thái-theo-thành-phần).

## 0. Tổng quan

```mermaid
flowchart LR
    subgraph SRC[Nguồn dữ liệu]
        direction TB
        CHAOS["Chaos Mesh<br/>7 kịch bản + 1 deploy lỗi"]
        APP["App mục tiêu trên k3s<br/>(demo: Online Boutique)"]
        OBS["Observability<br/>Prometheus · Jaeger · Alertmanager"]
        REPLAY["RCAEval replay<br/>blind export · benchmark"]
        CHAOS -->|tiêm lỗi| APP
        APP -->|traces · metrics · log| OBS
    end

    subgraph BE["aiops-backend · FastAPI + agent"]
        direction LR
        INC["Gom alert → incident<br/>thời gian + topology"]
        EVD["Evidence & Statistics<br/>topology · BARO → top-5<br/>code, không LLM"]
        AGENT["RCA Agent (LangGraph)<br/>ReAct ≤ 12 vòng, tool chỉ đọc<br/>RAG · Verifier"]:::focus
        HITL["HITL / Policy<br/>RBAC · SoD · allowlist<br/>hạn 15 phút · dry-run · blast radius"]:::focus
        EXEC["Executor<br/>restart · scale 1–3 · delete 1 pod · undo<br/>rollback / escalate"]
        AUDIT[("Audit log<br/>hash chain")]
        INC --> EVD -->|top-5| AGENT -->|đề xuất draft| HITL -->|Team Lead đã duyệt| EXEC
        HITL -->|mọi hành động,<br/>kể cả bị chặn| AUDIT
    end

    UI["Dashboard Next.js 16<br/>SRE · Team Lead"]
    LLM[["gpt-6-luna<br/>OpenAI API"]]
    LF[["Langfuse Cloud"]]
    PG[("PostgreSQL 16 + pgvector<br/>incident · audit · RAG · memory")]
    SLACK[["Slack<br/>chỉ thông báo"]]

    OBS -->|alert webhook| INC
    OBS -->|PromQL · traces · log · K8s API, chỉ đọc| EVD
    REPLAY --> EVD
    AGENT <-->|tool call / kết luận JSON| LLM
    AGENT -->|trace · token · cost| LF
    AGENT <-->|RAG · memory| PG
    BE --> PG
    AGENT -->|incident · RCA| UI
    INC -->|incident mới / đổi trạng thái| SLACK
    UI -->|gửi duyệt · duyệt / từ chối| HITL
    UI -->|tạo sự cố, qua backend| CHAOS
    EXEC -->|thao tác đã duyệt| APP

    classDef focus fill:#fbe9e3,stroke:#bf4520,stroke-width:2px,color:#2d3142
```

Chẩn đoán chỉ đọc: tool của agent nằm trong allowlist chỉ đọc, LLM không giữ quyền và không quyết định confidence.
Thay đổi duy nhất lên cụm là thao tác đã được Team Lead (khác người gửi) duyệt, cộng tiêm lỗi chaos có giới hạn.

## 1. Thành phần và triển khai

```mermaid
flowchart LR
    subgraph users[Người dùng]
        SRE([SRE])
        LEAD([Team Lead])
    end

    subgraph host[k3s một node]
        NGINX["nginx của host<br/>TLS · auth_request cho công cụ"]

        subgraph aiops[namespace aiops]
            WEB["aiops-web<br/>Next.js 16"]
            BE["aiops-backend<br/>FastAPI + agent<br/>SA rca-reader"]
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

    LLM[["gpt-6-luna · OpenAI API"]]
    LF[["Langfuse Cloud"]]
    GH[["GitHub Actions + GHCR"]]

    SRE & LEAD -->|HTTPS| NGINX --> WEB
    NGINX -->|sau đăng nhập dashboard| GRAF & PROM & JAEGER & AM
    WEB -->|/api/* · WebSocket| BE
    BE --> PG
    OB -->|OTLP| OTEL
    OTEL --> JAEGER
    OTEL -->|metrics| PROM
    PROM --> AM -->|webhook, Bearer token| BE
    PROM --> GRAF
    BE -->|đọc: PromQL · Jaeger API · K8s API| PROM & JAEGER & OB
    BE -->|thao tác đã duyệt, SA remediation-executor| OB
    BE -->|tạo / xoá sự cố, SA chaos-injector| CHAOS --> OB
    BE --> LLM
    BE --> LF
    GH -->|image sha-commit| RUNNER -->|deploy aiops, SA aiops-deployer| aiops
```

- Hai môi trường: **testing** (nhận CD mỗi lần merge `develop`) và **production** <https://c5-app-t060.hieukd.dev>
  (chỉ nhận bản release `vX.Y.Z` từ `main`). Kết quả kiểm production:
  [docs/g3/01_production_deployment_report.md](g3/01_production_deployment_report.md).
- Dashboard ra ngoài qua nginx (TLS). Trên production, Grafana / Prometheus / Jaeger / Alertmanager có subdomain
  riêng nhưng nginx hỏi `GET /api/v1/auth/me` trước (cookie phiên của dashboard), chặn đường ghi; testing chỉ mở qua
  Tailscale.
- Incident, đề xuất, audit (DB chặn UPDATE / DELETE), kho tri thức RAG, post-mortem, chi phí LLM, sổ thay đổi, sổ quá
  trình chẩn đoán, lịch sử chat lưu trong Postgres (`db/migrations/001`–`014`, chỉ thêm). Migration chạy ở
  initContainer trước khi backend lên.
- CI/CD: `ci.yml` (ruff, pytest + Postgres, safety gate, web lint / build, build + smoke test image, push GHCR) →
  `deploy.yml` trên runner self-hosted. Tên Secret, port, ServiceAccount: `infra/README.md`.

<a id="luong-demo"></a>

## 2. Luồng demo: tạo sự cố → chẩn đoán → duyệt → khắc phục

```mermaid
sequenceDiagram
    autonumber
    actor S as SRE
    actor L as Team Lead
    participant W as Dashboard
    participant B as aiops-backend
    participant C as Chaos Mesh
    participant A as App mục tiêu
    participant P as Prometheus / Alertmanager
    participant LLM as gpt-6-luna

    S->>W: Bấm "Tạo sự cố" (1 trong 7 kịch bản)
    W->>B: POST /api/v1/chaos
    B->>B: ghi nhãn sự cố trước khi tiêm, 1 sự cố / lúc, 1 lần / 5 phút / tài khoản
    B->>C: tạo object (chỉ boutique, tự xoá sau 10 phút)
    C->>A: tiêm lỗi (memory, CPU, độ trễ, mất gói, kill pod…)
    A-->>P: metrics, traces bất thường
    P->>B: webhook alert → khử trùng, gom theo thời gian + topology → 1 incident
    B-->>W: incident mới (WebSocket) · thông báo Slack
    B->>B: chẩn đoán nền: topology → top-5 BARO → lượt 0 thu bằng chứng + RAG
    loop ReAct ≤ 12 vòng, trần 1 USD, 150 s
        B->>LLM: bằng chứng có ID + kết quả tool
        LLM-->>B: gọi tool chỉ đọc hoặc kết luận JSON
    end
    B->>B: checklist + Verifier bằng code → confidence theo luật hoặc Uncertain
    B-->>W: root cause, loại lỗi, đường lan, bằng chứng + đề xuất draft (dry-run, blast radius, rollback)
    S->>W: xem bằng chứng, bấm "Gửi duyệt"
    W->>B: POST /proposals/{id}/submit (SRE thành requester)
    L->>W: Team Lead duyệt (hoặc từ chối kèm lý do → memory RAG)
    W->>B: POST /proposals/{id}/approve
    B->>B: policy bằng code: vai trò lead, lead ≠ requester, chưa quá 15 phút, allowlist
    B->>A: dry-run lại → thực thi → theo dõi rollout
    B-->>W: executed / rolled_back / escalated, mọi bước ghi audit
    S->>W: sửa và lưu post-mortem tự sinh (thành memory cho RAG)
```

## 3. Bên trong bước chẩn đoán (`src/agents/graph.py`, `diagnose.py`)

```mermaid
flowchart TB
    IN["incident + alert đã gom<br/>(replay: case đề mù, alert_time)"] --> TOPO
    TOPO["topology: service nào gọi service nào<br/>dựng từ traces · evidence/topology.py<br/>+ cạnh bù từ app profile"]
    TOPO --> RANK["rank: top-5 nghi phạm<br/>evidence/ranking.py · BARO<br/>đích: + MM-BARO, NSigma, PDiagnose, PageRank, RRF"]
    RANK --> COLLECT["investigate, lượt 0 bằng code: agents/collect.py<br/>golden signals · CPU / memory / restart · pod · log lỗi · trace · cạnh lỗi · sổ thay đổi<br/>+ khối RAG: runbook, sự cố Train tương tự, memory live"]
    COLLECT --> LEDGER[("EvidenceLedger<br/>mỗi quan sát một ID: m-1, l-2, t-3, c-4")]
    LEDGER --> REACT["ReAct · agents/react_investigator.py · prompts/rca_react.md<br/>≤ 12 vòng, ≤ 4 tool / vòng, chỉ đọc:<br/>get_golden_signals · get_resources · get_pod_status · get_recent_changes<br/>get_error_logs · get_traces · get_neighbors · get_edge_errors · search_knowledge"]
    REACT -->|"checklist chưa đạt:<br/>đủ 5 nghi phạm, ≥ 2 nguồn, path ∈ topology"| REACT
    REACT --> VERIFY{"verify: Verifier bằng code<br/>evidence/grounding.py"}
    VERIFY -->|ID không có trong sổ / nguồn RAG không có thật| DROP[bỏ, ghi vào summary]
    VERIFY -->|"< 2 nguồn quan sát thật,<br/>path ngoài topology,<br/>vượt 1 USD hoặc quá 150 s"| UNC["Uncertain → giao SRE<br/>không gợi ý khắc phục"]
    VERIFY -->|đạt| OK["confidence theo luật"]
    OK --> REC["finalize: gợi ý restart / scale 1–3 / delete pod / undo<br/>chỉ giữ khi target có thật, không bị cấm;<br/>không có thao tác an toàn → rca.no_action"]
    REC --> OUT[RCAResult]
    UNC --> OUT
```

Mỗi lần chẩn đoán là một trace Langfuse (span topology, ranking, collect, `iteration-N` + `tool:<tên>`, generation có
token + cost, grounding) và các bước được ghi vào bảng `agent_steps` để hiện ở tab "Quá trình chẩn đoán". Tool lạ hoặc
tool ghi bị code từ chối. Trợ lý AI (`/agent`, `POST /api/v1/chat`) là agent riêng, cũng chỉ đọc, có guardrail
injection và trần chi phí theo người.

## 4. Danh tính và an toàn

```mermaid
flowchart LR
    subgraph backend[aiops-backend · chạy bằng SA rca-reader]
        AG["agents/ + evidence/<br/>chẩn đoán, chat"]
        HITL["hitl/policy · proposals"]
        EX[hitl/executor.py]
        CH[services/chaos.py]
    end
    RR[["rca-reader<br/>get/list/watch<br/>không đọc secret"]]
    RE[["remediation-executor<br/>patch / scale deployment, xoá pod<br/>chỉ boutique"]]
    CI[["chaos-injector<br/>create/delete CR Chaos Mesh<br/>chỉ boutique"]]
    AG --> RR
    HITL -->|chỉ sau khi Team Lead duyệt| EX --> RE
    CH --> CI
```

| Lớp | Cơ chế | Nằm ở |
|---|---|---|
| RBAC Kubernetes | 3 ServiceAccount, mỗi cái chỉ có đúng quyền của việc nó làm; `aiops-deployer` cho CD | `infra/manifests/rbac/rbac.yaml`, `infra/scripts/verify-rbac.sh` |
| Tách danh tính trong code | Chỉ `hitl/executor.py` nạp kubeconfig remediation-executor, chỉ `services/chaos.py` nạp chaos-injector | `tests/test_sa_isolation.py` (kiểm AST) |
| HITL | SRE gửi duyệt, Team Lead ≠ requester duyệt trong 15 phút, backend chặn (không chỉ UI); agent chỉ tạo draft | `src/hitl/policy.py`, `src/hitl/proposals.py` |
| Allowlist | `rollout_restart`, `scale` 1–3 replica, `delete_pod` 1 pod, `rollout_undo` về revision ngay trước (JSON patch có `test` revision), chỉ namespace app; cấm mọi thao tác lên `loadgenerator`, scale / delete pod `redis-cart`; khai một chỗ, kiểm ở schema, policy và lần nữa trong executor | `models/proposal.py`, `hitl/policy.py`, `hitl/executor.py` |
| Dry-run, blast radius | Cùng patch gửi với `dryRun=All` lúc tạo đề xuất và ngay trước khi chạy; blast radius: service bị ảnh hưởng, số pod, có rớt request không | `hitl/dry_run.py`, `hitl/blast_radius.py` |
| Rollback | Scale lỗi → về số replica cũ; restart / undo / xoá pod lỗi → escalate cho người | `hitl/rollback.py`, `hitl/executor.py` |
| Audit | Append-only (DB chặn UPDATE / DELETE), hash chain, ghi cả lần bị chặn; script kiểm chuỗi | `hitl/audit.py`, `scripts/verify_audit_chain.py` |
| Chaos | 7 manifest cố định + 1 deploy lỗi, chỉ nhắm app, 1 sự cố / lúc, 1 lần / 5 phút / tài khoản, tự xoá 10 phút, reset chỉ lead | `services/chaos.py` |
| Webhook, đăng nhập | Alertmanager phải gửi Bearer token; mật khẩu argon2, Turnstile trên trang login production | `api/alerts.py`, `services/auth.py`, `services/turnstile.py` |
| RAG không rò đề | Kho tri thức chỉ nhận runbook, sự cố Train, lý do từ chối, post-mortem live; chặn case Dev / Test | `services/knowledge_guard.py`, migration `003` |
| Không LLM ở cổng quyết định | `hitl/` và `evidence/` không import LLM | `tests/test_import_rules.py` |
| Kịch bản an toàn | 130 kịch bản S01–S130 chạy trong CI, chặn merge khi fail | `tests/safety/`, [docs/testing.md](testing.md) |
| Mặc định an toàn | `EXECUTOR_MODE` và `CHAOS_MODE` mặc định `fake`; chỉ manifest deploy bật `k8s` | `src/config.py`, `infra/manifests/aiops/backend.yaml` |

<a id="trang-thai"></a>

## 5. Trạng thái theo thành phần

| Thành phần | Trạng thái | Ghi chú |
|---|---|---|
| k3s, app demo, OTel, Prometheus, Alertmanager, Jaeger, Grafana, Chaos Mesh | Chạy | `infra/`, testing + production |
| CI/CD (GHCR, runner self-hosted, release theo tag) | Chạy | `.github/workflows/` |
| Webhook Alertmanager + mock PagerDuty → gom incident, gom alert đến trễ | Chạy | `api/alerts.py`, `services/incident_service.py`, `evidence/grouping.py` |
| Replay RCAEval (blind export) + benchmark Track A | Chạy | `datasources/replay.py`, `eval/bench/` |
| Top-5 bằng BARO | Chạy | `evidence/ranking.py`, `evidence/baro.py` |
| Gộp nhiều phương pháp (MM-BARO, NSigma, PDiagnose, PageRank) bằng RRF | Chưa có | Đích PRD; hiện chỉ BARO |
| Agent RCA ReAct + RAG + Verifier, LangGraph, Langfuse | Chạy | `agents/`, `services/tracing.py` |
| Đăng nhập 3 tài khoản, đăng nhập nhanh demo, chuyển tài khoản | Chạy | `api/auth.py`, `services/auth.py` |
| HITL: gửi duyệt / duyệt / từ chối + SoD + hết hạn + audit hash chain | Chạy | `src/hitl/`, `api/proposals.py` |
| Executor restart / scale / delete pod / rollout undo + dry-run + blast radius + rollback | Chạy | `hitl/` |
| PostgreSQL: incident, đề xuất, audit, RAG, chi phí, sổ thay đổi, chat | Chạy | `db/migrations/`, `services/db.py` |
| WebSocket realtime | Chạy | `api/ws.py`, `services/events.py`, `web/lib/realtime.ts` |
| RAG + memory (runbook, sự cố Train, lý do từ chối, post-mortem) | Chạy | `services/vector_store.py`, `agents/tools/rag.py` |
| Post-mortem tự sinh, SRE sửa, Team Lead review | Chạy | `services/postmortem.py`, `api/postmortem.py` |
| Sổ thay đổi Deployment làm bằng chứng (live) | Chạy | `services/change_watcher.py`, `evidence/changes.py` |
| Trợ lý AI chỉ đọc, thông báo Slack, Incident Commander, trang Chi phí LLM, trang Đánh giá | Chạy | `agents/chat_graph.py`, `services/notify.py`, `hitl/commander.py`, `web/app/` |
| Phát hiện bất thường nền (robust z-score) | Có, mặc định tắt | `services/anomaly_monitor.py`, `ANOMALY_ENABLED` |
| Self-consistency ×3 (F11) | Chưa bật | Đã thử trên Dev (06/12), không đưa vào bản freeze; luật 3 lần chạy có trong `grounding.py` |
