#!/usr/bin/env bash
# Khôi phục DB aiops từ một file dump trong PVC aiops-postgres-backup (G3-09). GHI ĐÈ dữ liệu hiện tại.
#   make aiops-db-restore FILE=aiops-<YYYYMMDDTHHMMSSZ>.dump      (tên file: make aiops-db-backups)
# Dừng aiops-backend trong lúc khôi phục. Bỏ qua mục EXTENSION trong dump: vector thuộc superuser, bootstrap.sql
# tạo lại (make aiops-db chạy ở cuối, đồng bộ lại role và quyền). Pod tạm chạy bằng role aiops_app (Secret aiops-db-app).
set -euo pipefail
ns=aiops
file="${1:-}"
[[ "$file" =~ ^aiops-[0-9]{8}T[0-9]{6}Z\.dump$ ]] || { echo "cách dùng: $0 aiops-<YYYYMMDDTHHMMSSZ>.dump (make aiops-db-backups)" >&2; exit 2; }
image=$(kubectl -n "$ns" get statefulset aiops-postgres -o jsonpath='{.spec.template.spec.containers[0].image}')
replicas=$(kubectl -n "$ns" get deploy aiops-backend -o jsonpath='{.spec.replicas}' 2>/dev/null || echo 1)

overrides=$(FILE="$file" IMAGE="$image" python3 - <<'PY'
import json, os
script = (
    'test -f "/backup/$FILE" || { echo "không có /backup/$FILE" >&2; exit 1; }\n'
    # NetworkPolicy có thể chưa nhận IP của pod mới trong vài giây đầu
    'for i in $(seq 1 15); do pg_isready -q -t 2 -d "$DATABASE_URL" && break; sleep 2; done\n'
    'pg_restore -l "/backup/$FILE" | grep -v " EXTENSION " > /tmp/restore.list\n'
    'pg_restore --clean --if-exists --no-owner -L /tmp/restore.list -d "$DATABASE_URL" "/backup/$FILE"\n'
    'echo "restored $FILE"\n'
)
print(json.dumps({"spec": {
    "automountServiceAccountToken": False,
    "securityContext": {"runAsNonRoot": True, "runAsUser": 999, "runAsGroup": 999,
                        "seccompProfile": {"type": "RuntimeDefault"}},
    "containers": [{
        "name": "restore", "image": os.environ["IMAGE"],
        "command": ["sh", "-ec", script],
        "env": [{"name": "FILE", "value": os.environ["FILE"]}],
        "envFrom": [{"secretRef": {"name": "aiops-db-app"}}],
        "volumeMounts": [{"name": "backup", "mountPath": "/backup", "readOnly": True},
                         {"name": "tmp", "mountPath": "/tmp"}],
        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                            "capabilities": {"drop": ["ALL"]}},
    }],
    "volumes": [{"name": "backup", "persistentVolumeClaim": {"claimName": "aiops-postgres-backup"}},
                {"name": "tmp", "emptyDir": {}}],
}}))
PY
)

echo "Khôi phục $file vào aiops-postgres (aiops-backend tạm dừng, replicas $replicas -> 0)"
kubectl -n "$ns" scale deploy/aiops-backend --replicas=0
trap 'kubectl -n "$ns" scale deploy/aiops-backend --replicas="$replicas"' EXIT
kubectl -n "$ns" run "aiops-db-restore-$(date +%s)" --rm -i --restart=Never --image="$image" \
  --labels=aiops.io/db-client=true --overrides="$overrides"
make -C "$(dirname "$0")/.." aiops-db
