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
#       OPENAI_API_KEY, LLM_BASE_URL, MODEL_RCA, LLM_PRICE_INPUT_PER_MTOK, LLM_PRICE_OUTPUT_PER_MTOK;
#       các biến khác bị bỏ, không ghi đi đâu.
#       Từ laptop:  ssh khuathieu-server '~/doan/infra/scripts/aiops-secrets.sh llm' < .env
#
# Không secret nào nằm trong argv, history hay file trong repo. rca-reader và aiops-deployer không đọc
# được secret (infra/manifests/rbac/).
set -euo pipefail
ns="${NAMESPACE:-aiops}"
cmd="${1:?cách dùng: $0 sa-kubeconfigs | llm}"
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
  grep -E '^(OPENAI_API_KEY|LLM_BASE_URL|MODEL_RCA|LLM_PRICE_INPUT_PER_MTOK|LLM_PRICE_OUTPUT_PER_MTOK)=' \
    | sed -E 's/[[:space:]]+#.*$//; s/^([A-Z_]+)="(.*)"$/\1=\2/' | grep -vE '=$' > "$tmp" || true
  grep -q '^OPENAI_API_KEY=sk-' "$tmp" && ! grep -q '^OPENAI_API_KEY=sk-your' "$tmp" \
    || { echo "thiếu OPENAI_API_KEY thật trong stdin" >&2; exit 1; }
  kubectl -n "$ns" create secret generic aiops-llm --from-env-file="$tmp" --dry-run=client -o yaml \
    | kubectl apply -f - >/dev/null
  echo "OK: secret $ns/aiops-llm với khoá: $(cut -d= -f1 "$tmp" | tr '\n' ' ')"
}

case "$cmd" in
  sa-kubeconfigs) sa_kubeconfigs ;;
  llm) llm ;;
  *) echo "lệnh không hợp lệ: $cmd" >&2; exit 2 ;;
esac
