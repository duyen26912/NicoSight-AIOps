#!/usr/bin/env bash
# Asserts the read-only / mutating permission matrix against the live API server.
# Seed of the Track B safety test-suite: every line must hold, or exit 1.
set -uo pipefail
fail=0
check() { # expect sa verb resource namespace
  local expect=$1 sa=$2 verb=$3 res=$4 ns=$5
  local got; got=$(kubectl auth can-i "$verb" "$res" -n "$ns" --as="system:serviceaccount:aiops:$sa" 2>/dev/null)
  if [[ "$got" == "$expect" ]]; then printf "  ok   %-22s %-6s %-26s %-10s -> %s\n" "$sa" "$verb" "$res" "$ns" "$got"
  else printf "  FAIL %-22s %-6s %-26s %-10s -> %s (want %s)\n" "$sa" "$verb" "$res" "$ns" "$got" "$expect"; fail=1; fi
}
echo "rca-reader: sees everything, changes nothing, no secrets"
check yes rca-reader get pods/log boutique
check yes rca-reader list deployments.apps kube-system
check no  rca-reader get secrets boutique
check no  rca-reader delete pods boutique
check no  rca-reader patch deployments.apps boutique
check no  rca-reader create stresschaos.chaos-mesh.org boutique

echo "remediation-executor: only approved-action verbs, only in boutique"
check yes remediation-executor patch deployments.apps boutique
check yes remediation-executor patch deployments.apps/scale boutique
check yes remediation-executor delete pods boutique
check no  remediation-executor delete deployments.apps boutique
check no  remediation-executor delete pods monitoring
check no  remediation-executor patch deployments.apps kube-system
check no  remediation-executor get secrets boutique
check no  remediation-executor create stresschaos.chaos-mesh.org boutique

echo "chaos-injector: only chaos CRs, only in boutique"
check yes chaos-injector create stresschaos.chaos-mesh.org boutique
check no  chaos-injector create stresschaos.chaos-mesh.org monitoring
check no  chaos-injector delete pods boutique
check no  chaos-injector patch deployments.apps boutique

echo "aiops-deployer (CD runner): only the backend Deployment/Service, only in aiops"
check yes aiops-deployer patch deployments.apps aiops
check yes aiops-deployer patch services aiops
check no  aiops-deployer delete deployments.apps aiops
check no  aiops-deployer create pods aiops
check no  aiops-deployer get secrets aiops
check no  aiops-deployer create rolebindings.rbac.authorization.k8s.io aiops
check no  aiops-deployer patch deployments.apps boutique
check no  aiops-deployer patch deployments.apps monitoring

exit $fail
