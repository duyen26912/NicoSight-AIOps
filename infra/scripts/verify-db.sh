#!/usr/bin/env bash
# G3-09: kiểm PostgreSQL của aiops (manifests/aiops-db/) trên cluster thật. Gọi từ `make verify`.
# Mỗi dòng "FAIL" làm script thoát 1; "warn" chỉ in ra.
set -uo pipefail
ns=aiops
fail=0
ok()   { printf "  ok   %s\n" "$*"; }
bad()  { printf "  FAIL %s\n" "$*"; fail=1; }
warn() { printf "  warn %s\n" "$*"; }
# sql <câu lệnh>: chạy bằng superuser qua socket trong pod, in giá trị (không header)
sql() { kubectl -n "$ns" exec aiops-postgres-0 -c postgres -- psql -X -qtA -U postgres -d aiops -c "$1" 2>/dev/null; }
image=$(kubectl -n "$ns" get statefulset aiops-postgres -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null)

echo "PostgreSQL (aiops-postgres)"
ready=$(kubectl -n "$ns" get pod aiops-postgres-0 -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
[[ "$ready" == True ]] && ok "pod aiops-postgres-0 Ready ($image)" || bad "pod aiops-postgres-0 chưa Ready (${ready:-không có}): make aiops-db"
pvc=$(kubectl -n "$ns" get pvc data-aiops-postgres-0 -o jsonpath='{.status.phase}' 2>/dev/null)
[[ "$pvc" == Bound ]] && ok "PVC data-aiops-postgres-0 Bound" || bad "PVC data-aiops-postgres-0: ${pvc:-không có}"
svc=$(kubectl -n "$ns" get svc aiops-postgres -o jsonpath='{.spec.type}' 2>/dev/null)
[[ "$svc" == ClusterIP ]] && ok "Service aiops-postgres ClusterIP (không NodePort)" || bad "Service aiops-postgres: ${svc:-không có}"

v=$(sql "select extversion from pg_extension where extname='vector'")
[[ -n "$v" ]] && ok "extension vector $v" || bad "extension vector chưa bật (make aiops-db)"
owner=$(sql "select pg_get_userbyid(datdba) from pg_database where datname='aiops'")
[[ "$owner" == aiops_app ]] && ok "database aiops owner = aiops_app" || bad "owner database aiops = '${owner}'"
roles=$(sql "select string_agg(rolname||':'||rolsuper::int||rolcreaterole::int||rolbypassrls::int, ' ' order by rolname) from pg_roles where rolname in ('aiops_app','aiops_runtime')")
[[ "$roles" == "aiops_app:000 aiops_runtime:000" ]] && ok "role aiops_app, aiops_runtime: không superuser/createrole/bypassrls" || bad "role: '$roles'"
c=$(sql "select has_schema_privilege('aiops_runtime','public','CREATE')")
[[ "$c" == f ]] && ok "aiops_runtime không CREATE được trong schema public" || bad "aiops_runtime CREATE trên public = '$c'"
if [[ "$(sql "select to_regclass('public.audit_log') is not null")" == t ]]; then
  p=$(sql "select has_table_privilege('aiops_runtime','public.audit_log','UPDATE') or has_table_privilege('aiops_runtime','public.audit_log','DELETE') or has_table_privilege('aiops_runtime','public.audit_log','TRUNCATE')")
  [[ "$p" == f ]] && ok "aiops_runtime không UPDATE/DELETE/TRUNCATE audit_log" || bad "aiops_runtime sửa/xoá được audit_log"
else
  warn "chưa có bảng audit_log (G3-13): bỏ qua kiểm quyền audit"
fi

echo "Secret"
for s in aiops-postgres aiops-db aiops-db-app; do
  kubectl -n "$ns" get secret "$s" >/dev/null 2>&1 && ok "secret $s" || bad "thiếu secret $s (make aiops-db-secret)"
done
url=$(kubectl -n "$ns" get secret aiops-db -o jsonpath='{.data.DATABASE_URL}' 2>/dev/null | base64 -d 2>/dev/null)
[[ "$url" == postgresql://aiops_runtime:*@aiops-postgres.$ns.svc.cluster.local:5432/aiops ]] \
  && ok "aiops-db DATABASE_URL dùng role aiops_runtime" || bad "aiops-db DATABASE_URL không đúng role aiops_runtime / host"
unset url
envfrom=$(kubectl -n "$ns" get deploy aiops-backend -o jsonpath='{.spec.template.spec.containers[0].envFrom[*].secretRef.name}' 2>/dev/null)
[[ " $envfrom " == *" aiops-db "* ]] && ok "aiops-backend nạp secret aiops-db" || bad "aiops-backend không nạp aiops-db (envFrom: '$envfrom')"
[[ " $envfrom " != *" aiops-db-app "* && " $envfrom " != *" aiops-postgres "* ]] \
  && ok "aiops-backend không nạp aiops-db-app / aiops-postgres" || bad "aiops-backend nạp secret của role owner/superuser"

echo "NetworkPolicy (pod tạm, không token SA)"
kubectl -n "$ns" get networkpolicy aiops-postgres >/dev/null 2>&1 && ok "NetworkPolicy aiops-postgres" || bad "thiếu NetworkPolicy aiops-postgres"
# probe <nhãn db-client: true|false>: in exit code của pg_isready (0 = nhận kết nối, 2 = không trả lời).
# Không dùng `kubectl run -i`: attach có thể lỡ output của pod chạy nhanh; đọc logs sau khi pod xong.
probe() {
  local label=$1 run="aiops-dbprobe-$1-$$"
  kubectl -n "$ns" run "$run" --restart=Never --image="$image" --labels="aiops.io/db-client=$label" \
    --overrides='{"spec":{"automountServiceAccountToken":false,"securityContext":{"runAsNonRoot":true,"runAsUser":999,"seccompProfile":{"type":"RuntimeDefault"}}}}' \
    --command -- sh -c 'rc=2; for i in 1 2 3 4 5; do pg_isready -q -h aiops-postgres -p 5432 -t 3; rc=$?; [ "$rc" = 0 ] && break; [ "$0" = false ] && break; sleep 2; done; echo "rc=$rc"' "$label" >/dev/null 2>&1
  kubectl -n "$ns" wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$run" --timeout=90s >/dev/null 2>&1
  kubectl -n "$ns" logs "$run" 2>/dev/null | sed -n 's/^rc=//p'
  kubectl -n "$ns" delete pod "$run" --wait=false >/dev/null 2>&1
}
r=$(probe true);  [[ "$r" == 0 ]] && ok "pod có aiops.io/db-client=true vào được 5432" || bad "pod có nhãn db-client không vào được 5432 (rc=${r:-?})"
r=$(probe false); [[ "$r" == 2 ]] && ok "pod không có nhãn bị chặn ở 5432" || bad "pod không có nhãn vẫn vào được / lỗi khác (rc=${r:-?}, muốn 2)"

echo "Backup"
sched=$(kubectl -n "$ns" get cronjob aiops-postgres-backup -o jsonpath='{.spec.schedule} {.spec.timeZone}' 2>/dev/null)
[[ -n "$sched" ]] && ok "CronJob aiops-postgres-backup ($sched)" || bad "thiếu CronJob aiops-postgres-backup"
last=$(kubectl -n "$ns" get cronjob aiops-postgres-backup -o jsonpath='{.status.lastSuccessfulTime}' 2>/dev/null)
[[ -n "$last" ]] && ok "backup thành công gần nhất: $last" || warn "chưa có backup thành công nào (make aiops-db-backup)"

echo "Backend -> DB"
health=$(kubectl get --raw "/api/v1/namespaces/$ns/services/aiops-backend:8000/proxy/health" 2>/dev/null)
if [[ -z "$health" ]]; then
  warn "aiops-backend chưa trả lời /health (chưa deploy?)"
else
  db=$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]).get("db") or {}; print("ok" if d.get("ok") else json.dumps(d))' "$health")
  [[ "$db" == ok ]] && ok "aiops-backend /health: db ok" || bad "aiops-backend /health db: $db"
fi

exit $fail
