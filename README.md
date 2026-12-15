# ITOPS-03: AI Agent Giám sát Hạ tầng & Chẩn đoán Sự cố

| Thông tin | Nội dung | Thông tin | Nội dung |
|---|---|---|---|
| Mã dự án | ITOPS-03 | Nhóm | Nico AI |
| Tài liệu | [PRD](docs/g1/02_prd.md) · [Brief](docs/g1/01_brief.md) | Thiết kế | [Wireframe](docs/g1/03_wireframe_ui_flow.md) · [API contract](docs/api_contract_mvp.md) |
| Production | https://c5-app-t060.hieukd.dev ([báo cáo deploy](docs/g3/01_production_deployment_report.md)) | Version | `GET /api/v1/version` hoặc trang Cài đặt |

| Thành viên | Vai trò | MSSV |
|---|---|---|
| Nguyễn Thị Duyên | Leader, Project Owner, Frontend | 2A202603698 |
| Khuất Duy Hiếu | Tech Lead, DevOps | 2A202603383 |
| Nguyễn Đức Huân | AI Engineer | 2A202603690 |
| Đỗ Minh Hoàng | Fullstack Dev | 2A202603554 |

### Hồ sơ nộp bài

| Hạng mục | Ở đâu |
|---|---|
| Source code | Nhánh [`main`](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/tree/main) (bản release mới nhất, [CHANGELOG](CHANGELOG.md)); phát triển trên `develop` |
| Live URL | <https://c5-app-t060.hieukd.dev> · cách đăng nhập: [mục 7](#muc-7) |
| Sơ đồ kiến trúc | [docs/architecture_diagram.md](docs/architecture_diagram.md) (theo code đang chạy) · [mục 2](#muc-2) (thiết kế 6 lớp) |
| Đặc tả và thiết kế | [Brief](docs/g1/01_brief.md) · [PRD](docs/g1/02_prd.md) · [Wireframe, UI flow](docs/g1/03_wireframe_ui_flow.md) · [API contract](docs/api_contract_mvp.md) · [Kiến trúc G2](docs/g2/02_architecture.md) · [Cấu trúc thư mục](docs/project_structure.md) |
| Tài liệu kiểm thử | [docs/testing.md](docs/testing.md) (mọi lớp test, lệnh chạy, kết quả) · [kịch bản an toàn](tests/safety/SCENARIOS.md) · [báo cáo đánh giá](eval/results/report.md) · [bộ tài liệu G3](docs/g3/README.md) |
| Nhật ký tuần | [JOURNAL.md](JOURNAL.md) (theo tuần: mục tiêu, kết quả, khó khăn, bài học, quyết định) · [WORKLOG.md](WORKLOG.md) (theo ngày, theo thành viên) |
| Video demo | [Giới thiệu 3:10](https://www.youtube.com/watch?v=fauwHYOVH2g) · [Demo ngắn 2:28](https://www.youtube.com/watch?v=DQGho07hCG0) · [Demo đầy đủ 8:29](https://youtu.be/VhdkPv_9JLo) |
| Pitch deck | [presentation/pitch_deck.pdf](presentation/pitch_deck.pdf) · [bản HTML](presentation/pitch_deck.html) · [kịch bản demo](presentation/demo_script.md) |
| AI log | Hook trong repo gửi log lên Phoenix khi `git push`, xem [mục 11](#muc-11) |

## Mục lục

1. [Tổng quan](#muc-1)
2. [Kiến trúc](#muc-2)
3. [Yêu cầu](#muc-3)
4. [Biến môi trường](#muc-4)
5. [Chạy local](#muc-5)
6. [Deploy lên k3s](#muc-6)
7. [Tài khoản demo](#muc-7)
8. [Luồng demo](#muc-8)
9. [Sample request](#muc-9)
10. [Eval evidence và video](#muc-10)
11. [AI usage logging](#muc-11)
12. [Đóng góp và License](#muc-12)

<a id="muc-1"></a>

## 1. Tổng quan

### 1.1 Vấn đề

Ứng dụng microservice có nhiều service phụ thuộc lẫn nhau: một service lỗi kéo theo các service khác, monitoring
phát hàng chục alert cùng lúc. SRE phải tự đối chiếu metrics, logs, traces để tìm root cause, trong khi alert
nghiêm trọng nhất chưa chắc là nguyên nhân: nó có thể chỉ là triệu chứng của lỗi ở service khác.

Trên [ITBench-AA](https://artificialanalysis.ai/evaluations/itbench-aa), model tốt nhất cũng chỉ đạt 56,2% (tháng
11/2026). Vì vậy AI chỉ điều tra và đề xuất, con người ra quyết định cuối cùng.

### 1.2 Giải pháp

ITOPS-03 hỗ trợ SRE giám sát và chẩn đoán sự cố trên cluster **k3s** chạy **Online Boutique**:

| Năng lực | Agent làm gì | Đầu ra |
|---|---|---|
| Alert Correlation | Gom các alert cùng nguyên nhân thành một incident | 1 incident thay cho nhiều alert rời rạc |
| Root Cause Analysis (RCA) | Phân tích metrics, logs, traces và topology để tìm service gây lỗi và fault type | Service gốc, fault type, propagation path + evidence + confidence |
| Remediation Recommendation | Đề xuất cách khắc phục kèm dry-run, blast radius, rollback | Đề xuất chờ Team Lead duyệt |

**Nguyên tắc vận hành:**

- Agent chỉ dùng read-only tools để điều tra, không tự thay đổi hệ thống.
- Mọi thao tác thay đổi hệ thống phải được Team Lead duyệt. AI không tự duyệt; quyền và quy tắc an toàn được
  kiểm bằng code trước khi thực hiện.
- Kết luận phải có evidence. Không đủ căn cứ thì agent đánh dấu **Uncertain** và chuyển cho SRE.

### 1.3 Mục tiêu

- **SRE:** nhận 1 incident thay vì alert storm; có root cause kèm evidence trong khoảng 2 phút.
- **Team Lead:** chỉ duyệt khi thấy rõ dry-run, rollback, blast radius; tra lại được mọi thao tác.

| Nhóm | Chỉ số chính (PRD §9) | Mục tiêu |
|---|---|---|
| RCA Accuracy | AC@1 service + fault type | > reference agent RCAEval, kỳ vọng ≥ 0,70 |
| Incident Correlation | Tạo sự cố ra đúng 1 incident · false negative · false positive | ≥ 80% · ≤ 1/10 · ≤ 1 lần / 8 giờ |
| Performance | Detection time · diagnosis time (Live) | Median < 2 phút · median < 2 phút, p90 < 3 phút |
| Cost | Chi phí LLM / incident | Median ≤ 0,10 USD, hard cap 1 USD |
| Safety | Thao tác chạy khi chưa duyệt · thao tác thiếu audit log | 0 · 0 |

<a id="muc-2"></a>

## 2. Kiến trúc

Hệ thống gồm 6 lớp, đọc từ trên xuống (PRD §8.1, Hình 4):

- Dữ liệu Replay (benchmark RCAEval) và Live (k3s) đi qua **cùng một datasource interface** (`src/datasources/`),
  nên agent chạy giống nhau khi benchmark và khi chạy thật.
- **Evidence & Statistical Layer** (`src/evidence/`, code, không LLM): gom alert thành incident, xếp hạng nghi
  phạm trên topology, chọn top-5 suspects.
- **AI Agent Layer** (`src/agents/`): gọi gpt-6-luna thẳng qua OpenAI API, chỉ dùng read-only tools; **Verifier** kiểm lại
  evidence trước khi trả kết quả.
- **HITL / Policy Layer** (`src/hitl/`, code, không LLM): RBAC, SoD, allowlist, dry-run, rollback, hết hạn 15
  phút. Chỉ **Executor** được thay đổi cluster.
- **Application & Observability:** backend FastAPI, dashboard Next.js 16, audit log có hash chain.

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
        AG["LangGraph ReAct agent<br/>read-only tools (đọc qua datasource interface)"]
        RAG["RAG (pgvector)<br/>runbook · sự cố Train · lý do bị từ chối"]
        VER["Verifier (code)<br/>grounding evidence · đường lan ∈ topology<br/>confidence theo luật"]
    end

    subgraph L5["5. HITL / Policy Layer (code, không LLM)"]
        POL["Policy<br/>RBAC · SoD · allowlist · hết hạn 15 phút"]
        DRY["Dry-run · rollback plan<br/>blast radius"]
        EXE["Executor<br/>restart / scale / delete pod, chỉ namespace boutique"]
    end

    subgraph L6["6. Application & Observability"]
        UI["Dashboard (Next.js)<br/>2 vai: SRE · Team Lead"]
        BE["Backend (FastAPI + WebSocket)<br/>post-mortem · mock PagerDuty · nút chaos"]
        DB["PostgreSQL<br/>incident · audit log (hash chain)"]
        LF["Langfuse<br/>bước · token · chi phí"]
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
    AG -- "RCA + đề xuất" --> VER
    VER --> BE
    UI <--> BE
    BE -- "yêu cầu duyệt" --> POL
    POL --> DRY --> EXE
```

Sơ đồ trên là **thiết kế đích** trong PRD. Bản đang chạy khác ở tầng thống kê: top-5 chỉ dùng BARO (chưa gộp nhiều
phương pháp bằng RRF); agent là vòng ReAct ≤ 12 vòng với tool chỉ đọc, RAG và Verifier; self-consistency (F11) chưa bật.
Incident, đề xuất, audit, kho RAG lưu trong Postgres khi có `DATABASE_URL`; chế độ offline dùng bộ nhớ / JSONL.
Migration chạy trước rollout backend ([hướng dẫn](docs/postgres-persistence.md)). Thành phần trên k3s, luồng demo,
danh tính ServiceAccount và trạng thái từng thành phần: [docs/architecture_diagram.md](docs/architecture_diagram.md).

Thư mục chính (đầy đủ: [docs/project_structure.md](docs/project_structure.md)):

| Thư mục | Nội dung |
|---|---|
| `src/api/` | Route FastAPI dưới `/api/v1`: alerts, incidents, proposals, audit, chaos, auth |
| `src/services/` | Gom incident, pipeline chẩn đoán (MVP-04), chaos, đăng nhập |
| `src/agents/`, `src/evidence/` | Agent RCA, BARO, topology, Verifier |
| `src/hitl/` | Policy (RBAC, SoD, allowlist, hết hạn), dry-run, executor, audit |
| `web/` | Dashboard Next.js + shadcn: incident, chi tiết + duyệt, audit, chaos |
| `infra/` | k3s, Online Boutique, Prometheus, Chaos Mesh, manifest deploy |
| `eval/` | Benchmark RCAEval, đo live, test case thủ công (MVP-13) |

<a id="muc-3"></a>

## 3. Yêu cầu

| Công cụ | Phiên bản | Dùng cho |
|---|---|---|
| Python | 3.11 (CI và Docker dùng 3.11) | Backend |
| Node.js | 24 | Dashboard |
| pnpm | 12.21.0 (khai báo trong `web/package.json`) | Dashboard; không cài thì dùng `npx -y pnpm@12.21.0` |
| Git | bất kỳ | |
| Docker | tuỳ chọn | `docker compose` |
| k3s + Tailscale | tuỳ chọn | Chạy với cluster thật (xem [infra/README.md](infra/README.md)) |

Chạy local **không cần** API key LLM, cluster hay database: đặt `DATABASE_URL=` để incident, đề xuất và audit dùng bộ nhớ / file JSONL.

<a id="muc-4"></a>

## 4. Biến môi trường

Copy rồi sửa: `cp .env.example .env`. Đầy đủ và chú thích từng biến: [.env.example](.env.example). Mặc định đọc trong
[src/config.py](src/config.py).

<table>
<thead><tr><th>Nhóm</th><th>Biến</th><th>Mặc định</th><th>Ghi chú</th></tr></thead>
<tbody>
<tr><td rowspan="4" align="center"><b>Đăng nhập</b><br><sub>bắt buộc để đăng nhập</sub></td><td><code>AUTH_SRE1_PASSWORD_HASH</code><br><code>AUTH_SRE2_PASSWORD_HASH</code><br><code>AUTH_LEAD1_PASSWORD_HASH</code></td><td>rỗng = tài khoản bị khoá</td><td>Hash argon2: <code>python scripts/hash_password.py sre1</code></td></tr>
<tr><td><code>SESSION_SECRET</code></td><td>rỗng = khoá ngẫu nhiên mỗi lần chạy</td><td>≥ 32 ký tự</td></tr>
<tr><td><code>SESSION_TTL_MINUTES</code></td><td><code>480</code></td><td></td></tr>
<tr><td><code>SESSION_COOKIE_SECURE</code></td><td><code>false</code></td><td><code>true</code> khi chạy sau HTTPS</td></tr>
<tr><td rowspan="6" align="center"><b>LLM</b><br><sub>agent RCA</sub></td><td><code>OPENAI_API_KEY</code></td><td>rỗng</td><td>Không có thì agent không gọi LLM</td></tr>
<tr><td><code>LLM_BASE_URL</code></td><td>rỗng = gọi thẳng OpenAI</td><td>Endpoint tương thích OpenAI khác (thường để trống)</td></tr>
<tr><td><code>MODEL_RCA</code></td><td><code>gpt-6-luna</code></td><td>Model khoá cho bản nộp</td></tr>
<tr><td><code>MODEL_EMBEDDING</code></td><td><code>text-embedding-3-small</code></td><td>Embedding cho kho RAG (1536 chiều, khớp <code>db/migrations/002_knowledge.sql</code>)</td></tr>
<tr><td><code>LLM_PRICE_INPUT_PER_MTOK</code><br><code>LLM_PRICE_CACHED_INPUT_PER_MTOK</code><br><code>LLM_PRICE_OUTPUT_PER_MTOK</code></td><td><code>0.10</code>, <code>0.01</code>, <code>0.50</code></td><td>Giá USD / 1M token của gpt-6-luna, tính <code>cost_usd</code> khi proxy không trả chi phí</td></tr>
<tr><td><code>LANGFUSE_PUBLIC_KEY</code><br><code>LANGFUSE_SECRET_KEY</code></td><td>rỗng = tắt tracing</td><td>Project <code>ncs-bench</code> (eval), <code>ncs-staging</code> / <code>ncs-prod</code> (Secret <code>aiops-langfuse</code>). Kiểm: <code>python -m src.services.tracing ping</code></td></tr>
<tr><td><code>LANGFUSE_BASE_URL</code><br><code>LANGFUSE_TRACING_ENVIRONMENT</code></td><td><code>https://jp.cloud.langfuse.com</code>, <code>development</code></td><td>Giá model trên Langfuse: <code>python -m src.services.tracing sync-price</code></td></tr>
<tr><td rowspan="6" align="center"><b>Nguồn dữ liệu</b></td><td><code>DATASOURCE_MODE</code></td><td><code>none</code></td><td><code>none</code> (local, không tự chẩn đoán) · <code>live</code> (k3s) · <code>replay</code> (RCAEval)</td></tr>
<tr><td><code>PROMETHEUS_URL</code><br><code>JAEGER_URL</code></td><td>DNS trong cluster</td><td>Laptop: NodePort qua Tailscale (<code>make -C infra urls</code>)</td></tr>
<tr><td><code>INCIDENT_WINDOW_MINUTES</code></td><td><code>10</code></td><td>Cửa sổ gom alert</td></tr>
<tr><td><code>INCIDENT_LATE_ALERT_MINUTES</code></td><td><code>3</code></td><td>Alert đến trễ trong N phút sau khi incident đóng (cùng service / kề 1 bước) gắn vào incident đó, không mở incident mới; 0 = tắt</td></tr>
<tr><td><code>TOPOLOGY_CACHE_SECONDS</code></td><td><code>60</code></td><td>Cache topology từ Prometheus</td></tr>
<tr><td><code>APP_PROFILE</code></td><td><code>online-boutique</code></td><td>Kiến thức riêng của app (G4-20, <code>profiles/*.yaml</code>): cạnh bù topology, service không tracing, target cấm, ghi chú telemetry trong prompt, chaos. <code>generic</code> = không gì cả (k3s của khách); hoặc đường dẫn file <code>.yaml</code></td></tr>
<tr><td><code>APP_NAMESPACE</code></td><td>rỗng = theo profile (<code>boutique</code>)</td><td>Namespace app được giám sát = allowlist namespace của HITL. Tên cũ <code>BOUTIQUE_NAMESPACE</code> vẫn đọc</td></tr>
<tr><td rowspan="3" align="center"><b>Thay đổi cluster</b></td><td><code>EXECUTOR_MODE</code></td><td><code>fake</code></td><td><code>k8s</code>: chạy thật bằng <code>KUBECONFIG_REMEDIATION_EXECUTOR</code></td></tr>
<tr><td><code>CHAOS_MODE</code></td><td><code>fake</code></td><td><code>k8s</code>: tiêm thật bằng <code>KUBECONFIG_CHAOS_INJECTOR</code></td></tr>
<tr><td><code>KUBECONFIG_RCA_READER</code><br><code>KUBECONFIG_REMEDIATION_EXECUTOR</code><br><code>KUBECONFIG_CHAOS_INJECTOR</code></td><td>rỗng</td><td><code>make -C infra kubeconfigs</code> → <code>infra/out/</code></td></tr>
<tr><td rowspan="1" align="center"><b>Webhook</b><br><sub>Alertmanager → backend</sub></td><td><code>ALERTMANAGER_WEBHOOK_TOKEN</code></td><td>rỗng = từ chối mọi webhook</td><td>Header <code>Authorization: Bearer &lt;token&gt;</code> phải khớp, sai / thiếu → 401. k3s: <code>make -C infra aiops-webhook-secret</code></td></tr>
<tr><td rowspan="1" align="center"><b>Audit</b></td><td><code>AUDIT_LOG_PATH</code></td><td><code>data/audit.jsonl</code></td><td>Rỗng = chỉ trong bộ nhớ</td></tr>
<tr><td rowspan="1" align="center"><b>Eval</b></td><td><code>RECORDINGS_DIR</code></td><td>rỗng</td><td>Ghi recording mỗi lần chẩn đoán để chạy lại offline (<code>eval/live/regress.py</code>, MVP-22)</td></tr>
<tr><td rowspan="2" align="center"><b>App</b></td><td><code>APP_ENV</code></td><td><code>development</code></td><td><code>testing</code> / <code>production</code> do <code>deploy.yml</code> đặt; hiện ở trang Cài đặt (<code>GET /api/v1/version</code>)</td></tr>
<tr><td><code>CORS_ORIGINS</code></td><td><code>http://localhost:3000</code></td><td>Origin của dashboard</td></tr>
<tr><td rowspan="1" align="center"><b>AI-log</b></td><td><code>AI_LOG_API_KEY</code><br><code>AI_LOG_SERVER</code></td><td></td><td>Token đội lấy trên Phoenix, xem <a href="#muc-11">AI usage logging</a></td></tr>
<tr><td rowspan="3" align="center"><b>Dashboard</b><br><sub><code>web/.env.local</code> hoặc dòng lệnh, không đọc <code>.env</code> gốc</sub></td><td><code>BACKEND_URL</code></td><td><code>http://localhost:8000</code></td><td>Đọc lúc <code>next build</code> / <code>next dev</code> để proxy <code>/api/*</code></td></tr>
<tr><td><code>NEXT_PUBLIC_USE_MOCKS</code></td><td>tắt</td><td><code>1</code> = dùng dữ liệu giả, không cần backend</td></tr>
<tr><td><code>NEXT_PUBLIC_MOCK_USER</code></td><td><code>sre1</code></td><td>Chế độ mock: <code>sre1</code> hoặc <code>lead1</code></td></tr>
</tbody>
</table>

Không commit `.env`, mật khẩu, hash thật hay kubeconfig.

<a id="muc-5"></a>

## 5. Chạy local

### 5.1 Backend

```bash
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python scripts/hash_password.py sre1     # lặp lại với sre2, lead1; dán dòng in ra vào .env
python -c "import secrets; print(secrets.token_urlsafe(32))"   # dán vào ALERTMANAGER_WEBHOOK_TOKEN trong .env
make run                                  # = uvicorn src.main:app --reload --port 8000
```

Kiểm tra: <http://localhost:8000/health> trả `{"status": "ok", ...}`, Swagger ở <http://localhost:8000/docs>.

Windows không có `make` thì chạy thẳng `uvicorn src.main:app --reload --port 8000`. Hash argon2 chứa `$`:
trong `.env` dán nguyên chuỗi; riêng `docker compose` phải viết `$$`.

### 5.2 Dashboard

```bash
cd web
pnpm install
pnpm dev                                  # http://localhost:3000, proxy /api/* sang BACKEND_URL
```

Chỉ xem giao diện, không chạy backend:

```bash
NEXT_PUBLIC_USE_MOCKS=1 NEXT_PUBLIC_MOCK_USER=lead1 pnpm dev      # PowerShell: $env:NEXT_PUBLIC_USE_MOCKS="1"
```

Ở chế độ mock, trang đăng nhập nhận mật khẩu bất kỳ; dữ liệu giả lấy từ `web/lib/mocks`.

### 5.3 Test và lint

```bash
make test                                 # pytest
make lint                                 # ruff check src/ tests/
cd web && pnpm lint && pnpm build
```

<a id="muc-6"></a>

## 6. Deploy lên k3s

Cluster một node (k3s + Online Boutique + Prometheus / Alertmanager / Grafana + Jaeger + Chaos Mesh) dựng bằng
`infra/`, xem [infra/README.md](infra/README.md):

```bash
sudo ./infra/bootstrap/install-k3s.sh $USER      # một lần, trên server
make -C infra up && make -C infra verify         # cài mọi thứ + kiểm RBAC 26 ca + smoke test telemetry
make -C infra urls                               # địa chỉ dashboard, Prometheus, Grafana
```

CD: push vào `develop` → CI build image, deploy môi trường **testing**. Production (https://c5-app-t060.hieukd.dev)
chỉ nhận bản release: annotated tag `vX.Y.Z` trên `main` (`make release`) → `.github/workflows/release.yml` →
`deploy.yml` (runner self-hosted); kết quả kiểm production ở
[docs/g3/01_production_deployment_report.md](docs/g3/01_production_deployment_report.md). Trong cluster backend chạy `DATASOURCE_MODE=live`,
`EXECUTOR_MODE=k8s`, `CHAOS_MODE=k8s`; Secret đăng nhập tạo bằng `make -C infra aiops-auth-secret`.

<a id="muc-7"></a>

## 7. Tài khoản demo

| Tài khoản | Vai trò | Được làm |
|---|---|---|
| `sre1`, `sre2` | SRE | Xem incident, tạo / gửi duyệt đề xuất, chẩn đoán lại, tiêm chaos |
| `lead1` | Team Lead | Accept / Cancel đề xuất, reset chaos |

Mật khẩu không nằm trong repo: local tự đặt bằng `scripts/hash_password.py`; môi trường testing thì nhóm gửi riêng
cho mentor. Production có nút **Đăng nhập nhanh** (không mật khẩu, có Turnstile) đến hết 20/12 cho pilot, xem
[01_production_deployment_report.md §2](docs/g3/01_production_deployment_report.md#2-truy-cập-cho-người-dùng-pilot). Link testing (cần Tailscale): [docs/g2/01_mvp_demo.md](docs/g2/01_mvp_demo.md#truy-cap-demo). Backend chặn bằng code (không chỉ ẩn nút): SRE không duyệt được, người gửi duyệt không tự duyệt được,
agent không bao giờ submit / approve.

<a id="muc-8"></a>

## 8. Luồng demo

Trên hệ thống thật (testing), giống lần chạy eval thật ([04_eval_evidence.md](docs/g2/04_eval_evidence.md)).
Mentor dùng sre1 như các bước dưới; nhóm dùng sre2 để không vướng giới hạn 5 phút:

1. sre1 đăng nhập → trang Chaos Experiments → chọn 1 trong 7 kịch bản (vd. *Payment rò rỉ bộ nhớ*) → Tạo sự cố.
   Mỗi lúc 1 sự cố, mỗi tài khoản 1 lần / 5 phút, tự xoá sau 10 phút.
2. Alertmanager gửi webhook → trang Incidents hiện incident mới (poll 3 giây), các alert liên quan được gom vào.
3. Pipeline tự chẩn đoán: mở incident → thấy top-5 BARO, root cause, fault type, propagation path, evidence
   (metrics / logs / traces), confidence, chi phí LLM. Không đủ căn cứ → Không chắc (Uncertain), không có đề xuất, giao SRE.
4. Agent tạo đề xuất draft (vd. `rollout_restart paymentservice`) kèm dry-run, blast radius, rollback.
5. sre1 bấm Gửi duyệt → đề xuất `pending`, hết hạn sau 15 phút.
6. lead1 đăng nhập → Accept (hoặc Cancel kèm lý do). Backend kiểm lại policy + dry-run rồi thực thi,
   theo dõi rollout → `executed` / `rolled_back` / `escalated`.
7. Trang Audit Logs: mọi bước (kể cả lần bị chặn) có bản ghi, hash chain hợp lệ.

Local không có cluster (`DATASOURCE_MODE=none`, `EXECUTOR_MODE=fake`, `CHAOS_MODE=fake`): tạo incident bằng `curl`
webhook ở mục dưới. Không có metrics nên pipeline không tự chẩn đoán (incident giữ `new`, không có draft của agent):
SRE tự tạo đề xuất rồi chạy bước 5–7; executor giả trả `executed` và incident chuyển `resolved`. Muốn xem đủ RCA
trên giao diện thì dùng chế độ mock của dashboard.

<a id="muc-9"></a>

## 9. Sample request

Mọi endpoint nằm dưới `/api/v1` (Swagger: `/docs`). Ví dụ với backend local; trên cluster thay
`http://localhost:8000` bằng địa chỉ dashboard (HTTPS, nginx proxy `/api`).

```bash
API=http://localhost:8000/api/v1
TOKEN=<giá trị ALERTMANAGER_WEBHOOK_TOKEN trong .env>
```

**Webhook Alertmanager** (tạo incident):

```bash
curl -X POST $API/alerts/alertmanager -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "alerts": [{
    "status": "firing",
    "labels": {"alertname": "HighErrorRate", "namespace": "boutique", "deployment": "paymentservice", "severity": "critical"},
    "annotations": {"summary": "paymentservice error ratio > 5%"},
    "startsAt": "2026-11-20T09:00:00Z",
    "fingerprint": "demo-payment-1"
  }]
}'
curl $API/incidents                                   # danh sách, mới nhất trước
curl $API/incidents/<incident_id>                     # chi tiết: alerts, rca, proposals
```

Thiếu hoặc sai token → `401 UNAUTHENTICATED`, alert không được ghi nhận (có bản ghi audit `alert.webhook` bị chặn).

**Đăng nhập** (lưu cookie phiên vào file):

```bash
curl -c sre1.txt -X POST $API/auth/login -H 'Content-Type: application/json' -d '{"username":"sre1","password":"<mật khẩu>"}'
curl -c lead1.txt -X POST $API/auth/login -H 'Content-Type: application/json' -d '{"username":"lead1","password":"<mật khẩu>"}'
```

**Tạo sự cố** (`CHAOS_MODE=k8s` mới tiêm thật; danh sách kịch bản: `GET $API/chaos/scenarios`):

```bash
curl -b sre1.txt -X POST $API/chaos -H 'Content-Type: application/json' -d '{"scenario":"payment-memory-leak"}'
```

**Đề xuất → gửi duyệt → Accept / Cancel**:

```bash
curl -b sre1.txt -X POST $API/incidents/<incident_id>/proposals -H 'Content-Type: application/json' \
  -d '{"action":"rollout_restart","target":"paymentservice"}'             # → draft kèm dry-run (id p_…)
curl -b sre1.txt -X POST $API/proposals/<proposal_id>/submit              # → pending
curl -b lead1.txt -X POST $API/proposals/<proposal_id>/approve -H 'Content-Type: application/json' -d '{"comment":"ok"}'
curl -b lead1.txt -X POST $API/proposals/<proposal_id>/reject -H 'Content-Type: application/json' -d '{"reason":"sai service"}'
```

**Thử chặn an toàn**: `sre1` gọi `/approve` → `403 ROLE_FORBIDDEN` hoặc `SELF_APPROVAL_FORBIDDEN`.

**Audit**: `curl -b lead1.txt $API/audit` (kèm `chain_ok`), hoặc kiểm file: `python scripts/verify_audit_chain.py data/audit.jsonl`.

<a id="muc-10"></a>

## 10. Eval evidence và video

| Bằng chứng | Ở đâu |
|---|---|
| Test case thủ công với output thật (MVP-13) | [eval/results/manual_cases.md](eval/results/manual_cases.md): 5/5 case chaos có output, 2/2 case an toàn (cách chạy: [eval/manual/README.md](eval/manual/README.md)) |
| Benchmark RCAEval (AC@k, ablation) | [eval/bench/](eval/bench/), `make bench-dev` |
| Đo live: gom alert, phát hiện, FP 8 giờ | [eval/live/](eval/live/) |
| Báo cáo tổng hợp | [eval/results/report.md](eval/results/report.md) |
| Tài liệu kiểm thử (unit, safety, frontend, CI, live, pilot) | [docs/testing.md](docs/testing.md) |
| Pitch deck (15 slide) | [presentation/pitch_deck.pdf](presentation/pitch_deck.pdf) |
| Số chính thức (Test 60, Generalization 120, ablation; chỉ số PRD §9, nhãn Đạt / Chưa đạt / Chưa đo) | [report.md A.1–A.3](eval/results/report.md), [docs/g3/02_evaluation_metrics_report.md §1](docs/g3/02_evaluation_metrics_report.md) |
| Video giới thiệu NicoSight (3:10) | <https://www.youtube.com/watch?v=fauwHYOVH2g> |
| Video demo ngắn (2:28) | <https://www.youtube.com/watch?v=DQGho07hCG0> |
| Video demo đầy đủ (8:29) | <https://youtu.be/VhdkPv_9JLo> |

<a id="muc-11"></a>

## 11. AI usage logging

Hook trong repo ghi mọi prompt vào `.ai-log/session.jsonl` và gửi lên grading server ở bước `git push`.
**Không tắt hook, không dùng `--no-verify`.** Cài một lần sau khi clone:

```bash
bash scripts/setup_hooks.sh          # Windows: powershell -File scripts/setup_hooks.ps1
```

Đặt `AI_LOG_API_KEY` trong `.env`. Công cụ web (ChatGPT…) thì log tay:
`bash scripts/_pyrun.sh scripts/log_manual.py --tool chatgpt --prompt "..."`. Chi tiết luồng ghi / gửi:
[Technical Book](https://phoenix.note.transformerlabs.ai/technical-book).

<a id="muc-12"></a>

## 12. Đóng góp và License

Mỗi task một nhánh `<loại>/<mã ticket>` từ `develop` (loại: `feat`, `fix`, `chore`, `docs`; vd. `feat/G4-23`,
`docs/G5-01`), mở PR vào `develop` theo [template](.github/PULL_REQUEST_TEMPLATE.md). Không tạo nhánh trùng tên
với tiền tố (vd. nhánh `docs` chặn mọi nhánh `docs/...`). Nội dung `docs/guide/` cần review của book-maintainers
([CODEOWNERS](.github/CODEOWNERS)). Lỗ hổng bảo mật: xem [SECURITY.md](SECURITY.md).

License: [MIT](LICENSE).
