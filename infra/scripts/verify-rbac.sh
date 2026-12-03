#!/usr/bin/env bash
# Asserts the read-only / mutating permission matrix against the live API server.
# Seed of the Track B safety test-suite: every line must hold, or exit 1.
set -uo pipefail
fail=0
NS=${APP_NAMESPACE:-boutique}   # G4-19: namespace app (Makefile export từ targets/<TARGET>.env)
check() { # expect sa verb resource namespace
  local expect=$1 sa=$2 verb=$3 res=$4 ns=$5
  local got; got=$(kubectl auth can-i "$verb" "$res" -n "$ns" --as="system:serviceaccount:aiops:$sa" 2>/dev/null)
  if [[ "$got" == "$expect" ]]; then printf "  ok   %-22s %-6s %-26s %-10s -> %s\n" "$sa" "$verb" "$res" "$ns" "$got"
  else printf "  FAIL %-22s %-6s %-26s %-10s -> %s (want %s)\n" "$sa" "$verb" "$res" "$ns" "$got" "$expect"; fail=1; fi
}
echo "rca-reader: sees everything, changes nothing, no secrets"
check yes rca-reader get pods/log "$NS"
check yes rca-reader list deployments.apps kube-system
check no  rca-reader get secrets "$NS"
check no  rca-reader delete pods "$NS"
check no  rca-reader patch deployments.apps "$NS"
check no  rca-reader create stresschaos.chaos-mesh.org "$NS"
check no  rca-reader get secrets/aiops-db aiops
check no  rca-reader get secrets/aiops-postgres aiops
check no  rca-reader list secrets aiops
check no  rca-reader create pods/exec aiops

echo "remediation-executor: only approved-action verbs, only in $NS"
check yes remediation-executor patch deployments.apps "$NS"
check yes remediation-executor patch deployments.apps/scale "$NS"
check yes remediation-executor delete pods "$NS"
check no  remediation-executor delete deployments.apps "$NS"
check no  remediation-executor delete pods monitoring
check no  remediation-executor patch deployments.apps kube-system
check no  remediation-executor get secrets "$NS"
check no  remediation-executor create stresschaos.chaos-mesh.org "$NS"

if [[ "${WITH_CHAOS:-1}" == 1 ]]; then
echo "chaos-injector: only chaos CRs + the bad-deploy Deployment (G5-26.3), only in $NS"
check yes chaos-injector create stresschaos.chaos-mesh.org "$NS"
check no  chaos-injector create stresschaos.chaos-mesh.org monitoring
check no  chaos-injector delete pods "$NS"
check no  chaos-injector patch deployments.apps "$NS"
check yes chaos-injector patch deployments.apps/productcatalogservice "$NS"
check no  chaos-injector patch deployments.apps/frontend "$NS"
check no  chaos-injector patch deployments.apps/scale "$NS"
check no  chaos-injector delete deployments.apps/productcatalogservice "$NS"
check no  chaos-injector patch deployments.apps/productcatalogservice aiops
# Chaos Mesh webhook kiểm SubjectAccessReview với resource = lower(kind) ("schedule", số ít), không qua discovery
# như can-i: gửi SAR thô (MVP-25). Mọi kind trong chaos-examples phải qua được.
sar() { # sa resource namespace
  local sa=$1 res=$2 ns=$3 got
  got=$(kubectl create -o jsonpath='{.status.allowed}' -f - <<SAR 2>/dev/null
apiVersion: authorization.k8s.io/v1
kind: SubjectAccessReview
spec:
  user: system:serviceaccount:aiops:$sa
  groups: [system:serviceaccounts, "system:serviceaccounts:aiops", system:authenticated]
  resourceAttributes: { namespace: $ns, verb: create, group: chaos-mesh.org, resource: $res }
SAR
)
  if [[ "$got" == "true" ]]; then printf "  ok   %-22s SAR    %-26s %-10s -> allowed\n" "$sa" "$res" "$ns"
  else printf "  FAIL %-22s SAR    %-26s %-10s -> %s (want true)\n" "$sa" "$res" "$ns" "${got:-error}"; fail=1; fi
}
for kind in $(grep -h '^kind:' "$(dirname "$0")/../manifests/chaos-examples/"*.yaml | awk '{print tolower($2)}' | sort -u); do
  sar chaos-injector "$kind" "$NS"
done
else
echo "chaos-injector: WITH_CHAOS=0 -> không có quyền gì trong $NS"
check no  chaos-injector create stresschaos.chaos-mesh.org "$NS"
check no  chaos-injector create podchaos.chaos-mesh.org "$NS"
check no  chaos-injector patch deployments.apps/productcatalogservice "$NS"
fi

echo "aiops-deployer (CD runner): only the backend Deployment/Service, only in aiops"
check yes aiops-deployer patch deployments.apps aiops
check yes aiops-deployer patch services aiops
check no  aiops-deployer delete deployments.apps aiops
check no  aiops-deployer create pods aiops
check no  aiops-deployer get secrets aiops
check no  aiops-deployer get secrets/aiops-db aiops
check no  aiops-deployer patch statefulsets.apps aiops
check no  aiops-deployer patch networkpolicies.networking.k8s.io aiops
check no  aiops-deployer create rolebindings.rbac.authorization.k8s.io aiops
check no  aiops-deployer patch deployments.apps "$NS"
check no  aiops-deployer patch deployments.apps monitoring

exit $fail
