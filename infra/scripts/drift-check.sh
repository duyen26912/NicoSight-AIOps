#!/usr/bin/env bash
# Lệch giữa repo (theo target) và cluster đang chạy? CHỈ ĐỌC: kubectl diff (server-side dry-run) + helm get values.
#   make drift-check                 # server của nhóm (mặc định)
#   make TARGET=customer drift-check # cluster khác
# Exit 0 = không lệch; 1 = có lệch (in ra); 2 = lỗi khi kiểm.
#
# Phần do CD quản lý (image, APP_ENV, APP_VERSION của aiops-backend/aiops-web) lấy theo giá trị đang chạy, như
# deploy.yml thay, để chỉ báo lệch THẬT. Đặt AIOPS_IMAGE_TAG thì so đúng tag đó (cluster không có CD).
set -uo pipefail
R=${1:?usage: drift-check.sh <render dir>}
cd "$(dirname "$0")/.."
KUBECTL=${KUBECTL:-kubectl}
drift=0; err=0
tmp=$(mktemp -d); trap 'rm -r "$tmp"' EXIT

echo "target: APP_NAMESPACE=${APP_NAMESPACE:-boutique} WITH_BOUTIQUE=${WITH_BOUTIQUE:-1} APP_PROFILE=${APP_PROFILE:--} WITH_CHAOS=${WITH_CHAOS:-1} EXPOSE=${EXPOSE:-nodeport} AIOPS_IMAGE_TAG=${AIOPS_IMAGE_TAG:--}"

# ---- aiops: thay như deploy.yml bằng giá trị đang chạy ----
mkdir -p "$tmp/aiops"
for app in backend web; do
  src="$R/manifests/aiops/$app.yaml"
  if [[ -z "${AIOPS_IMAGE_TAG:-}" ]] && img=$($KUBECTL -n aiops get deploy "aiops-$app" -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null); then
    tag=${img##*:}
    envv=$($KUBECTL -n aiops get deploy "aiops-$app" -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="APP_ENV")].value}')
    ver=$($KUBECTL -n aiops get deploy "aiops-$app" -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="APP_VERSION")].value}')
    # render.py ghi YAML dạng block (name:/value: hai dòng), không phải flow như nguồn: thay theo cặp dòng.
    python3 - "$src" "$tag" "$envv" "$ver" > "$tmp/aiops/$app.yaml" <<'PY'
import sys, yaml
src, tag, env, ver = sys.argv[1:]
docs = [d for d in yaml.safe_load_all(open(src)) if d]
for d in docs:
    if d.get("kind") != "Deployment":
        continue
    spec = d["spec"]["template"]["spec"]
    for c in (spec.get("initContainers") or []) + spec["containers"]:
        if "/aiops-" in c.get("image", ""):
            c["image"] = c["image"].rsplit(":", 1)[0] + ":" + tag
        for e in c.get("env") or []:
            if e.get("name") == "APP_ENV" and env:
                e["value"] = env
            if e.get("name") == "APP_VERSION" and ver:
                e["value"] = ver
print(yaml.safe_dump_all(docs, sort_keys=False))
PY
  else
    cp "$src" "$tmp/aiops/$app.yaml"
  fi
done

check() { # label, kubectl diff args...
  local label=$1; shift
  local out rc
  out=$($KUBECTL diff "$@" 2>&1); rc=$?
  case $rc in
    0) printf "  ok     %s\n" "$label" ;;
    1) printf "  DRIFT  %s\n" "$label"; echo "$out" | grep -E '^[-+][^-+]' | grep -vE '^[-+] *generation:' | sed 's/^/         /' | head -40; drift=1 ;;
    *) printf "  ERROR  %s\n" "$label"; echo "$out" | head -5 | sed 's/^/         /'; err=1 ;;
  esac
}

echo "Manifests (kubectl diff)"
check namespaces -f "$R/manifests/namespaces/"
check rbac       -f "$R/manifests/rbac/"
check monitoring -f "$R/manifests/monitoring/"
check aiops      -f "$tmp/aiops/"
check aiops-db   -f manifests/aiops-db/
if [[ "${APP_NAMESPACE:-boutique}" == boutique ]]; then
  check dashboards -k dashboards/
else
  python3 dashboards/gen.py "$tmp/dashboards" >/dev/null && cp dashboards/kustomization.yaml "$tmp/dashboards/"
  check dashboards -k "$tmp/dashboards/"
fi
[[ "${WITH_BOUTIQUE:-1}" == 1 ]] && check boutique -k manifests/boutique/

echo "Helm releases (helmfile state vs helm get values)"
if ! state=$(cd helm && helmfile build 2>/dev/null); then
  echo "  ERROR  helmfile build"; err=1
else
  echo "$state" > "$tmp/state.yaml"
  helm list -A -o json > "$tmp/releases.json" 2>/dev/null || echo '[]' > "$tmp/releases.json"
  for rel in $(python3 -c 'import sys,yaml; [print(r["name"]+":"+r["namespace"]) for r in yaml.safe_load(open(sys.argv[1]))["releases"]]' "$tmp/state.yaml"); do
    name=${rel%%:*}; ns=${rel#*:}
    helm -n "$ns" get values "$name" -o yaml > "$tmp/$name.live" 2>/dev/null || { echo "  DRIFT  $name: chưa cài"; drift=1; continue; }
    res=$(python3 - "$tmp/state.yaml" "$tmp/releases.json" "$tmp/$name.live" "$name" <<'PY'
import json, sys, yaml
state, releases, live, name = sys.argv[1:]
r = next(r for r in yaml.safe_load(open(state))["releases"] if r["name"] == name)
def merge(a, b):  # deep merge như helm (map hợp, giá trị khác ghi đè)
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = merge(a.get(k), v) if k in a else v
        return out
    return b
want = {}
for f in r.get("values") or []:
    want = merge(want, yaml.safe_load(open("helm/" + f)) or {})
got = yaml.safe_load(open(live)) or {}
installed = next((x for x in json.load(open(releases)) if x["name"] == name), {})
chart_ok = installed.get("chart", "").endswith("-" + str(r.get("version")))
msg = []
if not chart_ok:
    msg.append(f"chart {installed.get('chart')} != {r.get('version')}")
if got != want:
    keys = sorted(set(want) | set(got))
    msg.append("values khác ở: " + ", ".join(k for k in keys if want.get(k) != got.get(k)))
print("; ".join(msg) or "OK")
PY
)
    if [[ "$res" == OK ]]; then printf "  ok     %s\n" "$name"; else printf "  DRIFT  %s: %s\n" "$name" "$res"; drift=1; fi
  done
fi

if (( err )); then echo "=> LỖI khi kiểm (xem trên)"; exit 2; fi
if (( drift )); then echo "=> CÓ LỆCH giữa repo và cluster"; exit 1; fi
echo "=> không lệch"
