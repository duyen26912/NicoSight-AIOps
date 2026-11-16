#!/usr/bin/env bash
# Tạo/cập nhật secret ghcr-pull (namespace aiops) để k3s kéo image private trên GHCR
# (aiops-backend, aiops-web). Chạy trên server bằng kubeconfig admin; token đọc từ stdin,
# không nằm trong argv, history hay file.
#
#   Token: classic PAT, CHỈ scope read:packages (fine-grained PAT chưa kéo được package của org).
#   Từ laptop:   printf %s "$TOKEN" | ssh khuathieu-server '~/doan/infra/scripts/ghcr-pull-secret.sh <github-user>'
#   Trên server: make ghcr-pull-secret GHCR_USER=<github-user>   (dán token khi được hỏi)
#
# Token hết hạn / bị thu hồi -> pod mới bị ImagePullBackOff: tạo token mới và chạy lại.
set -euo pipefail
user="${1:?cách dùng: $0 <github-user>  (token qua stdin)}"
ns="${NAMESPACE:-aiops}"

if [ -t 0 ]; then read -rsp "GHCR token (read:packages): " token; echo >&2; else IFS= read -r token || true; fi
[ -n "${token:-}" ] || { echo "thiếu token trên stdin" >&2; exit 1; }

# Kiểm token trước khi ghi: phải lấy được token pull cho aiops-backend.
code=$(curl -s -o /dev/null -w '%{http_code}' -u "${user}:${token}" \
  "https://ghcr.io/token?scope=repository:ai20k-build-phase-cohort-5/p-060/aiops-backend:pull&service=ghcr.io")
[ "$code" = 200 ] || { echo "GHCR từ chối token (HTTP $code): cần classic PAT có read:packages, user có quyền đọc repo" >&2; exit 1; }

auth=$(printf '%s:%s' "$user" "$token" | base64 -w0)
printf '{"auths":{"ghcr.io":{"auth":"%s"}}}' "$auth" \
  | kubectl -n "$ns" create secret generic ghcr-pull --type=kubernetes.io/dockerconfigjson \
      --from-file=.dockerconfigjson=/dev/stdin --dry-run=client -o yaml \
  | kubectl apply -f -
echo "OK: secret $ns/ghcr-pull"
