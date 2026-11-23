#!/usr/bin/env bash
# Use an operator kubeconfig. The CD deployer cannot create Jobs or read Secrets.
set -euo pipefail
image="${1:?usage: aiops-db-migrate.sh <backend-image>}"
root=$(cd "$(dirname "$0")/.." && pwd)
kube="${KUBECTL:-kubectl}"
# kubectl renders the image override without interpolating it into YAML or shell code.
job=$("$kube" set image --local -f "$root/jobs/aiops-db-migrate.yaml" "migrate=$image" -o yaml \
  | "$kube" create -f - -o name)
if ! "$kube" -n aiops wait --for=condition=complete "$job" --timeout=300s; then
  "$kube" -n aiops logs "$job" --all-containers=true || true
  "$kube" -n aiops describe "$job"
  exit 1
fi
"$kube" -n aiops logs "$job"
