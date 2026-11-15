#!/usr/bin/env bash
# Writes a kubeconfig that authenticates as one aiops ServiceAccount (time-limited token).
# Used for local development of the agent/executor before they run in-cluster.
#   ./sa-kubeconfig.sh rca-reader [duration] > reader.kubeconfig
set -euo pipefail
SA="${1:?serviceaccount name}"; DURATION="${2:-168h}"
SERVER="${SERVER:-$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')}"
CA="$(kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')"
TOKEN="$(kubectl -n aiops create token "$SA" --duration="$DURATION")"
cat <<EOF
apiVersion: v1
kind: Config
clusters:
- name: aiops
  cluster: { server: "$SERVER", certificate-authority-data: "$CA" }
users:
- name: $SA
  user: { token: "$TOKEN" }
contexts:
- name: $SA
  context: { cluster: aiops, user: $SA }
current-context: $SA
EOF
