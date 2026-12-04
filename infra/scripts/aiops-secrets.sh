#!/usr/bin/env bash
# Secret cho pod aiops-backend (MVP-10). Chạy trên server bằng kubeconfig admin (Makefile đặt KUBECONFIG).
#
#   aiops-secrets.sh sa-kubeconfigs
#       Secret aiops/aiops-sa-kubeconfigs: kubeconfig của remediation-executor (src/hitl/executor.py) và
#       chaos-injector (src/services/chaos.py), trỏ https://kubernetes.default.svc. Token lấy từ Secret
#       loại service-account-token của chính SA: không hết hạn, k8s tự quản lý. Thu hồi / xoay vòng:
#       kubectl -n aiops delete secret <sa>-token && chạy lại lệnh này && restart aiops-backend.
#
#   aiops-secrets.sh llm  < .env
#       Secret aiops/aiops-llm, nạp vào pod bằng envFrom. Đọc định dạng dotenv từ stdin và CHỈ giữ
#       OPENAI_API_KEY, LLM_BASE_URL, MODEL_RCA, MODEL_EMBEDDING,
#       LLM_PRICE_{INPUT,CACHED_INPUT,OUTPUT,EMBEDDING}_PER_MTOK;
#       các biến khác bị bỏ, không ghi đi đâu.
#       Từ laptop:  ssh khuathieu-server '~/doan/infra/scripts/aiops-secrets.sh llm' < .env
#
#   aiops-secrets.sh auth
#       Đăng nhập dashboard (MVP-05): sinh mật khẩu ngẫu nhiên cho sre1, sre2, lead1 và SESSION_SECRET.
#       - Secret aiops/aiops-auth (nạp vào pod bằng envFrom): AUTH_<USER>_PASSWORD_HASH (argon2) + SESSION_SECRET.
#       - Secret aiops/aiops-auth-passwords (pod KHÔNG nạp): mật khẩu gốc, để `make urls` in cho người vận hành.
#       Hash tính trong một pod tạm chạy image backend (host không có argon2; dùng đúng tham số của
#       src/services/auth.py). Mật khẩu đi qua stdin, không qua argv.
#       Đã có aiops-auth thì không làm gì. Đổi mật khẩu:
#         kubectl -n aiops delete secret aiops-auth aiops-auth-passwords && chạy lại && restart aiops-backend
#
#   aiops-secrets.sh db
#       PostgreSQL (G3-09, manifests/aiops-db/): sinh mật khẩu ngẫu nhiên cho superuser postgres và hai role
#       aiops_app (owner schema, migration) / aiops_runtime (backend).
#       - Secret aiops/aiops-postgres (CHỈ pod postgres nạp): POSTGRES_PASSWORD, AIOPS_APP_PASSWORD, AIOPS_RUNTIME_PASSWORD.
#       - Secret aiops/aiops-db (aiops-backend nạp bằng envFrom): DATABASE_URL của aiops_runtime.
#       - Secret aiops/aiops-db-app (job migration, CronJob backup): DATABASE_URL của aiops_app.
#       Đã có aiops-postgres thì giữ mật khẩu, chỉ ghi lại aiops-db / aiops-db-app từ đó. Đổi mật khẩu:
#         kubectl -n aiops delete secret aiops-postgres && chạy lại && make aiops-db (đồng bộ role)
#         && restart aiops-postgres (POSTGRES_PASSWORD chỉ dùng lúc initdb) và aiops-backend
#
#   aiops-secrets.sh webhook
#       Token webhook Alertmanager → backend (G3-22, PRD §8.3): sinh ngẫu nhiên một lần, ghi CÙNG giá trị vào
#       - Secret aiops/aiops-webhook (aiops-backend nạp bằng envFrom): ALERTMANAGER_WEBHOOK_TOKEN.
#       - Secret monitoring/alertmanager-aiops-webhook (Alertmanager mount qua alertmanagerSpec.secrets): token.
#       Đã có aiops-webhook thì giữ token, chỉ ghi lại bản ở monitoring. Phải có TRƯỚC `helmfile sync` (pod
#       Alertmanager mount Secret này). Đổi token:
#         kubectl -n aiops delete secret aiops-webhook && chạy lại && restart aiops-backend
#         (Alertmanager tự đọc lại file credentials, không cần restart)
#
#   aiops-secrets.sh changes
#       Token webhook sổ thay đổi `POST /api/v1/changes` (G5-26.1, PRD E.3), TUỲ CHỌN: sinh ngẫu nhiên một lần, ghi
#       Secret aiops/aiops-changes (aiops-backend nạp bằng envFrom, optional): CHANGES_WEBHOOK_TOKEN. Đã có thì giữ.
#       Thiếu Secret → webhook từ chối mọi request (watcher Deployment vẫn chạy). CD (deploy.yml) gửi event bằng
#       GitHub secret CHANGES_WEBHOOK_TOKEN của environment, đặt CÙNG giá trị (người có quyền đọc Secret lấy ra:
#       kubectl -n aiops get secret aiops-changes -o jsonpath='{.data.CHANGES_WEBHOOK_TOKEN}' | base64 -d).
#       Pod chỉ nhận sau khi restart aiops-backend.
#
#   aiops-secrets.sh langfuse  < file-dotenv
#       Langfuse Cloud (G3-10), CHỈ khuathieu-server (testing, project ncs-staging) và production (ncs-prod);
#       k3s-docker không đặt.
#       Secret aiops/aiops-langfuse (aiops-backend nạp bằng envFrom, optional). Đọc dotenv từ stdin, CHỈ giữ
#       LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL, LANGFUSE_TRACING_ENVIRONMENT.
#       Từ laptop:  ssh khuathieu-server 'make -C ~/doan/infra aiops-langfuse-secret' < langfuse-staging.env
#       Pod chỉ nhận sau khi restart aiops-backend. Xoay key: tạo key mới trên Langfuse, chạy lại, restart, xoá key cũ.
#
#   aiops-secrets.sh notify  < file-dotenv
#       Thông báo incident ra Slack (G5-01, PRD E.7), TUỲ CHỌN. Mỗi server một Incoming Webhook của channel RIÊNG
#       (testing ≠ production). Secret aiops/aiops-notify (aiops-backend nạp bằng envFrom, optional). Đọc dotenv từ
#       stdin, CHỈ giữ SLACK_WEBHOOK_URL, DASHBOARD_URL, NOTIFY_CHANNELS, NOTIFY_MIN_SEVERITY, NOTIFY_TIMEOUT_SECONDS.
#       Từ laptop:  ssh khuathieu-server 'make -C ~/doan/infra aiops-notify-secret' < notify-testing.env
#       Pod chỉ nhận sau khi restart aiops-backend. Xoay webhook: tạo URL mới trên Slack, chạy lại, restart, xoá URL cũ.
#
# Không secret nào nằm trong argv, history hay file trong repo. rca-reader và aiops-deployer không đọc
# được secret (infra/manifests/rbac/).
set -euo pipefail
ns="${NAMESPACE:-aiops}"
cmd="${1:?cách dùng: $0 sa-kubeconfigs | llm | auth | db | webhook | changes | langfuse | notify}"
users=(sre1 sre2 lead1)   # khớp ACCOUNTS trong src/services/auth.py
tmp=""  # toàn cục: trap EXIT chạy sau khi hàm đã trả về
trap 'rm -rf "${tmp}"' EXIT

sa_kubeconfigs() {
  local sa token ca
  tmp=$(mktemp -d); chmod 700 "$tmp"
  for sa in remediation-executor chaos-injector; do
    kubectl apply -f - >/dev/null <<EOF
apiVersion: v1
kind: Secret
type: kubernetes.io/service-account-token
metadata:
  name: ${sa}-token
  namespace: ${ns}
  annotations: { kubernetes.io/service-account.name: ${sa} }
EOF
    for _ in $(seq 1 20); do
      token=$(kubectl -n "$ns" get secret "${sa}-token" -o jsonpath='{.data.token}' 2>/dev/null || true)
      [ -n "$token" ] && break; sleep 0.5
    done
    [ -n "$token" ] || { echo "token của $sa chưa được cấp" >&2; exit 1; }
    ca=$(kubectl -n "$ns" get secret "${sa}-token" -o jsonpath='{.data.ca\.crt}')
    (umask 077; cat > "$tmp/${sa}.kubeconfig" <<EOF
apiVersion: v1
kind: Config
clusters:
- name: in-cluster
  cluster: { server: "https://kubernetes.default.svc", certificate-authority-data: "${ca}" }
users:
- name: ${sa}
  user: { token: "$(printf %s "$token" | base64 -d)" }
contexts:
- name: ${sa}
  context: { cluster: in-cluster, user: ${sa} }
current-context: ${sa}
EOF
    )
  done
  kubectl -n "$ns" create secret generic aiops-sa-kubeconfigs \
    --from-file=remediation-executor.kubeconfig="$tmp/remediation-executor.kubeconfig" \
    --from-file=chaos-injector.kubeconfig="$tmp/chaos-injector.kubeconfig" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-sa-kubeconfigs (remediation-executor, chaos-injector)"
}

llm() {
  [ -t 0 ] && { echo "đưa .env qua stdin: $0 llm < .env" >&2; exit 1; }
  tmp=$(mktemp); chmod 600 "$tmp"
  grep -E '^(OPENAI_API_KEY|LLM_BASE_URL|MODEL_RCA|MODEL_EMBEDDING|LLM_PRICE_INPUT_PER_MTOK|LLM_PRICE_CACHED_INPUT_PER_MTOK|LLM_PRICE_OUTPUT_PER_MTOK|LLM_PRICE_EMBEDDING_PER_MTOK)=' \
    | sed -E 's/[[:space:]]+#.*$//; s/^([A-Z_]+)="(.*)"$/\1=\2/' | grep -vE '=$' > "$tmp" || true
  grep -q '^OPENAI_API_KEY=sk-' "$tmp" && ! grep -q '^OPENAI_API_KEY=sk-your' "$tmp" \
    || { echo "thiếu OPENAI_API_KEY thật trong stdin" >&2; exit 1; }
  kubectl -n "$ns" create secret generic aiops-llm --from-env-file="$tmp" --dry-run=client -o yaml \
    | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-llm với khoá: $(cut -d= -f1 "$tmp" | tr '\n' ' ')"
}

auth() {
  local u image hashes
  if kubectl -n "$ns" get secret aiops-auth >/dev/null 2>&1; then
    echo "secret $ns/aiops-auth đã có, giữ nguyên (make urls in mật khẩu; đổi: xem đầu file này)"
    return
  fi
  image=$(kubectl -n "$ns" get deploy aiops-backend -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null || true)
  image="${image:-${BACKEND_IMAGE:-ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:develop}}"
  tmp=$(mktemp -d); chmod 700 "$tmp"
  for u in "${users[@]}"; do
    printf '%s=%s\n' "$u" "$(python3 -c 'import secrets; print(secrets.token_urlsafe(12))')" >> "$tmp/passwords"
  done
  # Pod tạm, không token SA, không mạng ra ngoài cần dùng; in ra AUTH_<USER>_PASSWORD_HASH=...
  hashes=$(kubectl -n "$ns" run "aiops-hash-$$" --rm -i --quiet --restart=Never --image="$image" \
    --overrides='{"spec":{"serviceAccountName":"rca-reader","automountServiceAccountToken":false,"imagePullSecrets":[{"name":"ghcr-pull"}]}}' \
    --command -- python -c '
import sys
from src.services.auth import hash_password
for line in sys.stdin:
    user, pw = line.rstrip("\n").split("=", 1)
    print(f"AUTH_{user.upper()}_PASSWORD_HASH={hash_password(pw)}")
' < "$tmp/passwords")
  for u in "${users[@]}"; do
    grep -q "^AUTH_${u^^}_PASSWORD_HASH=\$argon2id\\$" <<<"$hashes" || { echo "không hash được mật khẩu của $u" >&2; exit 1; }
  done
  { printf '%s\n' "$hashes"
    echo "SESSION_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"; } > "$tmp/auth.env"
  kubectl -n "$ns" create secret generic aiops-auth-passwords --from-env-file="$tmp/passwords" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl -n "$ns" create secret generic aiops-auth --from-env-file="$tmp/auth.env" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-auth (${users[*]} + SESSION_SECRET), $ns/aiops-auth-passwords. Mật khẩu: make urls"
  echo "Pod đang chạy chỉ nhận secret mới sau khi restart: kubectl -n $ns rollout restart deploy/aiops-backend"
}

db() {
  local host="aiops-postgres.${ns}.svc.cluster.local:5432" dbname=aiops
  tmp=$(mktemp -d); chmod 700 "$tmp"
  if ! kubectl -n "$ns" get secret aiops-postgres >/dev/null 2>&1; then
    { for k in POSTGRES_PASSWORD AIOPS_APP_PASSWORD AIOPS_RUNTIME_PASSWORD; do
        printf '%s=%s\n' "$k" "$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
      done; } > "$tmp/postgres.env"
    kubectl -n "$ns" create secret generic aiops-postgres --from-env-file="$tmp/postgres.env" \
      --dry-run=client -o yaml | kubectl apply -f - >/dev/null
    echo "OK: secret $ns/aiops-postgres (mật khẩu mới)"
  else
    echo "secret $ns/aiops-postgres đã có, giữ mật khẩu"
  fi
  # token_urlsafe chỉ có [A-Za-z0-9_-]: đặt thẳng vào URL không cần mã hoá
  local app_pw rt_pw
  app_pw=$(kubectl -n "$ns" get secret aiops-postgres -o jsonpath='{.data.AIOPS_APP_PASSWORD}' | base64 -d)
  rt_pw=$(kubectl -n "$ns" get secret aiops-postgres -o jsonpath='{.data.AIOPS_RUNTIME_PASSWORD}' | base64 -d)
  [ -n "$app_pw" ] && [ -n "$rt_pw" ] || { echo "secret $ns/aiops-postgres thiếu AIOPS_APP_PASSWORD / AIOPS_RUNTIME_PASSWORD" >&2; exit 1; }
  printf 'DATABASE_URL=postgresql://aiops_runtime:%s@%s/%s\n' "$rt_pw" "$host" "$dbname" > "$tmp/db.env"
  printf 'DATABASE_URL=postgresql://aiops_app:%s@%s/%s\n' "$app_pw" "$host" "$dbname" > "$tmp/db-app.env"
  kubectl -n "$ns" create secret generic aiops-db --from-env-file="$tmp/db.env" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl -n "$ns" create secret generic aiops-db-app --from-env-file="$tmp/db-app.env" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-db (aiops_runtime -> backend), $ns/aiops-db-app (aiops_app -> migration, backup)"
}

webhook() {
  local token
  if kubectl -n "$ns" get secret aiops-webhook >/dev/null 2>&1; then
    token=$(kubectl -n "$ns" get secret aiops-webhook -o jsonpath='{.data.ALERTMANAGER_WEBHOOK_TOKEN}' | base64 -d)
    [ -n "$token" ] || { echo "secret $ns/aiops-webhook thiếu ALERTMANAGER_WEBHOOK_TOKEN" >&2; exit 1; }
    echo "secret $ns/aiops-webhook đã có, giữ token"
  else
    token=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  fi
  tmp=$(mktemp -d); chmod 700 "$tmp"
  printf 'ALERTMANAGER_WEBHOOK_TOKEN=%s\n' "$token" > "$tmp/backend.env"
  printf '%s' "$token" > "$tmp/token"   # không xuống dòng: Alertmanager đọc nguyên file làm credentials
  kubectl -n "$ns" create secret generic aiops-webhook --from-env-file="$tmp/backend.env" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl -n monitoring create secret generic alertmanager-aiops-webhook --from-file=token="$tmp/token" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-webhook (backend), monitoring/alertmanager-aiops-webhook (Alertmanager), cùng token"
}

changes() {
  if kubectl -n "$ns" get secret aiops-changes >/dev/null 2>&1; then
    echo "secret $ns/aiops-changes đã có, giữ token"
    return
  fi
  tmp=$(mktemp -d); chmod 700 "$tmp"
  printf 'CHANGES_WEBHOOK_TOKEN=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > "$tmp/backend.env"
  kubectl -n "$ns" create secret generic aiops-changes --from-env-file="$tmp/backend.env" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-changes. Restart để backend nhận: kubectl -n $ns rollout restart deploy/aiops-backend"
}

langfuse() {
  [ -t 0 ] && { echo "đưa dotenv qua stdin: $0 langfuse < file" >&2; exit 1; }
  tmp=$(mktemp); chmod 600 "$tmp"
  grep -E '^(LANGFUSE_PUBLIC_KEY|LANGFUSE_SECRET_KEY|LANGFUSE_BASE_URL|LANGFUSE_TRACING_ENVIRONMENT)=' \
    | sed -E 's/[[:space:]]+#.*$//; s/^([A-Z_]+)="(.*)"$/\1=\2/' | grep -vE '=$' > "$tmp" || true
  grep -q '^LANGFUSE_PUBLIC_KEY=pk-lf-' "$tmp" && grep -q '^LANGFUSE_SECRET_KEY=sk-lf-' "$tmp" \
    || { echo "thiếu LANGFUSE_PUBLIC_KEY=pk-lf-... / LANGFUSE_SECRET_KEY=sk-lf-... trong stdin" >&2; exit 1; }
  kubectl -n "$ns" create secret generic aiops-langfuse --from-env-file="$tmp" --dry-run=client -o yaml \
    | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-langfuse với khoá: $(cut -d= -f1 "$tmp" | tr '\n' ' ')"
  echo "Pod đang chạy chỉ nhận secret mới sau khi restart: kubectl -n $ns rollout restart deploy/aiops-backend"
}

notify() {
  [ -t 0 ] && { echo "đưa dotenv qua stdin: $0 notify < file" >&2; exit 1; }
  tmp=$(mktemp); chmod 600 "$tmp"
  grep -E '^(SLACK_WEBHOOK_URL|DASHBOARD_URL|NOTIFY_CHANNELS|NOTIFY_MIN_SEVERITY|NOTIFY_TIMEOUT_SECONDS)=' \
    | sed -E 's/[[:space:]]+#.*$//; s/^([A-Z_]+)="(.*)"$/\1=\2/' | grep -vE '=$' > "$tmp" || true
  grep -q '^SLACK_WEBHOOK_URL=https://hooks\.slack\.com/' "$tmp" \
    || { echo "thiếu SLACK_WEBHOOK_URL=https://hooks.slack.com/... trong stdin" >&2; exit 1; }
  kubectl -n "$ns" create secret generic aiops-notify --from-env-file="$tmp" --dry-run=client -o yaml \
    | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-notify với khoá: $(cut -d= -f1 "$tmp" | tr '\n' ' ')"
  echo "Pod đang chạy chỉ nhận secret mới sau khi restart: kubectl -n $ns rollout restart deploy/aiops-backend"
}

case "$cmd" in
  sa-kubeconfigs) sa_kubeconfigs ;;
  llm) llm ;;
  auth) auth ;;
  db) db ;;
  webhook) webhook ;;
  changes) changes ;;
  langfuse) langfuse ;;
  notify) notify ;;
  *) echo "lệnh không hợp lệ: $cmd" >&2; exit 2 ;;
esac
