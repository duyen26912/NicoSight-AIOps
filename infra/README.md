# ITOPS-03 · Live environment (k3s single node)

Live mode of the project: a real cluster to inject faults into, observe, and
remediate. Benchmark mode (RCAEval replay) does not depend on it.

```
khuathieu-server (Debian 13, 6 vCPU, 10 GiB) — k3s v1.37.2
  boutique    Online Boutique v0.10.7 + loadgenerator   (tracing ON for 8/11 services)
  monitoring  Prometheus · Alertmanager · Grafana · OTel Collector · Jaeger v2
  chaos-mesh  Chaos Mesh 2.8.6 (may only target `boutique`)
  aiops       aiops-backend (FastAPI, SA rca-reader; deployed by CD, see below) · 4 ServiceAccounts
              aiops-postgres (PostgreSQL 16 + pgvector; `make aiops-db`, not CD, see "PostgreSQL")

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
make up        # tools + charts + manifests + Postgres
make verify    # RBAC matrix + Postgres (verify-db.sh) + telemetry smoke test
make urls      # endpoints + Grafana password
make status
# from a laptop
make push      # rsync infra/ to the server
make remote-up # push + make up
```

**Trước khi `make up` trên server đã có stack** (sau khi kéo infra mới về): `make drift-check`. Chỉ đọc
(`kubectl diff` + `helm get values`), exit 0 = repo và cluster khớp; có lệch thì in đúng dòng khác. Image /
`APP_ENV` / `APP_VERSION` của aiops-backend, aiops-web lấy theo bản CD đang chạy nên không báo lệch giả.

### Target: cùng bộ manifest cho cluster khác (G4-19)

`make up` apply từ `out/render/` do `scripts/render.py` sinh từ `manifests/` (biến đổi theo cấu trúc YAML, file
nguồn không đổi, CD vẫn đọc thẳng `manifests/aiops/*.yaml`). **Không đặt `TARGET` = 3 server của nhóm**, output
giống hệt nguồn (`tests/test_infra_render.py` + `make drift-check` rỗng trên khuathieu-server, 27/11).

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `APP_NAMESPACE` | `boutique` | namespace app được giám sát / khắc phục (rules saturation, dashboard, Role executor, `BOUTIQUE_NAMESPACE` của backend) |
| `WITH_BOUTIQUE` | `1` | `0`: app có sẵn → không dựng Online Boutique, **không tạo / gắn nhãn / xoá namespace app** (`make down` an toàn), `make chaos-*` bị chặn |
| `APP_PROFILE` | rỗng | app profile của backend (G4-20, `profiles/*.yaml`): rỗng = `online-boutique` khi `WITH_BOUTIQUE=1`, `generic` khi `0` |
| `WITH_CHAOS` | `1` | `0`: không release chaos-mesh, không Role chaos-injector, backend `CHAOS_MODE=fake` |
| `EXPOSE` | `nodeport` | `clusterip`: không NodePort (Prometheus/Alertmanager/Grafana/Jaeger UI/web); `make urls` in lệnh port-forward. Bắt buộc trên k3s không giới hạn `nodeport-addresses` như `bootstrap/install-k3s.sh` |
| `AIOPS_IMAGE_TAG` | rỗng | cluster không có CD: tag image backend/web (+ `APP_VERSION`) |
| `AIOPS_APP_ENV` | rỗng | ghi đè `APP_ENV` |

```bash
cp targets/customer.env.example targets/customer.env   # sửa APP_NAMESPACE, tag... (gitignored)
make TARGET=customer render        # xem trước out/render/
make TARGET=customer up            # app phải gửi OTLP tới otel-collector.monitoring.svc.cluster.local:4317
make TARGET=customer verify        # RBAC theo APP_NAMESPACE, smoke test qua API proxy khi clusterip
make TARGET=customer drift-check
```

Kiến thức riêng của app nằm trong **app profile** của backend (G4-20, `profiles/*.yaml`, biến `APP_PROFILE`):
namespace (cũng là allowlist namespace của HITL), cạnh bù topology, service không tracing, target cấm, ghi chú
telemetry trong prompt, có/không chaos. Target khách dùng `generic` (rỗng): chẩn đoán chỉ dựa vào telemetry đo được,
đề xuất restart/scale trong `APP_NAMESPACE` qua policy + dry-run như trên server của nhóm. Muốn thêm hiểu biết về
app của mình: chép `profiles/generic.yaml`, điền, mount vào pod và đặt `APP_PROFILE=/đường/dẫn/profile.yaml`.
Cần image có G4-20 (`AIOPS_IMAGE_TAG` từ release sau v1.0.0).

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
| (nút F10) `productcatalog-bad-deploy` | (G5-26.3) không phải Chaos Mesh: thêm env `EXTRA_LATENCY=400ms` cho productcatalogservice → rollout mới, hiện trong sổ thay đổi; chỉ tiêm từ dashboard (dùng `chaos-injector`, quyền `get, patch` đúng Deployment này), tự hoàn tác sau 10 phút |
| `make chaos-clear` | stop all faults (G5-26.3: cũng bỏ `EXTRA_LATENCY` và label `aiops.itops03/fault-*` của deploy lỗi nếu có) |
| `make alerts` | alert mới nhất đã nhận. Đặt `AIOPS_SESSION` bằng giá trị cookie `itops_session` từ phiên dashboard, rồi chạy với kubeconfig có quyền `pods/exec` trong `aiops`. |

## CD: backend + dashboard lên k3s (GitHub Actions + self-hosted runner)

```
push/PR main|develop ─▶ CI (.github/workflows/ci.yml)
   backend: ruff + pytest ─▶ build ─▶ smoke test ─▶ push GHCR  .../aiops-backend:{sha-<commit>,<branch>}
   web:     pnpm lint + build ─▶ build image ─▶ smoke test ─▶ push GHCR  .../aiops-web:{sha-<commit>,<branch>}
   (PR: chỉ build + test, không push, không deploy; chạy trên runner [self-hosted, team-60-pr] (VM OCI);
    push main/develop: chạy trên [self-hosted, team-60-build]; build image song song với test, deploy chờ cả
    bốn job; chỉ deploy chạy trên team-60)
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
   Runner này chỉ nhận deploy (deploy.yml, cần kubeconfig + gọi ClusterIP nên phải ở trên node). CI của push
   main/develop và release.yml (nhãn `team-60-build`) và CI của PR (nhãn `team-60-pr`) chạy trên 8 runner
   `team-60-oci-1..8` (nhãn cả hai, v2.338.2): VM OCI `ci-runners` (ap-singapore-1, E5.Flex 4 OCPU/8 vCPU,
   16 GB + 8 GB swap, 100 GB, Ubuntu 24.04, ssh `ubuntu@`), Docker + `gh`, user `runner`, `~runner/r{1..8}`,
   service `actions.runner.*` (`./svc.sh`), cron dọn Docker > 72h lúc 4h. VM không có kubeconfig hay secret;
   các job của một run và nhiều PR chạy song song. Các runner chung một Docker daemon: image smoke test tag
   theo run (`ci-<run_id>-<attempt>`), mỗi job dùng `DOCKER_CONFIG` riêng.
   Runner PR cũ `team-60-KhuatHieu-pr` (LXC 108 trên `khuathieu-proxmox`) đã dừng từ 04/12 (LXC 107, 108
   stopped, onboot=0; chưa xoá, bật lại bằng `pct start 108` nếu cần).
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
     `aiops/aiops-llm`, chỉ giữ `OPENAI_API_KEY`, `LLM_BASE_URL`, `MODEL_RCA`, `MODEL_EMBEDDING`, `LLM_PRICE_*`.
   - `make aiops-auth-secret`: sinh mật khẩu ngẫu nhiên cho `sre1`, `sre2`, `lead1` → Secret `aiops/aiops-auth`
     (hash argon2 + `SESSION_SECRET`, nạp bằng envFrom) và `aiops/aiops-auth-passwords` (mật khẩu gốc, pod
     không nạp). `make urls` in mật khẩu. Đã có thì giữ nguyên; đổi mật khẩu: `kubectl -n aiops delete secret
     aiops-auth aiops-auth-passwords`, chạy lại, rồi `kubectl -n aiops rollout restart deploy/aiops-backend`.
   - (Chỉ trong buổi demo, G5-23) `make aiops-demo-login UNTIL=2026-12-18T18:00:00+07:00`: trang login hiện 3 nút
     đăng nhập nhanh `sre1` / `sre2` / `lead1`, không cần mật khẩu (`POST /api/v1/auth/demo-login`, audit
     `auth.login` có `method: demo`). Backend tự tắt khi qua mốc; tắt sớm: `make aiops-demo-login UNTIL=`. Lệnh tạo /
     xoá ConfigMap `aiops/aiops-demo` rồi restart backend (đừng chạy giữa lúc đang tiêm sự cố). Trên production, trong
     lúc bật ai có link cũng vào được bằng `lead1` (nút chaos, Grafana / Prometheus / Jaeger qua cookie chung domain):
     đặt mốc hết ngày demo và tắt ngay sau buổi demo.
   - (Chỉ production, G5-25) Cloudflare Turnstile trên trang login: site key + hostname ở
     `public/hieukd/backend.env` (`make aiops-public`), secret key: `make aiops-turnstile-secret < <file chứa secret>`
     (Secret `aiops/aiops-turnstile`, đọc từ stdin, restart backend). Tắt: `make aiops-turnstile-secret < /dev/null`.
     Cần cả hai key mới bật; Cloudflare không trả lời thì backend cho qua (fail-open), audit `captcha: "unavailable"`.
     Widget "NicoSight login (c5-app-t060)" quản lý bằng `cf turnstile widgets …`.
   - `make aiops-db`: Postgres + Secret `aiops/aiops-db` (`DATABASE_URL` của backend). Đã nằm trong `make up`;
     xem mục "PostgreSQL" bên dưới.
   - (Chỉ `khuathieu-server` và production) `make aiops-langfuse-secret` → Secret `aiops/aiops-langfuse`, tuỳ chọn; xem
     mục "Langfuse" bên dưới.
   - (Tuỳ chọn) `make aiops-notify-secret` → Secret `aiops/aiops-notify`: thông báo incident ra Slack, mỗi server một
     channel riêng; xem mục "Thông báo Slack" bên dưới.
   - Backend chạy `EXECUTOR_MODE=k8s`, `CHAOS_MODE=k8s` (manifests/aiops/backend.yaml); mặc định của code
     là `fake` nên máy dev không bao giờ chạm cluster.
6. Một URL dashboard có TLS: `infra/nginx/aiops-dashboard.conf` (hướng dẫn cài bằng sudo + certbot ở
   đầu file). nginx của host → NodePort `aiops-web` trên loopback; Prometheus, Grafana, Jaeger vẫn chỉ
   qua Tailscale.
7. (Tùy chọn) Settings → Environments → `production`: bật required reviewers để mỗi lần
   deploy production phải có người duyệt. `testing` để tự động.

`make aiops` (áp tay) dùng tag `:main`, tức bản mới nhất trên main.

## Thông báo Slack (G5-01, PRD E.7)

Backend gửi tin tóm tắt (không nút duyệt: duyệt / thực thi chỉ trên dashboard + HITL) qua Slack Incoming Webhook khi
incident mới / nâng mức, chẩn đoán xong / Uncertain / cần người xử lý (không có thao tác an toàn), đề xuất chờ Team Lead duyệt, kết thúc. Chỉ incident severity ≥
`NOTIFY_MIN_SEVERITY` (mặc định `warning`). Mã: `src/services/notify.py`.

Mỗi tin là một card gọn: dòng tiêu đề (sự kiện + mã incident, link sang dashboard khi có `DASHBOARD_URL`) và một
attachment có dải màu theo sự kiện (đỏ: critical/error hoặc khắc phục thất bại, vàng: warning / Uncertain / cần người,
xanh dương: có đề xuất, tím: chờ duyệt, xanh lá: kết thúc) gồm service · severity · số alert, nguyên nhân (nếu có),
một dòng chi tiết và chân card (môi trường, giờ theo múi giờ người xem, việc cần làm).

| Môi trường | Server | Channel | Secret |
|---|---|---|---|
| testing | `khuathieu-server`, `k3s-docker` | channel testing riêng | `aiops/aiops-notify` |
| production | `doan-prod` | channel production riêng | `aiops/aiops-notify` |

Một Incoming Webhook gắn với đúng một channel, nên tách channel = mỗi server đặt URL webhook của channel mình. Tin có
nhãn `[testing]` / `[production]` theo `APP_ENV`. Secret khai báo `optional: true`: thiếu thì pod vẫn lên, log khởi động
in `Notify: off`. Mỗi lần gửi ghi audit `notification.send` (target `slack`, outcome `ok` / `error`).

```bash
# dotenv: SLACK_WEBHOOK_URL=https://hooks.slack.com/services/..., DASHBOARD_URL=https://<dashboard>,
# tuỳ chọn NOTIFY_MIN_SEVERITY=warning, NOTIFY_CHANNELS=slack
ssh khuathieu-server 'make -C ~/doan/infra aiops-notify-secret' < notify-testing.env
ssh doan-prod "su - khuathieu -c 'make -C ~/doan/infra aiops-notify-secret'" < notify-prod.env
# rồi trên server: kubectl -n aiops rollout restart deploy/aiops-backend
```

Telegram để sau: thêm một `Notifier` vào `CHANNEL_FACTORIES` trong `notify.py` và thêm tên vào `NOTIFY_CHANNELS`.

## Langfuse (G3-10)

Langfuse Cloud (không self-host, quyết định 19/11), region Nhật: host `https://jp.cloud.langfuse.com`.
Mỗi môi trường một project để số liệu không lẫn nhau:

| Project | Ai gửi trace | Key nằm ở | `LANGFUSE_TRACING_ENVIRONMENT` |
|---|---|---|---|
| `ncs-bench` | eval RCAEval offline (Dev / Test / Generalization) | `.env` của máy chạy eval | `bench` |
| `ncs-staging` | backend trên `khuathieu-server` (testing) | Secret `aiops/aiops-langfuse` | `staging` |
| `ncs-prod` | backend trên `doan-prod` (incident live D2) | Secret `aiops/aiops-langfuse` | `production` |

Môi trường deploy chỉ có testing (`khuathieu-server`, `k3s-docker`) và production (`doan-prod`) (G4-18). Tên
project `ncs-staging` và `LANGFUSE_TRACING_ENVIRONMENT=staging` là tên cũ, giữ nguyên để không tách dữ liệu đã có trên
Langfuse. `k3s-docker` không có key: Secret `aiops-langfuse` khai báo `optional: true` trong
`manifests/aiops/backend.yaml`, nên thiếu Secret thì pod vẫn lên, tracing tắt. `GET /health` → `"langfuse": "on (<env>)"`
hoặc `"off"`; log khởi động in cùng dòng.

Đặt / xoay key (key không bao giờ nằm trong argv hay repo; dotenv đi qua stdin):

```bash
# dotenv chỉ cần LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL, LANGFUSE_TRACING_ENVIRONMENT
ssh khuathieu-server 'make -C ~/doan/infra aiops-langfuse-secret' < langfuse-staging.env
ssh doan-prod "su - khuathieu -c 'make -C ~/doan/infra aiops-langfuse-secret'" < langfuse-prod.env
# rồi trên server: kubectl -n aiops rollout restart deploy/aiops-backend
```

Script trên server chưa có lệnh `langfuse` (bản infra cũ) thì tạo thẳng bằng kubectl, dotenv vẫn qua stdin:
`cat | kubectl -n aiops create secret generic aiops-langfuse --from-env-file=/dev/stdin --dry-run=client -o yaml | kubectl apply -f -`
(`cat |` cần trên `doan-prod`: qua `su - khuathieu`, `/dev/stdin` vẫn là pipe của root nên kubectl không mở được).

Kiểm (DoD): `kubectl -n aiops exec deploy/aiops-backend -- python -m src.services.tracing ping` in URL trace thử.

Giá model: `python -m src.services.tracing sync-price` upsert model `gpt-6-luna` (khớp
`(?i)^(openai/)?gpt-6-luna$`) vào project của key đang dùng, giá lấy từ `LLM_PRICE_*` (USD / 1M token: input 0.10,
cached input 0.01, output 0.50; G3-24). Chạy một lần cho mỗi project, và lại mỗi khi đổi giá; cost trên Langfuse khi
đó bằng `cost_usd` backend tự tính (`tests/test_services/test_tracing.py`). Giá ghi vào prompt cache (0.125 / 30 phút,
0.25 / 12 giờ) chưa khai báo: API không trả số token ghi cache riêng (G3-25).

Đổi giá: sửa mặc định trong `src/config.py` + `.env.example`, rồi trên **cả hai server** sửa Secret `aiops-llm`
(chỉ 3 khoá giá, không đụng key) và `sync-price` cho 3 project:

```bash
kubectl -n aiops patch secret aiops-llm --type=merge \
  -p '{"stringData":{"LLM_PRICE_INPUT_PER_MTOK":"0.10","LLM_PRICE_CACHED_INPUT_PER_MTOK":"0.01","LLM_PRICE_OUTPUT_PER_MTOK":"0.50"}}'
kubectl -n aiops rollout restart deploy/aiops-backend   # pod chỉ nạp env lúc khởi động
```

Mạng: namespace `aiops` không có NetworkPolicy egress, pod ra thẳng `jp.cloud.langfuse.com:443`. Nếu sau này thêm
egress deny thì mở đúng host này.

**Trace của agent (G3-14).** Mỗi lần chẩn đoán là một trace, **session = incident id** (replay: case id), nên mọi
lần chẩn đoán lại của một incident nằm chung một session. Cây observation:

```
incident (chain, chỉ live)              ← DiagnosisPipeline._run: bao cả chẩn đoán lẫn tạo đề xuất
└─ diagnose (agent)                      ← agents/diagnose.py; gọi riêng (bench) thì đây là gốc
   ├─ topology · ranking                 ← service graph, top-5 (BARO + RRF, điểm từng phương pháp)
   ├─ investigate (chain)
   │  ├─ collect (tool)                  ← số evidence theo nguồn, nguồn đọc lỗi
   │  └─ attempt-N (chain) └─ llm (generation)   ← prompt, output, usage, cost; JSON hỏng → WARNING
   └─ grounding (guardrail)              ← evidence bị loại, cạnh sai, confidence, chạm hard cap → WARNING
└─ propose (tool, chỉ live)              ← đề xuất draft + dry-run, hoặc bị policy chặn
```

Tag `[mode, split]`, metadata `mode`, `split`, `release` (APP_VERSION), `commit` (GIT_SHA), `model`, `generation`.
Cost của generation là đúng `cost_usd` backend tính (`cost_details.total`), nên tổng cost của trace = `rca.cost_usd`.
Hard cap 1 USD / incident vẫn chỉ tính trong backend (`DiagnoseConfig.budget_usd`). Id + URL trace lưu vào
`rca.trace_id` / `rca.trace_url`; trang chi tiết incident có link "Xem trace trên Langfuse". Langfuse lỗi hay chậm
không làm hỏng chẩn đoán (mọi lời gọi SDK được bọc). Test: `tests/test_services/test_tracing_agent.py`.

**Chính sách dữ liệu.** Trace chỉ chứa prompt, output của LLM, kết quả tool đọc (metric, trace, topology) và
token / cost. Không được chứa API key, kubeconfig, token SA, hash mật khẩu, `DATABASE_URL`, cookie session.
Client Langfuse (`src/services/tracing.py`) chạy `redact()` trên mọi input/output/metadata trước khi gửi, che
các mẫu `sk-…`, `pk-lf-…`, `$argon2id$…`, `postgresql://…`, bearer / `token:`, dữ liệu chứng chỉ kubeconfig.
Đây là lớp chặn cuối: tool của agent vẫn không được đưa secret vào kết quả.

Hạn mức gói free (Hobby) và mời thành viên: xem trên Langfuse UI; nếu vượt, sampling trace bench
(`LANGFUSE_SAMPLE_RATE`) trước khi nâng gói.

## PostgreSQL (G3-09)

PostgreSQL 16 + pgvector (`pgvector/pgvector:0.8.7-pg16`, cùng tag với `docker-compose.yml` và CI) cho incident,
proposal, audit (G3-13) và RAG (W3). Manifest ở `manifests/aiops-db/`, **không đi qua CD**: `aiops-deployer` chỉ
sửa được Deployment/Service, không tạo được StatefulSet / PVC / NetworkPolicy / Secret.

```
make aiops-db          # = make aiops-db-secret + apply manifests/aiops-db/ + chờ Ready + db/bootstrap.sql
                       #   idempotent, nằm trong `make up` (trước `aiops`); chạy lại bất cứ lúc nào
make aiops-db-psql     # psql superuser trong pod (socket local, không mật khẩu)
make aiops-db-backup   # chạy CronJob backup ngay
make aiops-db-backups  # job backup gần đây + log (danh sách file dump)
make aiops-db-restore FILE=aiops-<UTC>.dump   # khôi phục, ghi đè dữ liệu hiện tại
make verify            # gồm scripts/verify-db.sh
```

- **StatefulSet `aiops-postgres`** (1 replica, PVC `data-aiops-postgres-0` 5Gi local-path), chạy uid 999, root FS
  chỉ đọc, không token SA. **Service `aiops-postgres:5432` ClusterIP**, không NodePort, không mở ra `eth0`.
- **NetworkPolicy `aiops-postgres`**: chỉ pod có nhãn `aiops.io/db-client=true` vào được 5432 — `aiops-backend`,
  CronJob backup, job migration (G3-13 phải gắn nhãn này). Pod khác trong cluster bị chặn (`verify-db.sh` thử
  bằng pod tạm có / không có nhãn). k3s dùng network policy controller có sẵn (không tắt trong `install-k3s.sh`).
- **Role** (`db/bootstrap.sql`, chạy lại ở mỗi `make aiops-db`):

  | role | dùng bởi | quyền |
  |---|---|---|
  | `postgres` | chỉ `kubectl exec` (socket local) | superuser; mật khẩu chỉ trong Secret `aiops-postgres` |
  | `aiops_app` | migration (G3-13), backup | owner database `aiops` + schema `public`, không superuser |
  | `aiops_runtime` | `aiops-backend` | SELECT/INSERT/UPDATE/DELETE trên bảng `aiops_app` tạo (default privileges); không CREATE; `audit_log` chỉ SELECT/INSERT |

  `audit_log`: migration G3-13 tạo bảng và trigger chặn UPDATE/DELETE; bootstrap REVOKE thêm UPDATE/DELETE/TRUNCATE
  của `aiops_runtime` mỗi lần chạy (lớp quyền, phòng cấp nhầm). Extension `vector` do bootstrap bật (cần superuser).
- **Secret** (`make aiops-db-secret` = `scripts/aiops-secrets.sh db`, mật khẩu ngẫu nhiên, không qua argv):
  `aiops-postgres` (mật khẩu 3 role, chỉ pod postgres nạp) → sinh ra `aiops-db` (`DATABASE_URL` của
  `aiops_runtime`, backend nạp bằng envFrom) và `aiops-db-app` (`DATABASE_URL` của `aiops_app`: migration, backup).
  `rca-reader`, `aiops-deployer` không đọc được Secret (`verify-rbac.sh`). Đổi mật khẩu: `kubectl -n aiops delete
  secret aiops-postgres && make aiops-db && kubectl -n aiops rollout restart deploy/aiops-backend`.
- **Backend**: `GET /health` có trường `db` (`ok`, `user`, `server_version`, `vector`); log khởi động in dòng `DB: ...`.
  Probe k8s vẫn là `/healthz` (không chạm DB). Smoke test của `deploy.yml` đòi `db.ok` với role `aiops_runtime`,
  nên server mới phải `make aiops-db` **trước** lần deploy đầu tiên.
- **Backup**: CronJob `aiops-postgres-backup` 02:30 (Asia/Ho_Chi_Minh) hằng ngày, `pg_dump --format=custom` ra PVC
  `aiops-postgres-backup` (5Gi), giữ 14 ngày. Khôi phục (ghi đè DB hiện tại):
  `make aiops-db-restore FILE=aiops-<YYYYMMDDTHHMMSSZ>.dump` (`scripts/aiops-db-restore.sh`: dừng backend, pod tạm
  `pg_restore --clean` bằng `aiops_app`, bỏ mục EXTENSION, chạy lại `make aiops-db`, bật lại backend).
- `make down` xoá StatefulSet / Service / NetworkPolicy / CronJob nhưng **giữ PVC** (dữ liệu và backup). Xoá hẳn:
  `kubectl -n aiops delete pvc data-aiops-postgres-0 aiops-postgres-backup`.
- Local: `make db-up` ở `repo/` (docker compose, `127.0.0.1:5432`, cùng `bootstrap.sql`), `make test-db`.
  CI: job `lint-and-test` chạy container Postgres cùng image (chỉ `127.0.0.1`, cổng ngẫu nhiên) với
  `REQUIRE_DB_TESTS=1`.

## Dashboards (Grafana, folder General, generated by `dashboards/gen.py`)

Modelled on what an on-call SRE actually watches, not on the chaos scenarios:

- **Online Boutique · Overview** — user-facing SLO (availability 99.9%, % requests < 500 ms,
  error budget left, multi-window burn rate), orders/min, service health table (RED + CPU/memory
  vs limit + restarts, click a service to drill down), RED per service, workload CPU/memory,
  unavailable replicas, node USE (CPU, memory, load, disk, network), service map, active alerts.
- **Online Boutique · Service** (`$service`) — RED by operation, inbound callers / outbound
  dependencies (req/s, p99, errors), CPU & memory vs request/limit, throttling, network I/O,
  restarts, pod phase.
- Annotations on every graph: SEV0/SEV1 alerts (`critical`/`error`, red) and deployment rollouts (blue).
- The built-in kube-prometheus-stack dashboards (Kubernetes / Compute Resources, Node Exporter)
  remain available for deeper digging.

## Security model
- Host nginx keeps :80/:443 (Traefik and ServiceLB disabled).
- NodePorts listen only on loopback + Tailscale (`nodeport-addresses`); nft table
  `k3s_guard` drops 6443/10250/10256/9100 on `eth0`. Flannel `host-gw` (no VXLAN port).
- UIs: Online Boutique :30080, Grafana :30300, Prometheus :30090, Alertmanager :30093,
  Jaeger :30686 — Tailscale only.
- Grafana: anonymous access with role Viewer (G4-24), so deeplinks from the dashboard's evidence open
  without a login; viewers cannot edit or save, admin still logs in (`make urls`). Safe only because
  Grafana is never exposed on `eth0` and, on production, sits behind the dashboard login (G4-25, below).
- Public tools, production only (G4-25): `c5-grafana-t060`, `c5-prom-t060`, `c5-jaeger-t060`, `c5-alert-t060`
  `.hieukd.dev` (Cloudflare proxy → host nginx TLS, `nginx/hieukd-tools.conf`), plus Online Boutique on
  `c5-ob-t060.hieukd.dev` (`ob.hieukd.dev` → 301). Each tool host does `auth_request` → `/api/v1/auth/me`; 401 →
  `https://c5-app-t060.hieukd.dev/api/v1/auth/continue/<host><uri>` → login → back. The session cookie has
  `Domain=hieukd.dev` (ConfigMap `aiops/aiops-public` from `public/hieukd/backend.env`, `make aiops-public`) and nginx
  strips it before proxying. Blocked: Prometheus `/api/v1/{write,otlp,admin}` + `/-/reload|quit`, Alertmanager and
  Jaeger non-GET. On doan-prod `infra/local.env` (gitignored, kept by `make push`) holds `PUBLIC_SITE = hieukd`, which
  also adds `helm/values/public/hieukd/` (Grafana `root_url`, Prometheus / Alertmanager `externalUrl`).
- `rca-reader` (read-only, no secrets) / `remediation-executor` (restart, scale, delete pod in
  `boutique`) / `chaos-injector` (chaos CRs in `boutique`). `make kubeconfigs` writes
  time-limited kubeconfigs for each to `out/`.
- `aiops-deployer` (CD runner): update Deployment/Service in `aiops` only; an admission
  policy rejects any Deployment it writes that does not run as `rca-reader`.
- Alertmanager -> backend webhook carries `Authorization: Bearer <token>` (G3-22). The same random token
  lives in Secret `aiops/aiops-webhook` (backend envFrom) and `monitoring/alertmanager-aiops-webhook`
  (mounted via `alertmanagerSpec.secrets`). Created by `make aiops-webhook-secret` (part of `make secrets`,
  before charts); on a running cluster `make aiops-webhook` also re-syncs the `kps` release. Backend
  without a token rejects every webhook (fail closed). `make verify` checks 401 / 401 / 200 from inside
  the backend pod and that Alertmanager has no failed webhook notifications.
- PostgreSQL `aiops-postgres:5432`: ClusterIP only, NetworkPolicy admits pods labelled
  `aiops.io/db-client=true`; backend uses role `aiops_runtime` (no DDL, no UPDATE/DELETE on audit).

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
## Migration backend (G3-13)

CD tự chạy migration mỗi lần deploy: init container `migrate` trong `manifests/aiops/backend.yaml` (cùng image với
backend) chạy `scripts/migrate_db.py` bằng Secret `aiops-db-app` trước khi container backend lên. Chỉ init container
có quyền owner và không có token SA (thư mục token bị che bằng emptyDir); container backend vẫn chỉ nạp `aiops-db` (`aiops_runtime`). Migration lỗi → pod không Ready → deploy đỏ
(log: `kubectl -n aiops logs deploy/aiops-backend -c migrate`). Mỗi server cần sẵn Secret `aiops-db-app` (`make aiops-db`).
Chạy tay khi cần (không qua CD): `make aiops-db-migrate IMAGE=<backend-image>` bằng kubeconfig operator.
Migration đã push là bất biến: đổi schema bằng file số mới, không sửa file cũ (runner so sha256). Chi tiết và kiểm restart:
[PostgreSQL persistence](../docs/postgres-persistence.md).
