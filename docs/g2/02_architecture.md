# Architecture — ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố

Bản đầy đủ 5 sơ đồ, trạng thái từng thành phần: [docs/architecture_diagram.md](../architecture_diagram.md).

## 1. Components

| Lớp | Thành phần | Vai trò | Code |
|---|---|---|---|
| Data sources | App demo (Online Boutique), Chaos Mesh (7 kịch bản) | Sinh sự cố thật trên k3s | `infra/`, `src/services/chaos.py` |
| Observability | Prometheus, Alertmanager, Jaeger, OTel Collector, Grafana | Metrics, alert webhook, traces | `infra/` |
| Incident | Gom alert → incident theo thời gian + topology | Chống alert storm, 1 sự cố = 1 incident | `src/services/incident_service.py` |
| Evidence & Statistics | Topology + BARO → top-5 suspects | Code, không LLM | `src/evidence/` |
| RCA Agent | Thu evidence chỉ đọc, 1 lời gọi LLM, Verifier | Root cause, fault type, propagation path, confidence hoặc Uncertain | `src/agents/` |
| HITL / Policy | RBAC, SoD, allowlist, hạn 15 phút, dry-run | Code, không LLM | `src/hitl/` |
| Executor | Restart, scale 1–3, rollback | Thành phần duy nhất thực thi khắc phục lên k3s | `src/hitl/executor.py` |
| Audit log | Hash chain, append-only | Ghi mọi hành động, kể cả bị chặn | `src/hitl/` |
| Dashboard | Next.js 16 | SRE, Team Lead, mentor | `web/` |
| Bên ngoài | `gpt-6-luna` (LLM), Langfuse Cloud (trace, token, cost) | | `src/services/tracing.py` |

Chưa có trong MVP: backend lưu incident / đề xuất / audit vào PostgreSQL (DB đã triển khai, backend chưa dùng, G3-13), RAG trên pgvector, RCAEval replay + benchmark. Xem [architecture_diagram.md §5](../architecture_diagram.md#trang-thai).

## 2. Tổng quan

```mermaid
flowchart LR
    APP["App demo trên k3s"] -->|metrics · traces| OBS["Prometheus · Jaeger<br/>Alertmanager"]
    CHAOS["Chaos Mesh"] -->|tiêm lỗi| APP
    OBS -->|alert webhook| INC["Gom alert → incident"]
    INC --> EVD["Evidence & BARO<br/>top-5, không LLM"]
    OBS -->|PromQL · traces · K8s API, chỉ đọc| EVD
    EVD -->|top-5| AGENT["RCA Agent<br/>1 lời gọi LLM · Verifier"]
    AGENT -->|đề xuất draft| HITL["HITL / Policy<br/>RBAC · SoD · dry-run"]
    HITL -->|Team Lead đã duyệt| EXEC["Executor<br/>restart · scale"]
    EXEC -->|restart / scale| APP
    HITL -->|mọi hành động,<br/>kể cả bị chặn| AUDIT[("Audit log<br/>hash chain")]
    AGENT -->|1 lời gọi / incident| LLM[["gpt-6-luna"]]
    AGENT -->|trace · token · cost| LF[["Langfuse Cloud"]]
    AGENT -->|incident · RCA| UI["Dashboard"]
    UI -->|gửi duyệt · Accept / Cancel| HITL
    UI -->|tạo sự cố, qua backend| CHAOS
```

## 3. Data flow

1. SRE vào trang Chaos Experiments, bấm Tạo sự cố → backend ghi nhãn trước khi tiêm → Chaos Mesh tiêm lỗi vào app.
2. Metrics / traces bất thường → Alertmanager gửi webhook (Bearer token) → backend khử trùng, gom theo thời gian + topology thành 1 incident.
3. Incident mới → chẩn đoán nền: dựng topology từ traces → BARO chọn top-5 suspects → thu evidence chỉ đọc (metrics, logs, traces, trạng thái pod), mỗi evidence có ID.
4. 1 lời gọi LLM: evidence → JSON kết luận (root cause, fault type, propagation path, ID evidence, gợi ý).
5. Verifier bằng code (grounding check) → confidence, hoặc Không chắc (Uncertain): không có đề xuất, giao SRE.
6. Agent tạo đề xuất draft trong allowlist (restart / scale) kèm dry-run, rollback.
7. SRE Gửi duyệt (thành requester) → Team Lead Accept, hoặc Cancel kèm lý do. Backend kiểm lại: vai trò lead, lead ≠ requester (SoD), chưa quá 15 phút, allowlist.
8. Executor dry-run lại → thực thi → theo dõi rollout → `executed` / `rolled_back` / `escalated`. Mọi bước ghi audit log.

Sequence diagram chi tiết: [architecture_diagram.md §2](../architecture_diagram.md#luong-demo).

## 4. Ranh giới an toàn

- Chẩn đoán chỉ đọc: LLM không có tool, không giữ quyền, không quyết định confidence.
- `src/hitl/` và `src/evidence/` không import LLM (kiểm bằng `tests/test_import_rules.py`).
- Thay đổi duy nhất lên k3s: restart / scale đã được Team Lead (khác requester) duyệt, cộng chaos có giới hạn.
- Mỗi việc một ServiceAccount riêng: đọc (rca-reader), thực thi (remediation-executor), tiêm lỗi (chaos-injector).
- `EXECUTOR_MODE`, `CHAOS_MODE` mặc định `fake`; chỉ manifest deploy bật `k8s`.
