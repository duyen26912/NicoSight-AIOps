# Architecture Diagram — ITOPS-03 (bản MVP)

AI agent hỗ trợ SRE trực sự cố trên cụm k3s một node chạy Online Boutique v0.10.7: gom alert thành
incident, tìm root cause có bằng chứng, đề xuất khắc phục; **mọi thao tác thay đổi hệ thống đi qua con
người duyệt**. Thiết kế đích: brief §7 và PRD §8. Trang này vẽ **những gì code đang chạy**; phần chưa có
được đánh dấu ở [mục 5](#5-trạng-thái-theo-thành-phần).

Ký hiệu: khối nét liền = đã chạy trên k3s testing; khối nét đứt = đang làm trong MVP (ticket ghi kèm).

## 1. Thành phần và triển khai

```mermaid
flowchart LR
    subgraph users[Người dùng]
        SRE([SRE<br/>sre1, sre2])
        LEAD([Team Lead<br/>lead1])
        JUDGE([Giám khảo])
    end

    subgraph host[khuathieu-server · Debian · k3s một node]
        NGINX[nginx của host<br/>một URL, TLS]

        subgraph aiops[namespace aiops]
            WEB[aiops-web<br/>Next.js 16<br/>NodePort 30030 loopback/Tailscale]
            BE[aiops-backend<br/>FastAPI + agent<br/>SA rca-reader]
            SEC[(Secret<br/>aiops-llm<br/>aiops-sa-kubeconfigs)]
        end

        subgraph mon[namespace monitoring]
            OTEL[OTel Collector<br/>span_metrics · service_graph]
            PROM[Prometheus<br/>recording rules aiops:*]
            AM[Alertmanager]
            JAEGER[Jaeger v2<br/>in-memory]
            GRAF[Grafana]
        end

        subgraph bq[namespace boutique]
            OB[Online Boutique v0.10.7<br/>11 service + redis-cart + loadgenerator]
        end

        subgraph cm[namespace chaos-mesh]
            CHAOS[Chaos Mesh<br/>chỉ được nhắm boutique]
        end

        RUNNER[GitHub runner self-hosted<br/>team-60 · SA aiops-deployer]
    end

    OPENAI[[gpt-6-luna<br/>API tương thích OpenAI / LiteLLM]]
    GH[[GitHub Actions + GHCR]]

    SRE & LEAD & JUDGE -->|HTTPS| NGINX --> WEB
    WEB -->|rewrite /api/*| BE
    OB -->|OTLP traces| OTEL --> JAEGER
    OTEL -->|metrics| PROM
    OB -.->|cAdvisor, kube-state-metrics| PROM
    PROM --> AM -->|webhook POST /api/v1/alerts/alertmanager| BE
    PROM --> GRAF
    BE -->|PromQL · Jaeger API v3 · K8s API chỉ đọc| PROM & JAEGER & OB
    BE -->|1 lời gọi / incident| OPENAI
    BE -->|restart / scale đã duyệt<br/>SA remediation-executor| OB
    BE -->|tạo / xoá object Chaos Mesh<br/>SA chaos-injector| CHAOS --> OB
    SEC -.->|mount / envFrom| BE
    GH -->|image sha-commit| RUNNER -->|kubectl apply aiops/*| aiops
```

- Chỉ dashboard đi ra ngoài qua nginx; Prometheus, Grafana, Jaeger chỉ mở qua Tailscale.
- Incident và đề xuất hiện lưu trong bộ nhớ của backend (`replicas: 1`); PostgreSQL là đích sau MVP.
- CI/CD: `ci.yml` (ruff, pytest, build, smoke test, push GHCR) → `deploy.yml` trên runner self-hosted,
  apply bằng SA `aiops-deployer`; admission policy buộc mọi pod nó tạo chạy bằng `rca-reader`.

## 2. Luồng demo: tạo sự cố → chẩn đoán → duyệt → khắc phục

```mermaid
sequenceDiagram
    autonumber
    actor J as Giám khảo / SRE
    actor L as Team Lead
    participant W as Dashboard
    participant B as aiops-backend
    participant C as Chaos Mesh
    participant OB as Online Boutique
    participant P as Prometheus / Alertmanager
    participant LLM as gpt-6-luna

    J->>W: Bấm "Tạo sự cố" (1 trong 7 kịch bản)
    W->>B: POST /api/v1/chaos
    B->>B: ghi nhãn sự cố (trước khi tiêm), kiểm 1 sự cố / lúc, 1 lần / 5 phút / tài khoản
    B->>C: tạo object (SA chaos-injector, chỉ boutique, tự xoá sau 10 phút)
    C->>OB: tiêm lỗi (memory, CPU, độ trễ, mất gói, kill pod…)
    OB-->>P: metrics, traces bất thường
    P->>B: webhook alert → khử trùng, gom theo thời gian + topology → 1 incident
    Note over B: MVP-04: incident mới → chẩn đoán nền
    B->>B: top-5 nghi phạm (tầng thống kê) + thu thập bằng chứng chỉ đọc
    B->>LLM: 1 lời gọi: bằng chứng có ID → JSON kết luận
    LLM-->>B: root cause, loại lỗi, đường lan truyền, ID bằng chứng, gợi ý
    B->>B: Verifier bằng code: bỏ ID bịa, ≥ 2 nguồn, path khớp topology, ngân sách → confidence hoặc Uncertain
    B-->>W: incident awaiting_approval + đề xuất draft (hoặc uncertain → giao SRE)
    J->>W: SRE xem bằng chứng, bấm "Gửi duyệt"
    W->>B: POST /proposals/{id}/submit (SRE thành requester)
    L->>W: Team Lead bấm Accept (hoặc Cancel kèm lý do)
    W->>B: POST /proposals/{id}/approve
    B->>B: policy bằng code: vai trò lead, lead ≠ requester, chưa quá 15 phút, allowlist
    B->>OB: dry-run lại → restart / scale (SA remediation-executor) → theo dõi rollout
    B-->>W: executed / rolled_back / escalated, incident resolved, mọi bước ghi audit
```

## 3. Bên trong bước chẩn đoán (`src/agents/diagnose.py`)

```mermaid
flowchart TB
    IN[incident + alert đã gom<br/>cửa sổ 15 phút gần nhất] --> TOPO
    TOPO[Topology từ traces<br/>evidence/topology.py<br/>+ bù call graph công khai của Online Boutique]
    TOPO --> RANK[Top-5 nghi phạm<br/>evidence/ranking.py<br/>BARO: MVP-08]
    RANK --> COLLECT[Thu thập bằng chứng, chỉ đọc, không LLM<br/>agents/collect.py<br/>golden signals · CPU / memory / restart · trạng thái pod<br/>log lỗi · trace · cạnh gọi lỗi · alert]
    COLLECT --> LEDGER[(EvidenceLedger<br/>mỗi quan sát một ID: m-1, l-2, t-3)]
    LEDGER --> LLM[1 lời gọi gpt-6-luna<br/>agents/investigator.py<br/>prompts/rca_mvp*.md, ép JSON, sửa JSON sai tối đa 1 lần]
    LLM --> VERIFY{Verifier bằng code<br/>evidence/grounding.py}
    VERIFY -->|ID không có trong sổ| DROP[bỏ, ghi vào summary]
    VERIFY -->|< 2 nguồn về service liên quan<br/>hoặc path ngoài topology<br/>hoặc vượt 1 USD / quá giờ| UNC[Uncertain → giao SRE<br/>không có gợi ý khắc phục]
    VERIFY -->|đạt| OK[confidence theo luật<br/>1 lần chạy: medium · 3 lần chạy: high/medium theo đồng thuận]
    OK --> REC[gợi ý restart / scale 1–3<br/>chỉ giữ khi target là service có thật]
    REC --> OUT[RCAResult]
    UNC --> OUT
```

LLM không có tool và không giữ quyền gì: nó chỉ đọc sổ bằng chứng đã được code thu thập và trả JSON.
Confidence không bao giờ lấy từ LLM.

## 4. Danh tính và an toàn

```mermaid
flowchart LR
    subgraph backend[aiops-backend · SA rca-reader]
        AG[agents/ + evidence/<br/>chẩn đoán]
        HITL[hitl/policy · proposals<br/>MVP-06]
        EX[hitl/executor.py]
        CH[services/chaos.py]
    end
    RR[[rca-reader<br/>get/list/watch toàn cụm<br/>không đọc secret]]
    RE[[remediation-executor<br/>patch deployments, deployments/scale<br/>chỉ boutique]]
    CI[[chaos-injector<br/>create/delete CR Chaos Mesh<br/>chỉ boutique]]
    AG --> RR
    HITL -->|chỉ sau khi Team Lead duyệt| EX --> RE
    CH --> CI
```

| Lớp | Cơ chế | Nằm ở |
|---|---|---|
| RBAC Kubernetes | 3 ServiceAccount, mỗi cái chỉ có đúng quyền của việc nó làm | `infra/manifests/rbac/rbac.yaml` |
| Tách danh tính trong code | Chỉ `hitl/executor.py` nạp kubeconfig remediation-executor, chỉ `services/chaos.py` nạp chaos-injector | `tests/test_sa_isolation.py` (kiểm AST) |
| HITL | SRE gửi duyệt, Team Lead ≠ requester duyệt trong 15 phút, backend chặn (không chỉ UI) | `src/hitl/` (MVP-06) |
| Allowlist | `rollout_restart`, `scale` 1–3 replica, chỉ namespace `boutique`; kiểm ở schema, policy và lần nữa trong executor | `models/proposal.py`, `hitl/executor.py` |
| Dry-run | Cùng patch gửi với `dryRun=All` lúc tạo đề xuất và ngay trước khi chạy | `hitl/dry_run.py`, `hitl/executor.py` |
| Rollback | Scale lỗi → về số replica cũ; restart / hoàn tác lỗi → escalate cho người | `hitl/rollback.py`, `hitl/executor.py` |
| Chaos | 7 manifest cố định chỉ nhắm `boutique`, 1 sự cố / lúc, 1 lần / 5 phút / tài khoản, tự xoá 10 phút, reset chỉ lead | `services/chaos.py` |
| Không LLM ở cổng quyết định | `hitl/` và `evidence/` không import LLM | `tests/test_import_rules.py` |
| Mặc định an toàn | `EXECUTOR_MODE` và `CHAOS_MODE` mặc định `fake`; chỉ manifest deploy bật `k8s` | `src/config.py`, `infra/manifests/aiops/backend.yaml` |

## 5. Trạng thái theo thành phần

| Thành phần | Trạng thái | Ghi chú |
|---|---|---|
| k3s, Online Boutique, OTel, Prometheus, Alertmanager, Jaeger, Grafana, Chaos Mesh | Chạy | `infra/` |
| CI/CD (GHCR, runner self-hosted, SA aiops-deployer) | Chạy | `.github/workflows/` |
| Webhook Alertmanager + mock PagerDuty → gom incident | Chạy | `api/alerts.py`, `services/incident_service.py`; lưu trong bộ nhớ |
| Contract API + dạng lỗi chung | Chạy | `docs/api_contract_mvp.md` |
| Agent RCA (thu thập bằng chứng + 1 lời gọi LLM + Verifier) | Chạy | Thử live: payment-memory-leak → `paymentservice / mem`, 19,5 s |
| Executor restart / scale + dry-run + rollback | Chạy | Thử live trên `emailservice`, `adservice` |
| Nút tạo sự cố + panel `/chaos` | Chạy | Thử live `cart-pod-kill` |
| Secret, mount kubeconfig, nginx một URL | Chạy (nginx cần cài bằng sudo) | `infra/scripts/aiops-secrets.sh`, `infra/nginx/` |
| Top-5 bằng BARO | Đang làm — MVP-08 | Hiện dùng ranking tạm |
| Tự chẩn đoán khi có incident + tạo đề xuất | Đang làm — MVP-04 | |
| Đăng nhập 3 tài khoản cố định | Đang làm — MVP-05 | `api/deps.py` đã chốt chữ ký |
| Duyệt / từ chối + SoD + audit hash chain | Đang làm — MVP-06 | |
| Dashboard danh sách / chi tiết incident | Đang làm — MVP-11, MVP-12 | |
| Self-consistency ×3 (F11), blast radius | Sau MVP (P1) | Luật 3 lần chạy đã có trong `grounding.py` |
| RAG + memory trên pgvector (F9), post-mortem (F8), WebSocket, PostgreSQL, Langfuse | Sau MVP | |
| Replay RCAEval + benchmark (track A) | Sau MVP, trước CP1 | `datasources/replay.py`, `eval/bench/` |
