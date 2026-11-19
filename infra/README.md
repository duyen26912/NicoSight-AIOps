# ITOPS-03 · Live environment (k3s single node)

Live mode of the project: a real cluster to inject faults into, observe, and
remediate. Benchmark mode (RCAEval replay) does not depend on it.

```
khuathieu-server (Debian 13, 6 vCPU, 10 GiB) — k3s v1.37.2
  boutique    Online Boutique v0.10.7 + loadgenerator   (tracing ON for 8/11 services)
  monitoring  Prometheus · Alertmanager · Grafana · OTel Collector · Jaeger v2
  chaos-mesh  Chaos Mesh 2.8.6 (may only target `boutique`)
  aiops       aiops-backend (FastAPI, SA rca-reader; deployed by CD, see below) · 4 ServiceAccounts

  OB --OTLP--> OTel Collector --> Jaeger                (traces, API /api/v3)
                              \-> span_metrics          (golden signals per service)
                              \-> service_graph         (topology = who calls whom)
  Prometheus --rules--> Alertmanager --webhook (no grouping)--> aiops-backend:8000
```

## Usage

```bash
# once, as root on the server
sudo ./bootstrap/install-k3s.sh $USER
# everything else, no sudo (on the server), idempotent
make up        # tools + charts + manifests
make verify    # RBAC matrix (26 checks) + telemetry smoke test
make urls      # endpoints + Grafana password
make status
# from a laptop
make push      # rsync infra/ to the server
make remote-up # push + make up
```

Fault scenarios (`manifests/chaos-examples/`):

| target | effect observed (2026-11-11) |
|---|---|
| `make chaos-memleak` | payment memory 85→125Mi sawtooth, OOMKilled every ~2.5 min. Alerts: OOMKilled, PodRestarting, MemoryNearLimit, CPUThrottled (payment only — low checkout traffic means little downstream impact) |
| `make chaos-delay` | productcatalog +400ms → 13 alerts / 5 services in 3 min: latency + errors on recommendation, checkout, frontend (p99 6.5s, 5xx), productcatalog probe failures → restarts |
| `make chaos-podkill` | kill one cartservice pod |
| `make chaos-cpu` | (2026-11-13) currencyservice CPU stress 5m: throttled 93–100%, frontend p99 70→470ms, checkout 200→470ms. Only alert: CPUThrottled (warning) — degradation below latency thresholds, visible via saturation |
| `make chaos-loss` | (2026-11-13) 40% packet loss on redis-cart 5m: cartservice p99 ~1s, checkout ~0.95s, frontend ~1.4s; no 5xx. Alerts only at ~3 min: latency on frontend/checkout (critical), cartservice (warning). **No alert names redis-cart** (no tracing): cause is one hop below the symptom |
| `make chaos-partition` | (2026-11-13) checkout ↛ payment 4m: PlaceOrder hangs to the 30s deadline, checkout/payment error ratio 100%, orders/min 6.9→2.9, frontend 5xx ~0.7%. Nothing fires for ~2 min, then latency + errors on checkout (critical). Both pods healthy |
| `make chaos-podfail` | (2026-11-13) recommendationservice pod-failure 3m: PodNotReady + PodRestarting right away, error ratio 100% (critical), TrafficDrop on productcatalog (side effect). Frontend degrades gracefully (almost no 5xx). Pod takes ~3 min after clear to become Ready again |
| `make chaos-list` | list every scenario |
| `make chaos-clear` | stop all faults |
| `make alerts` | what the webhook received |

## CD: backend + dashboard lên k3s (GitHub Actions + self-hosted runner)

```
push/PR main|develop ─▶ CI (.github/workflows/ci.yml)
   backend: ruff + pytest ─▶ build ─▶ smoke test ─▶ push GHCR  .../aiops-backend:{sha-<commit>,<branch>}
   web:     pnpm lint + build ─▶ build image ─▶ smoke test ─▶ push GHCR  .../aiops-web:{sha-<commit>,<branch>}
   (PR: chỉ build + test, không push, không deploy; chạy trên runner [self-hosted, team-60-pr])
push develop ─▶ deploy-testing ─▶ deploy.yml, environment testing, runner [self-hosted, team-60], tag sha-<commit>
push main    ─▶ chỉ build + push image (sha-<commit>, main), KHÔNG deploy
tag vX.Y.Z   ─▶ release.yml: kiểm tra tag (semver, annotated, trên main)
                 ─▶ image sha-<commit> CI đã đẩy ─▶ gắn thêm tag vX.Y.Z (không build lại)
                 ─▶ GitHub Release (notes tự sinh) ─▶ deploy.yml, environment production,
                    runner [self-hosted, $PRODUCTION_RUNNER_LABEL], tag vX.Y.Z
deploy.yml: kubectl apply manifests/aiops/{backend,web}.yaml (image + APP_VERSION = tag) bằng SA aiops-deployer,
            smoke test gồm GET /api/v1/version phải trả đúng tag vừa deploy
```

### Release và versioning

- Phiên bản theo semver `vX.Y.Z`: tăng Z khi chỉ sửa lỗi, Y khi thêm tính năng; `v0.*` tới Demo Day,
  Demo Day là `v1.0.0`. Mốc dự kiến: CP1 `v0.1.0`, agent freeze (bản chạy Test một lần) `v0.9.0`,
  sửa lỗi sau Test `v0.9.x` (ghi cả hai kết quả vào `JOURNAL.md`), Demo Day `v1.0.0`.
- Ra bản: merge develop → main qua PR, rồi `make release VERSION=v0.1.0` (từ `repo/`). Script tạo
  annotated tag trên `origin/main`, liệt kê commit kể từ bản trước, hỏi xác nhận rồi đẩy tag.
  Script chờ CI (push main) của commit đó xanh rồi mới tạo tag: release.yml không chờ CI, vì runner
  self-hosted chỉ có một, job release chiếm runner thì job build image của CI bị kẹt. Thiếu image thì
  Release đỏ; chờ CI xanh rồi re-run.
- Bản nào đang chạy: `GET /api/v1/version` → `{"version": "v0.1.0", "git_sha": "<commit>", "env": ...}`
  (`version` do deploy.yml đặt, `git_sha` nướng vào image lúc build).
- Rollback: Actions → Deploy → Run workflow, `environment: production`, `tag` = bản release cũ.
  production chỉ nhận tag `vX.Y.Z` (deploy.yml từ chối `main`, `sha-*`).
- Tag release không xoá, không dời; bản lỗi thì ra bản mới. Repo private gói Free không có tag
  ruleset, nên quy ước này giữ bằng `scripts/release.sh` (từ chối tag đã tồn tại) và release.yml
  (từ chối tag sai dạng, lightweight hoặc không nằm trên main).

- Server hiện tại (`khuathieu-server`) là **testing**. Dashboard: `http://<tailscale-ip>:30030`
  (NodePort, chỉ loopback + Tailscale), hoặc URL TLS qua nginx của host (bước 6 bên dưới).
- **production** chưa có: job tự bỏ qua cho tới khi đặt repo variable `PRODUCTION_RUNNER_LABEL`
  (Settings → Secrets and variables → Actions → Variables) = nhãn runner của server production.
  Server production làm lại các bước cài đặt bên dưới (rbac, deployer-kubeconfig, runner với nhãn đó).
- Không deploy qua SSH từ laptop. Deploy tay: Actions → Deploy → Run workflow (`environment`,
  `tag` = `develop` | `main` | `sha-<commit>` cho testing, `vX.Y.Z` cho production).

Cài đặt một lần trên server (không cần sudo):

1. `make rbac` — tạo SA `aiops-deployer` (chỉ sửa Deployment/Service trong `aiops`) và
   ValidatingAdmissionPolicy buộc workload nó deploy chạy bằng `rca-reader`.
   `make verify` kiểm thêm 8 dòng cho SA này.
2. `make deployer-kubeconfig` — ghi `~/.kube/aiops-deployer.kubeconfig` (token 30 ngày; chạy
   lại trước khi hết hạn, job Deploy sẽ báo 401).
3. Runner `team-60-KhuatHieu` (nhãn `team-60`, v2.336.0, do khóa học cấp token đăng ký;
   giữ nguyên tên, nhãn, phiên bản) ở `~/actions-runner`, chạy bằng systemd user service
   `~/.config/systemd/user/github-runner.service` (Restart=always), không dùng `sudo ./svc.sh`.
   `systemctl --user status github-runner` / `journalctl --user -u github-runner`.
   Để service sống qua logout và reboot, root bật linger một lần:
   `sudo loginctl enable-linger khuathieu`.
   Runner cần `kubectl`, `curl`, `docker` (buildx) và `gh` trên PATH (`gh`, buildx cho release.yml;
   `gh` cài không sudo vào `~/.local/bin`).
   Runner này chỉ nhận job của push main/develop (CI + deploy). Job của PR chạy trên runner riêng
   `team-60-KhuatHieu-pr` (nhãn `team-60-pr`, v2.336.0): LXC 108 `gh-runner-pr` trên
   `khuathieu-proxmox` (Debian 13, unprivileged, nesting + keyctl, 4 vCPU, 4 GiB RAM + 2 GiB swap,
   40 GB), Docker, user `runner`, service `actions.runner.*` (`./svc.sh`), cron dọn Docker > 72h lúc 4h.
   LXC này không có kubeconfig hay secret.
4. Package GHCR `aiops-backend`, `aiops-web` là **private** (team không có quyền đổi visibility
   trong org khóa học), nên pod kéo image bằng secret `aiops/ghcr-pull`. Tạo classic PAT chỉ có
   scope `read:packages` (Settings → Developer settings → Tokens (classic)), rồi trên server:
   `make ghcr-pull-secret GHCR_USER=<github-user>` (dán token khi được hỏi). Token hết hạn → pod
   mới bị `ImagePullBackOff`: tạo token mới, chạy lại.
5. Secret cho backend (MVP-10), **trước lần deploy đầu tiên** có mount chúng (thiếu thì pod không lên,
   job Deploy báo đỏ):
   - `make aiops-secrets`: Secret `aiops/aiops-sa-kubeconfigs` chứa kubeconfig của `remediation-executor`
     và `chaos-injector`, dùng token dài hạn của chính SA (Secret loại `service-account-token`, không hết
     hạn). Thu hồi / xoay vòng: `kubectl -n aiops delete secret remediation-executor-token
     chaos-injector-token`, chạy lại, rồi restart `aiops-backend`.
   - Từ laptop: `ssh khuathieu-server 'make -C ~/doan/infra aiops-llm-secret' < .env` → Secret
     `aiops/aiops-llm`, chỉ giữ `OPENAI_API_KEY`, `LLM_BASE_URL`, `MODEL_RCA`, `LLM_PRICE_*`.
   - `make aiops-auth-secret`: sinh mật khẩu ngẫu nhiên cho `sre1`, `sre2`, `lead1` → Secret `aiops/aiops-auth`
     (hash argon2 + `SESSION_SECRET`, nạp bằng envFrom) và `aiops/aiops-auth-passwords` (mật khẩu gốc, pod
     không nạp). `make urls` in mật khẩu. Đã có thì giữ nguyên; đổi mật khẩu: `kubectl -n aiops delete secret
     aiops-auth aiops-auth-passwords`, chạy lại, rồi `kubectl -n aiops rollout restart deploy/aiops-backend`.
   - Backend chạy `EXECUTOR_MODE=k8s`, `CHAOS_MODE=k8s` (manifests/aiops/backend.yaml); mặc định của code
     là `fake` nên máy dev không bao giờ chạm cluster.
6. Một URL dashboard có TLS: `infra/nginx/aiops-dashboard.conf` (hướng dẫn cài bằng sudo + certbot ở
   đầu file). nginx của host → NodePort `aiops-web` trên loopback; Prometheus, Grafana, Jaeger vẫn chỉ
   qua Tailscale.
7. (Tùy chọn) Settings → Environments → `production`: bật required reviewers để mỗi lần
   deploy production phải có người duyệt. `testing` để tự động.

`make aiops` (áp tay) dùng tag `:main`, tức bản mới nhất trên main.

## Dashboards (Grafana, folder General, generated by `dashboards/gen.py`)

Modelled on what an on-call SRE actually watches, not on the chaos scenarios:

- **Online Boutique · Overview** — user-facing SLO (availability 99.9%, % requests < 500 ms,
  error budget left, multi-window burn rate), orders/min, service health table (RED + CPU/memory
  vs limit + restarts, click a service to drill down), RED per service, workload CPU/memory,
  unavailable replicas, node USE (CPU, memory, load, disk, network), service map, active alerts.
- **Online Boutique · Service** (`$service`) — RED by operation, inbound callers / outbound
  dependencies (req/s, p99, errors), CPU & memory vs request/limit, throttling, network I/O,
  restarts, pod phase.
- Annotations on every graph: critical alerts (red) and deployment rollouts (blue).
- The built-in kube-prometheus-stack dashboards (Kubernetes / Compute Resources, Node Exporter)
  remain available for deeper digging.

## Security model
- Host nginx keeps :80/:443 (Traefik and ServiceLB disabled).
- NodePorts listen only on loopback + Tailscale (`nodeport-addresses`); nft table
  `k3s_guard` drops 6443/10250/10256/9100 on `eth0`. Flannel `host-gw` (no VXLAN port).
- UIs: Online Boutique :30080, Grafana :30300, Prometheus :30090, Alertmanager :30093,
  Jaeger :30686 — Tailscale only.
- `rca-reader` (read-only, no secrets) / `remediation-executor` (restart, scale, delete pod in
  `boutique`) / `chaos-injector` (chaos CRs in `boutique`). `make kubeconfigs` writes
  time-limited kubeconfigs for each to `out/`.
- `aiops-deployer` (CD runner): update Deployment/Service in `aiops` only; an admission
  policy rejects any Deployment it writes that does not run as `rca-reader`.

## Known limitations (affect the agent's design)
- **payment/currency (Node.js) do not continue incoming trace context**: their server spans
  are roots. Edges to them still exist (virtual node from the caller's `peer.service`),
  but there are spurious `user → paymentservice/currencyservice` edges — drop `user → X`
  when X has another caller.
- cartservice, adservice, redis-cart have no tracing: seen only as virtual nodes from callers;
  redis is invisible in traces.
- Latency alerts use the **caller's** view (service_graph client spans) so network faults are
  visible; virtual-node edges are emitted after the 30s pairing TTL → ~30–45s extra detection delay.
- Grafana 13.2's Jaeger datasource calls legacy `/api/*` removed in Jaeger 2.22 → use Jaeger UI.
- Jaeger stores traces in memory (lost on restart); export incidents worth keeping.
- `kubectl` on the server needs `KUBECONFIG=~/.kube/config` (the k3s wrapper defaults to
  the root-only `/etc/rancher/k3s/k3s.yaml`); the Makefile sets it.
