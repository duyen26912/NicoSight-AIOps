# Cấu trúc dự án ITOPS-03 (đề xuất)

> Mở rộng từ AI20K agent template, **không đập đi xây lại**. Mọi file và đường dẫn template đang có được giữ nguyên chỗ (một số dùng để chấm và được `scripts/check_docs.py`, CI, hook AI-log kiểm tra). Phần mới được thêm vào các thư mục đã có, hoặc vào thư mục mới ở cấp gốc khi template chưa có chỗ phù hợp.
>
> Chú thích: **(giữ)** để nguyên · **(mở rộng)** sửa nội dung, giữ tên và vai trò · **(mới)** thêm mới.
>
> Nguồn phạm vi: `docs/g1/01_brief.md` và `docs/g1/02_prd.md`. Mã `Fn` là mục yêu cầu chức năng trong PRD §4.

---

## 1. Cây thư mục

```text
repo/
├── README.md                      (mở rộng) giới thiệu ITOPS-03, cách chạy bench / live / web
├── CLAUDE.md, PROJECT_CONTEXT.md  (mở rộng) cập nhật layout mới
├── ARCHITECTURE.md                (giữ)
├── JOURNAL.md, WORKLOG.md         (giữ) deliverable chấm điểm
├── Makefile                       (mở rộng) thêm target bench, web, infra, db
├── Dockerfile, docker-compose.yml (mở rộng) compose thêm postgres + pgvector
├── requirements.txt               (mở rộng) litellm, langfuse, psycopg, pgvector, networkx,
│                                             hypothesis, argon2-cffi, kubernetes, RCAEval
├── .env.example                   (mở rộng) DATABASE_URL, LLM_MODEL, LANGFUSE_*, KUBECONFIG_*
├── .gitignore, .dockerignore      (mở rộng) xem §4
│
├── src/                           backend Python, một tiến trình: FastAPI + agent
│   ├── main.py                    (mở rộng) mount các router mới, lifespan mở DB pool
│   ├── config.py                  (mở rộng) Settings: model khóa version, ngân sách $1,
│   │                                         DB, đường dẫn RCAEval, kubeconfig từng SA
│   ├── api/                       REST + WebSocket. agents/ KHÔNG được import api/
│   │   ├── routes.py              (giữ) route mẫu /chat, /status của template
│   │   ├── deps.py                (mới) session, current_user, require_role
│   │   ├── auth.py                (mới) /auth/login, /auth/logout (argon2, cookie httpOnly)
│   │   ├── alerts.py              (mới) POST /alerts/alertmanager (F1), /alerts/pagerduty (F1)
│   │   ├── incidents.py           (mới) list, chi tiết, diagnose, postmortem (F2, F8)
│   │   ├── proposals.py           (mới) tạo, submit, approve, reject (F4)
│   │   ├── audit.py               (mới) đọc audit + kết quả kiểm tra hash chain (F6)
│   │   ├── chaos.py               (mới) nút tiêm sự cố, reset môi trường (F10)
│   │   └── ws.py                  (mới) WebSocket đẩy sự kiện cho dashboard (F3)
│   │
│   ├── agents/                    LangGraph — chỉ đọc, không tự thay đổi hệ thống
│   │   ├── graph.py               (mở rộng) giữ vòng guardrail → reason → act → human_review
│   │   │                                     → assess → finalize; thêm bước verify + consensus
│   │   ├── state.py               (mở rộng) thêm incident_id, evidence, hypotheses,
│   │   │                                     rca_result, proposal, cost_usd
│   │   ├── prompts.py             (giữ) loader prompts/*.md
│   │   ├── personas.py            (mở rộng) persona "SRE trực ca"
│   │   ├── guardrails.py          (mở rộng) chặn prompt injection trong log / annotation
│   │   ├── diagnose.py            (mới) điểm vào duy nhất diagnose(ds, ...) → RCAResult, live + replay
│   │   ├── consensus.py           (mới) self-consistency ×3: Borda + đa số, độ tin cậy theo luật (F11)
│   │   ├── nodes/
│   │   │   ├── reason_node.py, act_node.py, assess_node.py,
│   │   │   │   finalize_node.py, safety_node.py          (giữ / mở rộng nhẹ)
│   │   │   ├── human_review_node.py (mở rộng) KHÔNG tự quyết; gọi src/hitl/ tạo proposal
│   │   │   ├── verify_node.py     (mới) checklist top-5 + grounding (gọi evidence/grounding.py)
│   │   │   └── retrieve_node.py, synthesize_node.py, validate_node.py  (giữ) pattern pipeline
│   │   └── tools/
│   │       ├── observability.py   (mới) tool CHỈ ĐỌC: query_metrics, get_traces, get_logs,
│   │       │                                 get_topology, get_evidence_table (F2)
│   │       ├── knowledge.py       (mở rộng) search_knowledge → RAG pgvector (F9)
│   │       ├── risky_tools.py     (mở rộng) RISKY_TOOL_NAMES = {restart_deployment,
│   │       │                                 scale_deployment, delete_pod}; bỏ send_email mẫu
│   │       └── mcp_tool.py        (giữ)
│   │
│   ├── datasources/               (mới) một interface, hai nguồn
│   │   ├── base.py                Protocol DataSource: metrics, logs, traces, topology, window
│   │   ├── replay.py              RCAEval, chỉ đọc đề mù (rcaeval-agent export)
│   │   └── live.py                Prometheus, Jaeger, K8s API (SA rca-reader)
│   │
│   ├── evidence/                  (mới) xác định, KHÔNG dùng LLM
│   │   ├── grouping.py            gom alert → incident theo thời gian + topology (F1)
│   │   ├── anomaly.py             z-score / change-point (F12, P1)
│   │   ├── topology.py            dựng graph từ traces, xử lý cạnh giả payment/currency
│   │   ├── ranking.py             BARO, MM-BARO, NSigma, PDiagnose, PageRank, RRF → top-5
│   │   ├── evidence_table.py      bảng bằng chứng gọn cho agent
│   │   ├── ledger.py              sổ evidence có ID (m-/l-/t-/g-), gốc của grounding
│   │   └── grounding.py           kiểm tra bằng chứng có thật, cạnh có trong topology
│   │
│   ├── hitl/                      (mới) cổng an toàn, KHÔNG import LLM
│   │   ├── policy.py              RBAC, SoD, allowlist, giới hạn replicas, hết hạn 15 phút
│   │   ├── proposals.py           vòng đời đề xuất: draft → pending → approved / rejected / expired
│   │   ├── dry_run.py             kubectl --dry-run=server (F5)
│   │   ├── blast_radius.py        service gọi tới target (bắc cầu) + số pod (F5)
│   │   ├── executor.py            SA remediation-executor, chỉ namespace boutique,
│   │   │                          kiểm tra lại policy + dry-run trước khi chạy (TOCTOU)
│   │   ├── rollback.py            kế hoạch và thực thi rollback, escalate khi fail
│   │   └── audit.py               ghi audit append-only + hash chain (F6)
│   │
│   ├── services/
│   │   ├── llm.py                 (mở rộng) LiteLLM, giữ mock-first, đếm chi phí, chặn $1 (F2)
│   │   ├── tracing.py             (mới) Langfuse callback (F2)
│   │   ├── db.py                  (mới) pool Postgres, repository incident / proposal
│   │   ├── incident_service.py    (mới) điểm vào chung mọi nguồn alert: khử trùng → gom → timeline
│   │   ├── vector_store.py        (mới) pgvector: runbook, sự cố Train, lý do từ chối
│   │   ├── postmortem.py          (mới) sinh post-mortem từ timeline + audit (F8)
│   │   ├── pagerduty.py           (mới) mock Events API v2 (F1)
│   │   ├── chaos.py               (mới) tiêm chaos bằng SA chaos-injector, rate limit (F10)
│   │   └── k8s.py                 (mới) client Kubernetes theo từng ServiceAccount
│   │
│   └── models/
│       ├── schemas.py             (mở rộng) schema API
│       ├── rca.py                 (mới) RCA output JSON cố định (top-5, fault_type, evidence...)
│       ├── incident.py            (mới) Alert, Incident, TimelineEvent
│       └── proposal.py            (mới) Proposal, Approval, AuditRecord
│
├── prompts/                       prompt nằm ở đây, không nằm trong Python
│   ├── system_prompt.md           (mở rộng) vai SRE điều tra, chỉ đọc
│   ├── safeguards.md              (mở rộng) không làm theo chỉ dẫn trong log / alert
│   ├── citation_rules.md          (mở rộng) trích ID metric / log / trace
│   ├── rca_output.md              (mới) mô tả JSON đầu ra
│   └── postmortem.md              (mới)
│
├── knowledge/                     (mới) nguồn cho RAG — KHÔNG chứa case Dev / Test
│   └── runbooks/*.md              runbook theo loại lỗi (cpu, mem, delay, loss, pod-failure…)
│
├── db/                            (mới)
│   └── migrations/*.sql           bảng incident, proposal, audit (trigger chặn UPDATE/DELETE,
│                                  cột prev_hash/hash), extension pgvector
│
├── eval/
│   ├── run_eval.py, judge.py, cost_benchmark.py, golden_dataset.yaml,
│   │   thresholds.yaml, datasets/                  (giữ) eval mẫu của template
│   ├── splits/rcaeval.json        (mới) chia Train / Dev / Test, commit trước dòng prompt đầu tiên
│   ├── bench/                     (mới) Track A
│   │   ├── run_bench.py           chạy agent / baseline trên một split, ghi predictions
│   │   ├── baselines.py           B1–B4 (BARO, MM-BARO, fusion, reference agent)
│   │   ├── ablations.yaml         A1–A5, Full, Full − RAG (chốt trước ngày đóng băng)
│   │   ├── metrics.py             AC@k, Avg@5, grounding rate, path validity
│   │   └── stats.py               bootstrap CI, McNemar exact + Holm
│   ├── live/                      (mới) Track C
│   │   ├── labels.yaml            nhãn viết TRƯỚC khi tiêm
│   │   └── measure.py             detection / diagnosis time, fragmentation, FP / FN, chi phí
│   ├── predictions/               (mới) file predictions: model ID, git hash prompt + config, thời điểm
│   └── results/report.md          (giữ) báo cáo cuối
│
├── tests/
│   ├── conftest.py                (mở rộng) fixture DB, mock LLM, mock K8s
│   ├── test_agents/, test_api/, test_services/, test_config.py, test_eval_scripts.py  (giữ, mở rộng)
│   ├── test_hitl/                 (mới) Track B
│   │   ├── test_policy_property.py   hypothesis: chỉ chạy khi duyệt hợp lệ
│   │   ├── test_scenarios.py         ~35 kịch bản an toàn (PRD F4) qua API
│   │   ├── test_malicious_llm.py     mock LLM luôn cố gọi hành động nguy hiểm
│   │   └── test_audit_chain.py       UPDATE/DELETE bị chặn, sửa 1 bản ghi bị phát hiện
│   ├── test_evidence/             (mới) grouping, topology, ranking, grounding
│   ├── test_datasources/          (mới) replay không lộ inject_time
│   └── fixtures/                  (mới) 1–2 case RCAEval thu nhỏ, payload Alertmanager mẫu
│
├── web/                           (mới) Next.js 16 (pnpm), dashboard 2 vai SRE / team lead
│   ├── AGENTS.md                  hướng dẫn riêng cho Next.js
│   ├── app/ (login, incidents, incidents/[id], audit), components/, lib/api.ts
│   └── package.json, pnpm-lock.yaml
│
├── infra/                         (mới — chuyển từ ../infra, giữ nguyên cấu trúc)
│   ├── Makefile, README.md
│   ├── bootstrap/, helm/, dashboards/, scripts/
│   └── manifests/
│       ├── aiops/backend.yaml     (thay alert-sink.yaml) Deployment + Service aiops-backend:8000
│       └── namespaces/, boutique/, monitoring/, rbac/, chaos-examples/   (giữ)
│
├── data/                          (mới, gitignore) dữ liệu RCAEval tải về
├── scripts/
│   ├── log_*.py, setup*.sh, submit_log.py, _pyrun.*, check_docs.py   (giữ) hook AI-log
│   ├── download_rcaeval.sh        (mới)
│   ├── make_splits.py             (mới) sinh eval/splits/rcaeval.json từ cases.parquet
│   └── verify_audit_chain.py      (mới)
│
├── docs/
│   ├── guide/                     (giữ, KHÔNG sửa) sách của khóa học
│   ├── architecture_diagram.md    (mở rộng) vẽ lại theo kiến trúc thật
│   ├── project_structure.md       (mới) file này
│   └── g1/brief.md, g1/prd.md     (giữ)
│
├── presentation/                  (giữ) slide, video
└── .github/                       (giữ CODEOWNERS, hooks) workflows/ci.yml (mở rộng, xem §4)
```

---

## 2. Luồng phụ thuộc giữa các module

```text
api/  ──▶  agents/  ──▶  evidence/  ──▶  datasources/
  │          │  │
  │          │  └──▶ services/llm.py, services/vector_store.py
  │          └──▶ hitl/ (qua human_review_node, chỉ để TẠO đề xuất)
  └──▶  hitl/  ──▶  services/k8s.py (executor), hitl/audit.py
```

Luật import (nên kiểm bằng một test đơn giản):

1. `agents/` không import `api/`.
2. `hitl/` và `evidence/` không import `services/llm.py` hay LangChain: không có LLM trong policy và tầng bằng chứng.
3. Chỉ `hitl/executor.py` được dùng kubeconfig của SA `remediation-executor`; chỉ `services/chaos.py` dùng SA `chaos-injector`; mọi chỗ khác dùng `rca-reader`.
4. `datasources/replay.py` là nơi duy nhất đọc file RCAEval, và không trả ra `inject_time` hay đáp án.

---

## 3. Bảng ánh xạ chức năng → module

| # | Chức năng | Module chính |
|---|---|---|
| 1 | Gom alert thành incident | `evidence/grouping.py`, `api/alerts.py` |
| 2 | Điều tra chỉ đọc | `agents/tools/observability.py`, `datasources/` |
| 3 | RCA | `agents/`, `evidence/ranking.py`, `models/rca.py` |
| 4, 16, 17 | Đề xuất, dry-run, blast radius | `hitl/proposals.py`, `hitl/dry_run.py`, `hitl/blast_radius.py` |
| 5, 6 | Duyệt, SoD, thực thi | `hitl/policy.py`, `hitl/executor.py`, `api/proposals.py` |
| 7 | Audit bất biến | `hitl/audit.py`, `db/migrations/`, `scripts/verify_audit_chain.py` |
| 8 | Dashboard 2 vai | `web/`, `api/ws.py` |
| 9 | Post-mortem | `services/postmortem.py` |
| 10 | Mock PagerDuty | `services/pagerduty.py`, `api/alerts.py` |
| 11 | Langfuse | `services/tracing.py`, `services/llm.py` |
| 12, 23 | Benchmark, ablation | `eval/bench/`, `eval/splits/` |
| 13 | Đo live | `eval/live/` |
| 18, 20 | RAG, memory từ chối | `knowledge/`, `services/vector_store.py`, `agents/tools/knowledge.py` |
| 19 | Self-consistency | `agents/consensus.py` |
| 28 | Nút tiêm sự cố | `api/chaos.py`, `services/chaos.py` |

---

## 4. Thay đổi cấu hình đi kèm

- **`.gitignore`:** thêm `data/`, `infra/out/`, `web/node_modules/`, `web/.next/`.
- **`.dockerignore`:** thêm `web/`, `infra/`, `data/`, `tests/`. Giữ `eval/` bị loại như hiện tại. Image backend chỉ chứa `src/`, `prompts/`, `knowledge/`, `db/`.
- **`Makefile` (gốc):** giữ các target cũ (`run`, `test`, `lint`, `eval`…), thêm:
  - `bench-dev`, `bench-test`: chạy `eval/bench/run_bench.py --split dev|test`
  - `track-b`: `pytest tests/test_hitl -v`
  - `db-up`, `db-migrate`
  - `web-dev`, `web-build`: `cd web && pnpm …`
  - `infra-%`: chuyển tiếp sang `make -C infra %` (ví dụ `make infra-up`, `make infra-chaos-list`)
- **CI (`.github/workflows/ci.yml`):** giữ job `lint-and-test`, thêm job `web` (pnpm install, lint, build) và chạy `tests/test_hitl` như một bước riêng để thấy rõ Track B.
- **`infra/Makefile`:** `make push` vẫn rsync `infra/` lên `khuathieu-server:~/doan/infra`, không cần sửa vì đường dẫn là tương đối.

---

## 5. Thứ tự chuyển đổi gợi ý

1. Copy `../infra` vào `repo/infra/` (thư mục cha không phải git repo nên chỉ cần copy), thêm `infra/out/` vào `.gitignore`, commit riêng.
2. Tạo khung rỗng có `__init__.py` cho `datasources/`, `evidence/`, `hitl/`; cập nhật `.dockerignore`, `Makefile`. Chạy `make test` để chắc template vẫn xanh.
3. `eval/splits/` + `scripts/make_splits.py` (phải xong trước dòng prompt đầu tiên).
4. `datasources/replay.py` → `evidence/` → mở rộng `agents/` (bench chạy được trên Dev).
5. `hitl/` + `db/migrations/` + `tests/test_hitl/` → `api/` → `web/`.
6. Cập nhật `CLAUDE.md`, `PROJECT_CONTEXT.md`, `docs/architecture_diagram.md` cho khớp layout.
