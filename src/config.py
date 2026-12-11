from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, AwareDatetime, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    # Môi trường deploy (G4-18): deploy.yml đặt theo GitHub environment, chỉ có testing (khuathieu-server,
    # k3s-docker) và production (doan-prod). development = máy dev, test = pytest / CI.
    app_env: Literal["development", "testing", "production", "test"] = "development"
    cors_origins: str = "http://localhost:3000"
    # Phiên bản đang chạy. APP_VERSION do deploy.yml đặt (vX.Y.Z trên production, sha-<commit> trên testing);
    # GIT_SHA, GIT_COMMIT_DATE (ISO 8601) nướng vào image lúc build (Dockerfile ARG). Máy dev: "dev" / "unknown" / "".
    app_version: str = "dev"
    git_sha: str = "unknown"
    git_commit_date: str = ""

    # OpenAI API key: dùng chung cho agent RCA, agent chat, embedding RAG. Rỗng = stub, không gọi mạng.
    openai_api_key: str = ""
    # Cascade model của template (src/services/llm.py): không đường chạy nào của app dùng (eval/run_eval.py không còn
    # judge LLM từ G4-22, chấm bằng bộ chấm tất định). Agent chat (G5-06)
    # và agent RCA đều chạy model_rca (gpt-6-luna) qua src/agents/llm_client.py.
    model_classify: str = "gpt-4o-mini"  # cheap: classify / route / quyết định tool
    model_generate: str = "gpt-4o"  # strong: sinh câu trả lời cuối
    model_judge: str = "gpt-4o-mini"  # judge: khác model_generate mặc định
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)

    # Agent RCA (MVP-03): gpt-6-luna gọi thẳng OpenAI API (không dùng LiteLLM: G3-25 đã hủy 25/11).
    # LLM_BASE_URL rỗng = api.openai.com; chỉ đặt khi cần endpoint tương thích OpenAI khác.
    # Không có OPENAI_API_KEY → agent dùng stub.
    llm_base_url: str = ""
    model_rca: str = "gpt-6-luna"
    # G7-06: số lần OpenAI SDK thử lại lỗi tạm thời (408/409/429/5xx, mất kết nối, timeout) cho chat completion và
    # embedding; SDK tự backoff hàm mũ (0.5 → 8 s, có jitter, theo Retry-After). Không fallback sang model khác: hết
    # lượt thì lỗi lên như cũ (diagnose → uncertain/error hoặc timeout). Timeout tổng của diagnose() / chat không đổi.
    llm_max_retries: int = Field(default=5, ge=0, le=10)
    # Thí nghiệm 06/12: mức suy luận của agent RCA ("" = mặc định của model, như trước; none | low | medium | high).
    llm_reasoning_effort: str = ""
    # Thí nghiệm 06/12: investigator react lấy fault_type theo gợi ý thống kê (G4-11) của service gốc khi có (mặc định tắt).
    diagnose_fault_hint_guard: bool = False
    # Chèn quy tắc gợi ý thống kê của prompt single (G4-11) vào prompt react. Bật từ 06/12 (chốt freeze: react + RAG + A;
    # Dev react 0.625 → 0.717 service + fault, JOURNAL). Tắt = prompt react cũ.
    diagnose_react_hint_rule: bool = True
    # Giá USD / 1M token của gpt-6-luna (G3-24, sửa giá G3-10). Backend tự tính cost từ usage.
    # Input = token input KHÔNG cache; token đọc từ cache tính theo giá cached. Cùng bảng giá được khai báo
    # vào Langfuse (`python -m src.services.tracing sync-price`) để cost trên Langfuse = cost backend.
    # Giá ghi vào prompt cache (0.125 / 30 phút, 0.25 / 12 giờ) chưa tính: API không trả số token ghi cache riêng.
    llm_price_input_per_mtok: float = Field(default=0.10, ge=0)
    llm_price_cached_input_per_mtok: float = Field(default=0.01, ge=0)
    llm_price_output_per_mtok: float = Field(default=0.50, ge=0)
    # G4-02: investigator của chẩn đoán. react = vòng ReAct có giới hạn (tool chỉ đọc + RAG), mặc định từ 27/11 (so sánh
    # 30 case Dev, JOURNAL); single = code thu bằng chứng + 1 lời gọi LLM (đường lùi). Giao thức tool: json | native
    # (native chưa chạy với gpt-6-luna: chat completions từ chối tools khi bật reasoning).
    diagnose_investigator: Literal["single", "react"] = "react"
    diagnose_tool_protocol: Literal["json", "native"] = "json"

    # RAG (G4-06, F9): embedding OpenAI text-embedding-3-small, 1536 chiều (khớp cột vector(1536) của
    # db/migrations/002_knowledge.sql). Dùng chung OPENAI_API_KEY / LLM_BASE_URL. Không có key → RAG tìm theo
    # từ khoá (tsvector), không gọi mạng. Giá USD / 1M token input, cộng vào chi phí mỗi incident.
    model_embedding: str = "text-embedding-3-small"
    llm_price_embedding_per_mtok: float = Field(default=0.02, ge=0)
    # G4-08: bật / tắt RAG trong chẩn đoán (ablation F9, so sánh trên Dev). Tắt → prompt không có tri thức tham khảo.
    rag_enabled: bool = True

    # Langfuse Cloud (G3-10): thiếu một trong hai key → tắt tracing, agent vẫn chạy. Mỗi môi trường một
    # project: ncs-bench (eval offline, .env), ncs-staging / ncs-prod (k3s, Secret aiops-langfuse).
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://jp.cloud.langfuse.com"
    langfuse_tracing_environment: str = "development"

    # Agent chat chỉ đọc (G5-06, PRD E.8; chat_graph.py, trang "Trợ lý AI"). Agent RCA dùng DiagnoseConfig.
    agent_max_iterations: int = Field(default=6, ge=1, le=20)  # số vòng gọi tool tối đa mỗi câu hỏi
    chat_budget_usd: float = Field(default=0.05, ge=0)  # trần chi phí LLM mỗi câu hỏi; chạm trần → trả lời một phần
    chat_timeout_s: float = Field(default=90.0, gt=0)  # thời gian tối đa mỗi câu hỏi
    chat_window_minutes: int = Field(default=60, ge=5, le=360)  # cửa sổ telemetry mặc định của tool chat
    # số lượt hỏi / đáp trước đưa lại cho LLM; G6-12: đọc từ lịch sử chat lưu trong Postgres (bảng chat_turns)
    chat_history_turns: int = Field(default=6, ge=0, le=20)
    # G5-11: số câu hỏi tối đa mỗi người / 60 giây (cửa sổ trượt, chung cho /chat và /chat/stream); vượt → 429
    # RATE_LIMITED + Retry-After. Đếm trong bộ nhớ tiến trình (backend replicas: 1). 0 = tắt.
    chat_rate_per_min: int = Field(default=10, ge=0, le=600)
    # G5-15: trần chi phí chat mỗi người mỗi ngày (USD, cộng `cost_usd` component `chat` trong sổ `llm_usage`, "ngày"
    # theo giờ UTC+FINOPS_UTC_OFFSET_HOURS). Đã tiêu >= trần → 429 RATE_LIMITED tới 0 giờ hôm sau. Không áp dụng cho RCA.
    # 0 = tắt.
    chat_daily_budget_usd: float = Field(default=0.5, ge=0)

    # FinOps (G5-02, PRD E.9): sổ chi phí `llm_usage`, `GET /finops/summary`. Ngân sách ngày chỉ để so sánh trên
    # dashboard, không chặn RCA (RCA giữ trần 1 USD / incident). "Ngày" tính theo giờ địa phương UTC+offset.
    llm_daily_budget_usd: float = Field(default=2.0, ge=0)
    finops_utc_offset_hours: int = Field(default=7, ge=-12, le=14)

    # Database (G3-09): PostgreSQL 16 + pgvector, postgresql://<role>@<host>:5432/aiops. Rỗng = không dùng DB.
    # Backend chạy bằng role aiops_runtime (k3s: Secret aiops-db; local: docker compose, make db-up).
    database_url: str = ""

    # ---- Nguồn dữ liệu ----
    # none: không topology (gom alert chỉ theo thời gian); live: k3s; replay: RCAEval.
    datasource_mode: Literal["none", "live", "replay"] = "none"

    # ---- Live datasource (k3s) ----
    # Mặc định là DNS trong cluster; chạy trên laptop thì trỏ NodePort qua Tailscale.
    prometheus_url: str = "http://kps-prometheus.monitoring.svc.cluster.local:9090"
    jaeger_url: str = "http://jaeger.monitoring.svc.cluster.local:16686"
    # App profile (G4-20): kiến thức riêng của app được giám sát (src/app_profile.py, profiles/*.yaml).
    # Tên profile (online-boutique | generic) hoặc đường dẫn file .yaml.
    app_profile: str = "online-boutique"
    # Namespace app được giám sát = allowlist namespace của HITL. Rỗng = lấy theo profile. Tên cũ BOUTIQUE_NAMESPACE
    # vẫn đọc (manifest và image cũ dùng tên này).
    app_namespace: str = Field(default="", validation_alias=AliasChoices("APP_NAMESPACE", "BOUTIQUE_NAMESPACE", "app_namespace"))
    live_window_minutes: int = Field(default=15, ge=1, le=360)
    http_timeout_seconds: float = Field(default=10.0, gt=0)

    # Kubeconfig theo từng ServiceAccount (infra/: make kubeconfigs). Rỗng = trong cluster
    # dùng token của chính pod (pod backend chạy bằng SA rca-reader).
    # Luật import 3 (tests/test_sa_isolation.py): chỉ hitl/executor.py đọc kubeconfig
    # remediation, chỉ services/chaos.py đọc kubeconfig chaos.
    kubeconfig_rca_reader: str = ""
    kubeconfig_remediation_executor: str = ""
    kubeconfig_chaos_injector: str = ""

    # Executor (MVP-07): fake = không chạm cluster (mặc định, an toàn cho dev); k8s = chạy thật bằng
    # kubeconfig_remediation_executor. Chỉ môi trường deploy đặt EXECUTOR_MODE=k8s.
    executor_mode: Literal["fake", "k8s"] = "fake"
    executor_rollout_timeout_seconds: float = Field(default=180.0, gt=0)

    # Chaos (MVP-09): fake = giữ trong bộ nhớ (mặc định); k8s = tạo object Chaos Mesh bằng
    # kubeconfig_chaos_injector. Nhãn sự cố ghi vào chaos_labels_path TRƯỚC khi tiêm.
    chaos_mode: Literal["fake", "k8s"] = "fake"
    chaos_labels_path: str = "data/chaos_labels.jsonl"

    # Webhook Alertmanager (G3-22, PRD §8.3): header `Authorization: Bearer <token>` phải khớp.
    # Rỗng = từ chối MỌI request (fail closed); dev / test tự đặt giá trị. Trên k3s: Secret aiops-webhook
    # (`make -C infra aiops-webhook-secret`), Alertmanager đọc cùng token từ Secret monitoring/alertmanager-aiops-webhook.
    alertmanager_webhook_token: str = ""

    # ---- G5-26.1: sổ thay đổi (PRD E.3, services/change_log.py, change_watcher.py) ----
    # Webhook `POST /api/v1/changes` cho nguồn ngoài K8s (CD, hệ khác): `Authorization: Bearer <token>`, token RIÊNG
    # (không dùng chung token Alertmanager). Rỗng = từ chối mọi request (fail closed). k3s: Secret aiops-changes
    # (`make -C infra aiops-changes-secret`, optional: thiếu thì webhook tắt, watcher vẫn chạy).
    changes_webhook_token: str = ""
    # Watcher Deployment / ReplicaSet của namespace app (SA rca-reader, chỉ đọc). Chỉ chạy khi DATASOURCE_MODE=live.
    change_watch_enabled: bool = True
    change_watch_interval_seconds: int = Field(default=30, ge=5, le=600)
    # Luồng nền chuyển đề xuất quá hạn duyệt sang expired (hitl/expiry_sweeper.py) để trang Phê duyệt và badge sidebar
    # đúng realtime cả khi không ai mở incident. 0 = tắt (hết hạn vẫn tính lười ở mọi lần đọc / thao tác đề xuất).
    proposal_expiry_sweep_seconds: float = Field(default=5.0, ge=0, le=300)

    # Mock PagerDuty: routing key (32 ký tự) được chấp nhận, phân cách bằng dấu phẩy.
    # Rỗng = chấp nhận mọi routing key đúng định dạng.
    pagerduty_routing_keys: str = ""

    # ---- Đăng nhập (MVP-05): 3 tài khoản cố định sre1, sre2 (sre), lead1 (lead) ----
    # Hash argon2 của mật khẩu (sinh bằng `python scripts/hash_password.py`). Rỗng = tài khoản bị khoá.
    auth_sre1_password_hash: str = ""
    auth_sre2_password_hash: str = ""
    auth_lead1_password_hash: str = ""
    # Khoá ký cookie session (HMAC-SHA256, ≥ 32 ký tự). Rỗng = sinh ngẫu nhiên mỗi lần chạy:
    # restart backend là mọi người phải đăng nhập lại. Deploy thì đặt cố định trong Secret.
    session_secret: str = ""
    session_ttl_minutes: int = Field(default=480, ge=5, le=7 * 24 * 60)
    # Secure: trình duyệt chỉ gửi cookie qua HTTPS. Bật khi chạy sau TLS; tắt khi dev http://localhost.
    session_cookie_secure: bool = False
    # G4-25: domain cha của cookie để các subdomain công cụ (Grafana / Prometheus / Jaeger / Alertmanager, sau
    # nginx auth_request) dùng chung phiên dashboard, ví dụ "hieukd.dev". Rỗng = cookie host-only (testing, dev).
    session_cookie_domain: str = ""
    # G4-25: host được phép làm đích của GET /auth/continue?rd=... (phẩy ngăn cách, chỉ https). Rỗng = tắt.
    session_redirect_hosts: str = ""
    # G5-23: đăng nhập nhanh cho buổi demo (POST /auth/demo-login, không cần mật khẩu). Giá trị là MỐC HẾT HẠN
    # ISO-8601 có múi giờ, ví dụ 2026-12-18T18:00:00+07:00: bật tới mốc đó rồi tự tắt, để production không mở mãi nếu
    # quên tắt. Rỗng hoặc đã qua = tắt (endpoint trả 404). Trên k3s: `make aiops-demo-login UNTIL=<iso>`.
    auth_demo_login_until: AwareDatetime | None = None
    # G5-25: Cloudflare Turnstile cho POST /auth/login và /auth/demo-login. Chỉ bật khi có CẢ HAI key (thiếu một =
    # tắt, tránh backend đòi token trong khi trang login không hiện widget). Chỉ production đặt: site key + hostname
    # trong ConfigMap aiops-public, secret trong Secret aiops-turnstile (`make aiops-turnstile-secret`).
    turnstile_site_key: str = ""
    turnstile_secret_key: str = ""
    # Hostname được phép trong kết quả siteverify (phẩy ngăn cách). Rỗng = không kiểm hostname.
    turnstile_hostnames: str = ""
    # Quá thời gian / Cloudflare lỗi → cho qua (fail-open, quyết định 02/12) và audit ghi captcha=unavailable.
    turnstile_timeout_seconds: float = Field(default=3.0, gt=0, le=10)

    # ---- Audit log (MVP-06) ----
    # Khi DATABASE_URL rỗng: file JSONL append-only (mỗi bản ghi một dòng, hash chain).
    # Cả hai rỗng = chỉ giữ trong bộ nhớ. Có DATABASE_URL thì audit dùng Postgres.
    # Kiểm tra: python scripts/verify_audit_chain.py <path>
    audit_log_path: str = ""

    # ---- Recording chẩn đoán (MVP-22) ----
    # Thư mục ghi `<incident_id>.json.gz` (mọi lời gọi datasource + alert + RCA) để chạy lại offline bằng
    # eval/live/regress.py. Rỗng = không ghi. Bật trong đợt benchmark (vd. data/recordings).
    recordings_dir: str = ""

    # ---- G4-01: detector bất thường ----
    # Vòng nền robust z-score (services/anomaly_monitor.py, evidence/anomaly.py) mở alert source=anomaly qua
    # IncidentService.ingest. Chỉ chạy khi DATASOURCE_MODE=live. Đây là NGUỒN SỰ THẬT tham số live (monitor dựng
    # AnomalyParams từ các trường này; mặc định của AnomalyParams chỉ là mặc định thuật toán cho test / eval).
    # Mặc định chốt 01/12 (cấu hình A): z = 15, k = 2, sàn 2 request lỗi / phút, chọn bằng replay 71,2 h Prometheus
    # testing (eval/live/anomaly_replay.py: 0 FP, CI95 ≤ 0,052/h) + Dev RCAEval (phát hiện 0,633, median 90 s);
    # số liệu và giới hạn ở eval/results/report.md, mục G4-01. rel_floor / latency_min_delta không có setting (no-op).
    # resolve_cycles: số chu kỳ bình thường liên tiếp trước khi resolve.
    anomaly_enabled: bool = False
    anomaly_interval_seconds: int = Field(default=30, ge=10, le=300)
    anomaly_z_threshold: float = Field(default=15.0, ge=1.0, le=20.0)
    anomaly_consecutive: int = Field(default=2, ge=1, le=10)
    anomaly_baseline_minutes: int = Field(default=45, ge=5, le=180)
    anomaly_resolve_cycles: int = Field(default=4, ge=1, le=60)
    anomaly_max_alerts_per_cycle: int = Field(default=5, ge=1, le=50)
    # sàn request lỗi / phút cho error_ratio (evidence/anomaly.scan): bỏ báo động do 1 request lỗi ở service ít
    # traffic (checkout / payment ~5–9 req/phút trên testing). 0 = tắt.
    anomaly_min_failed_per_min: float = Field(default=2.0, ge=0.0, le=1000.0)

    # ---- G5-01: thông báo incident ra kênh chat (services/notify.py, PRD E.7) ----
    # Chỉ thông báo, không có nút duyệt (duyệt chỉ qua dashboard + HITL). Kênh bật, phân cách bằng dấu phẩy; kênh chưa
    # cấu hình (thiếu URL) thì bỏ qua. Hiện có: slack. Telegram cắm sau qua notify.CHANNEL_FACTORIES.
    notify_channels: str = "slack"
    notify_min_severity: Literal["info", "warning", "error", "critical"] = "warning"
    # Slack Incoming Webhook: gắn với đúng một channel, mỗi môi trường một URL (channel testing ≠ production). Bí mật:
    # k3s đặt trong Secret aiops-notify. Rỗng = tắt Slack.
    slack_webhook_url: str = ""
    # URL gốc của dashboard để gắn link `<DASHBOARD_URL>/incidents/<id>` vào tin. Rỗng = tin không có link.
    dashboard_url: str = ""
    notify_timeout_seconds: float = Field(default=5.0, gt=0, le=30)

    # ---- Gom alert → incident (evidence/grouping.py) ----
    incident_window_minutes: int = Field(default=10, ge=1, le=120)
    # G6-21: alert đến trong N phút sau khi incident resolved, cùng service / kề 1 bước → gắn vào incident đó (không
    # đổi trạng thái, không chẩn đoán lại) thay vì mở incident mới. 0 = tắt.
    incident_late_alert_minutes: int = Field(default=3, ge=0, le=60)
    topology_cache_seconds: int = Field(default=60, ge=0)

    @field_validator("auth_demo_login_until", mode="before")
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        """Env rỗng (`AUTH_DEMO_LOGIN_UNTIL=`) = tắt, không phải lỗi parse."""
        return None if isinstance(v, str) and not v.strip() else v


@lru_cache
def get_settings() -> Settings:
    return Settings()
