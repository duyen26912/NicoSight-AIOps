# ITOPS-03 live environment.
#
# On your laptop:          make push            (rsync infra/ to the server)
#                          make remote-up       (push + `make up` on the server)
# On the server (no sudo): make up | status | verify | urls | down
# One-time, needs root:    sudo ./bootstrap/install-k3s.sh $USER
SHELL := /bin/bash
.DEFAULT_GOAL := up
HOST ?= khuathieu-server
REMOTE_DIR ?= ~/doan/infra
export PATH := $(HOME)/.local/bin:$(PATH)
export KUBECONFIG ?= $(HOME)/.kube/config
KUBECTL ?= kubectl
IMAGE ?= ghcr.io/ai20k-build-phase-cohort-5/p-060/aiops-backend:main
export KUBECTL

# ---- Target (G4-19): một bộ manifest, nhiều cluster ----
# Không đặt TARGET = server của nhóm (khuathieu-server, k3s-docker, doan-prod): mọi giá trị mặc định dưới đây
# cho ra đúng manifest như trước G4-19 (make drift-check: kubectl diff trên cluster phải rỗng).
# Cluster khác: make TARGET=<tên> up  -> đọc targets/<tên>.env (xem targets/customer.env.example).
# G4-25: cấu hình riêng của server, không vào git (local.env, gitignore; `make push` không xoá). doan-prod:
#   PUBLIC_SITE = hieukd     -> helm values/public/hieukd/ + ConfigMap aiops-public (make aiops-public)
-include local.env
PUBLIC_SITE ?=
export PUBLIC_SITE
TARGET ?=
ifneq ($(TARGET),)
include targets/$(TARGET).env
endif
APP_NAMESPACE ?= boutique
WITH_BOUTIQUE ?= 1
WITH_CHAOS ?= 1
EXPOSE ?= nodeport
AIOPS_IMAGE_TAG ?=
AIOPS_APP_ENV ?=
APP_PROFILE ?=
export APP_NAMESPACE WITH_BOUTIQUE WITH_CHAOS EXPOSE AIOPS_IMAGE_TAG AIOPS_APP_ENV APP_PROFILE
R := out/render

.PHONY: aiops-db-migrate
aiops-db-migrate:  ## migration as aiops_app; operator kubeconfig, not CD
	bash ./scripts/aiops-db-migrate.sh "$(IMAGE)"

.PHONY: render drift-check alerts dashboards up tools namespaces secrets charts boutique rbac monitoring wait status verify urls \
        aiops aiops-public aiops-secrets aiops-llm-secret aiops-auth-secret aiops-demo-login aiops-turnstile-secret aiops-webhook-secret aiops-webhook aiops-changes-secret aiops-langfuse-secret aiops-notify-secret aiops-db-secret aiops-db aiops-db-backup aiops-db-backups aiops-db-restore aiops-db-psql kubeconfigs deployer-kubeconfig ghcr-pull-secret chaos-list chaos-clear down push remote-up $(addprefix chaos-,$(foreach c,$(CHAOS),$(word 1,$(subst :, ,$(c)))))

up: tools namespaces secrets charts boutique rbac monitoring dashboards aiops-db aiops wait status
	@echo; echo "Environment ready. 'make urls' for endpoints, 'make verify' for checks."

# Manifest theo target vào $(R) (scripts/render.py). Mọi target apply/delete manifest đều qua đây.
render:
	@python3 scripts/render.py $(R)

# So manifest + helm values của target với cluster đang chạy, KHÔNG sửa gì (kubectl diff + helm get values).
# Chạy trước khi `make up` trên một server đã có stack: exit 0 = không lệch.
drift-check: render
	@./scripts/drift-check.sh $(R)

tools:
	@./scripts/install-tools.sh

namespaces: render
	$(KUBECTL) apply -f $(R)/manifests/namespaces/

secrets:
	@$(KUBECTL) -n monitoring get secret grafana-admin >/dev/null 2>&1 || { \
	  pw=$$(head -c 18 /dev/urandom | base64 | tr -d '/+='); \
	  $(KUBECTL) -n monitoring create secret generic grafana-admin \
	    --from-literal=admin-user=admin --from-literal=admin-password="$$pw" >/dev/null; \
	  echo "grafana-admin secret created (make urls shows the password)"; }
	@$(MAKE) --no-print-directory aiops-webhook-secret   # Alertmanager mounts it: must exist before charts

charts:
	cd helm && helmfile sync

boutique:
ifeq ($(WITH_BOUTIQUE),1)
	$(KUBECTL) apply -k manifests/boutique/
else
	@echo "WITH_BOUTIQUE=0: bỏ qua Online Boutique (app có sẵn trong namespace $(APP_NAMESPACE))"
endif

rbac: render
	@$(KUBECTL) get namespace $(APP_NAMESPACE) >/dev/null || { echo "Thiếu namespace $(APP_NAMESPACE) (app phải có trước khi cấp quyền)"; exit 1; }
	$(KUBECTL) apply -f $(R)/manifests/rbac/

monitoring: render
	@if ls $(R)/manifests/monitoring/*.yaml >/dev/null 2>&1; then $(KUBECTL) apply -f $(R)/manifests/monitoring/; fi

dashboards:   ## regenerate dashboard JSON and load into Grafana
ifeq ($(APP_NAMESPACE),boutique)
	python3 dashboards/gen.py
	$(KUBECTL) apply -k dashboards/
else
	python3 dashboards/gen.py $(R)/dashboards
	cp dashboards/kustomization.yaml $(R)/dashboards/
	$(KUBECTL) apply -k $(R)/dashboards/
endif

aiops: render aiops-public
	$(KUBECTL) apply -f $(R)/manifests/aiops/

# G4-25: ConfigMap aiops/aiops-public (domain cookie, host công cụ) từ public/$(PUBLIC_SITE)/backend.env.
# Không đặt PUBLIC_SITE: không làm gì (testing / bench: cookie host-only). Đổi nội dung -> restart backend.
aiops-public:
ifneq ($(PUBLIC_SITE),)
	$(KUBECTL) -n aiops create configmap aiops-public --from-env-file=public/$(PUBLIC_SITE)/backend.env \
	  --dry-run=client -o yaml | $(KUBECTL) apply -f -
endif

wait:
ifeq ($(WITH_BOUTIQUE),1)
	$(KUBECTL) -n boutique wait --for=condition=Available deploy --all --timeout=600s
else
	$(KUBECTL) -n aiops wait --for=condition=Available deploy --all --timeout=600s
endif

status:
	@$(KUBECTL) get pods -A --sort-by=.metadata.namespace
	@echo; $(KUBECTL) top pods -A --sort-by=memory 2>/dev/null | head -15 || true
	@echo; free -h

verify:
	./scripts/verify-rbac.sh
	./scripts/verify-db.sh
	./scripts/smoke-test.sh

urls:
ifeq ($(EXPOSE),clusterip)
	@echo "EXPOSE=clusterip: không NodePort. Mở bằng port-forward (mỗi lệnh một terminal):"
	@echo "  Dashboard     $(KUBECTL) -n aiops port-forward svc/aiops-web 3000:3000           -> http://127.0.0.1:3000"
	@echo "  Grafana       $(KUBECTL) -n monitoring port-forward svc/kps-grafana 3001:80      -> http://127.0.0.1:3001"
	@echo "  Prometheus    $(KUBECTL) -n monitoring port-forward svc/kps-prometheus 9090:9090"
	@echo "  Alertmanager  $(KUBECTL) -n monitoring port-forward svc/kps-alertmanager 9093:9093"
	@echo "  Jaeger UI     $(KUBECTL) -n monitoring port-forward svc/jaeger 16686:16686"
	@echo "  OTLP cho app: otel-collector.monitoring.svc.cluster.local:4317 (gRPC) / :4318 (HTTP)"
	@echo "  Grafana admin / $$($(KUBECTL) -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d)"
	@echo "  Dashboard     $$($(KUBECTL) -n aiops get secret aiops-auth-passwords -o go-template='{{range $$u, $$p := .data}}{{$$u}} / {{base64decode $$p}}   {{end}}' 2>/dev/null || echo '(chưa có: make aiops-auth-secret)')"
else
	@ip=$$(ip -4 -o addr show tailscale0 | awk '{print $$4}' | cut -d/ -f1); \
	echo "Reachable over Tailscale only:"; \
	echo "  Online Boutique  http://$$ip:30080"; \
	echo "  Grafana          http://$$ip:30300   admin / $$($(KUBECTL) -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d)"; \
	echo "  Prometheus       http://$$ip:30090"; \
	echo "  Alertmanager     http://$$ip:30093"; \
	echo "  Jaeger UI        http://$$ip:30686"; \
	echo "  Dashboard        http://$$ip:30030   $$($(KUBECTL) -n aiops get secret aiops-auth-passwords -o go-template='{{range $$u, $$p := .data}}{{$$u}} / {{base64decode $$p}}   {{end}}' 2>/dev/null || echo '(chưa có: make aiops-auth-secret)')"; \
	echo "  kubectl (laptop) scp $(HOST):~/.kube/config-tailscale ~/.kube/itops03 && KUBECONFIG=~/.kube/itops03 kubectl get nodes"
endif

kubeconfigs:
	@mkdir -p out && chmod 700 out
	./scripts/sa-kubeconfig.sh rca-reader > out/rca-reader.kubeconfig
	./scripts/sa-kubeconfig.sh remediation-executor > out/remediation-executor.kubeconfig
	./scripts/sa-kubeconfig.sh chaos-injector > out/chaos-injector.kubeconfig
	@chmod 600 out/*.kubeconfig; ls -l out/

# Kubeconfig for the self-hosted GitHub Actions runner (.github/workflows/deploy.yml).
# Token valid 30 days: re-run before it expires (the deploy job fails with 401 otherwise).
DEPLOYER_KUBECONFIG ?= $(HOME)/.kube/aiops-deployer.kubeconfig
deployer-kubeconfig:
	@umask 077; ./scripts/sa-kubeconfig.sh aiops-deployer 720h > $(DEPLOYER_KUBECONFIG)
	@echo "wrote $(DEPLOYER_KUBECONFIG) (expires in 30 days)"

# Secrets for aiops-backend (MVP-10), once per server, before the first deploy that mounts them.
#   aiops-secrets:     kubeconfigs of remediation-executor + chaos-injector (long-lived SA tokens)
#   aiops-llm-secret:  LLM key/model/prices from a dotenv on stdin, e.g. from the laptop:
#                      ssh khuathieu-server 'make -C ~/doan/infra aiops-llm-secret' < .env
aiops-secrets:
	@./scripts/aiops-secrets.sh sa-kubeconfigs

aiops-llm-secret:
	@./scripts/aiops-secrets.sh llm

# Dashboard login (MVP-05): random passwords for sre1, sre2, lead1 -> Secret aiops-auth (argon2 hashes
# + SESSION_SECRET). Idempotent: keeps an existing secret. `make urls` prints the passwords.
aiops-auth-secret:
	@./scripts/aiops-secrets.sh auth

# Đăng nhập nhanh demo (G5-23): POST /api/v1/auth/demo-login không cần mật khẩu, bật tới mốc UNTIL rồi tự tắt.
#   make aiops-demo-login UNTIL=2026-12-18T18:00:00+07:00   bật (ConfigMap aiops-demo) + restart backend
#   make aiops-demo-login UNTIL=                            tắt ngay (xoá ConfigMap) + restart backend
# Không nằm trong `make up` / CD. Restart backend: chẩn đoán đang chạy dở bị ngắt, đừng chạy giữa lúc tiêm sự cố.
aiops-demo-login:
ifneq ($(strip $(UNTIL)),)
	@date -d '$(UNTIL)' >/dev/null 2>&1 || { echo "UNTIL không đọc được: '$(UNTIL)' (ISO-8601 có múi giờ, vd. 2026-12-18T18:00:00+07:00)"; exit 1; }
	@echo '$(UNTIL)' | grep -Eq '(Z|[+-][0-9]{2}:?[0-9]{2})$$' || { echo "UNTIL phải có múi giờ (Z hoặc +07:00)"; exit 1; }
	@[ $$(date -d '$(UNTIL)' +%s) -gt $$(date +%s) ] || { echo "UNTIL đã qua: $(UNTIL)"; exit 1; }
	$(KUBECTL) -n aiops create configmap aiops-demo --from-literal=AUTH_DEMO_LOGIN_UNTIL='$(UNTIL)' \
	  --dry-run=client -o yaml | $(KUBECTL) apply -f -
else
	$(KUBECTL) -n aiops delete configmap aiops-demo --ignore-not-found
endif
	$(KUBECTL) -n aiops rollout restart deploy/aiops-backend
	$(KUBECTL) -n aiops rollout status deploy/aiops-backend --timeout=180s

# Cloudflare Turnstile trên trang login (G5-25), chỉ production. Secret key đọc từ stdin (không nằm trong tham số lệnh):
#   make aiops-turnstile-secret < ~/.keys/turnstile-secret     tạo / thay Secret aiops/aiops-turnstile + restart backend
#   make aiops-turnstile-secret < /dev/null                    tắt (xoá Secret) + restart backend
# Site key + hostname: TURNSTILE_SITE_KEY / TURNSTILE_HOSTNAMES trong public/<PUBLIC_SITE>/backend.env (make aiops-public).
aiops-turnstile-secret:
	@key=$$(tr -d '\r\n'); \
	if [ -n "$$key" ]; then \
	  printf %s "$$key" | $(KUBECTL) -n aiops create secret generic aiops-turnstile \
	    --from-file=TURNSTILE_SECRET_KEY=/dev/stdin --dry-run=client -o yaml | $(KUBECTL) apply -f -; \
	else \
	  $(KUBECTL) -n aiops delete secret aiops-turnstile --ignore-not-found; \
	fi
	$(KUBECTL) -n aiops rollout restart deploy/aiops-backend
	$(KUBECTL) -n aiops rollout status deploy/aiops-backend --timeout=180s

# Alertmanager -> backend webhook token (G3-22): Secrets aiops/aiops-webhook + monitoring/alertmanager-aiops-webhook,
# same random token, kept if present. Part of `make secrets` (before charts). On a running cluster:
#   make aiops-webhook   (secret + re-sync only the kps release so Alertmanager sends the header)
aiops-webhook-secret:
	@./scripts/aiops-secrets.sh webhook

aiops-webhook: aiops-webhook-secret
	cd helm && helmfile -l name=kps sync

# Sổ thay đổi (G5-26.1): token webhook POST /api/v1/changes, Secret aiops-changes (tuỳ chọn, không nằm trong `make up`).
aiops-changes-secret:
	@./scripts/aiops-secrets.sh changes

# Langfuse Cloud (G3-10): Secret aiops-langfuse từ dotenv trên stdin, chỉ khuathieu-server + production (không nằm trong `make up`).
#   ssh khuathieu-server 'make -C ~/doan/infra aiops-langfuse-secret' < langfuse-staging.env
aiops-langfuse-secret:
	@./scripts/aiops-secrets.sh langfuse

# Thông báo Slack (G5-01): Secret aiops-notify từ dotenv trên stdin, mỗi server một webhook channel riêng (không nằm trong `make up`).
#   ssh khuathieu-server 'make -C ~/doan/infra aiops-notify-secret' < notify-testing.env
aiops-notify-secret:
	@./scripts/aiops-secrets.sh notify

# PostgreSQL 16 + pgvector (G3-09): manifests/aiops-db/, NOT via CD (aiops-deployer cannot create StatefulSets).
# aiops-db-secret: random passwords -> Secrets aiops-postgres / aiops-db (backend) / aiops-db-app (migration, backup).
# aiops-db:        secrets + apply + wait Ready + infra/db/bootstrap.sql (roles, grants, extension vector).
# Idempotent, part of `make up`. Data lives in PVC data-aiops-postgres-0 (kept by `make down`).
aiops-db-secret:
	@./scripts/aiops-secrets.sh db

aiops-db: aiops-db-secret
	$(KUBECTL) apply -f manifests/aiops-db/
	$(KUBECTL) -n aiops rollout status statefulset/aiops-postgres --timeout=300s
	@for i in $$(seq 1 30); do $(KUBECTL) -n aiops exec aiops-postgres-0 -c postgres -- pg_isready -q -h 127.0.0.1 -U postgres -d aiops && break; sleep 2; done
	$(KUBECTL) -n aiops exec -i aiops-postgres-0 -c postgres -- psql -X -q -U postgres -d aiops -f - < db/bootstrap.sql

aiops-db-backup:   ## run the backup CronJob now
	$(KUBECTL) -n aiops create job --from=cronjob/aiops-postgres-backup aiops-postgres-backup-manual-$$(date +%s)

aiops-db-backups:  ## list dump files (log of the latest backup job)
	@$(KUBECTL) -n aiops get jobs -l app=aiops-postgres-backup --sort-by=.metadata.creationTimestamp
	@j=$$($(KUBECTL) -n aiops get jobs -l app=aiops-postgres-backup --sort-by=.metadata.creationTimestamp -o name | tail -1); \
	  [ -n "$$j" ] && $(KUBECTL) -n aiops logs "$$j" --tail=30 || echo "(chưa có job backup nào)"

# Restore a dump from the backup PVC (overwrites current data; backend stopped meanwhile): scripts/aiops-db-restore.sh
aiops-db-restore:  ## make aiops-db-restore FILE=aiops-<UTC>.dump  (names: make aiops-db-backups)
	@./scripts/aiops-db-restore.sh "$(FILE)"

aiops-db-psql:     ## psql as superuser inside the postgres pod (local socket, no password)
	$(KUBECTL) -n aiops exec -it aiops-postgres-0 -c postgres -- psql -U postgres -d aiops

# Pull secret for the private GHCR images (aiops-backend, aiops-web). Prompts for a classic
# PAT with read:packages only. Re-run when the token expires (pods show ImagePullBackOff).
ghcr-pull-secret:
	@./scripts/ghcr-pull-secret.sh $(or $(GHCR_USER),$(error set GHCR_USER=<github-user>))

# Fault scenarios: make chaos-<name>. delete+create because a finished experiment
# would make `apply` a no-op. `make chaos-list` shows them all.
CHAOS_DIR := manifests/chaos-examples
CHAOS := memleak:payment-memory-leak delay:productcatalog-delay podkill:cart-pod-kill \
         cpu:currency-cpu-stress loss:redis-network-loss partition:checkout-payment-partition \
         podfail:recommendation-pod-failure
define chaos_rule
chaos-$(word 1,$(subst :, ,$(1))):
	@[ "$$(WITH_BOUTIQUE)" = 1 ] || { echo "Kịch bản chaos chỉ dành cho Online Boutique (WITH_BOUTIQUE=1)"; exit 1; }
	$$(KUBECTL) delete --ignore-not-found -f $(CHAOS_DIR)/$(word 2,$(subst :, ,$(1))).yaml
	$$(KUBECTL) create -f $(CHAOS_DIR)/$(word 2,$(subst :, ,$(1))).yaml
endef
$(foreach c,$(CHAOS),$(eval $(call chaos_rule,$(c))))
chaos-list:
	@for c in $(CHAOS); do printf '  make chaos-%-10s %s\n' "$${c%%:*}" "$(CHAOS_DIR)/$${c#*:}.yaml"; done
chaos-clear:
	$(KUBECTL) -n $(APP_NAMESPACE) delete schedules.chaos-mesh.org,stresschaos,networkchaos,podchaos,iochaos,httpchaos,timechaos --all
	@# G5-26.3: hoàn tác kịch bản deploy lỗi của nút F10 (bỏ biến env + label của dashboard; không có thì không đổi gì)
	@if [ "$(WITH_BOUTIQUE)" = 1 ] && $(KUBECTL) -n $(APP_NAMESPACE) get deploy/productcatalogservice -o jsonpath='{.spec.template.spec.containers[0].env[*].name}' 2>/dev/null | grep -qw EXTRA_LATENCY; then \
	  $(KUBECTL) -n $(APP_NAMESPACE) set env deploy/productcatalogservice EXTRA_LATENCY- && \
	  $(KUBECTL) -n $(APP_NAMESPACE) label deploy/productcatalogservice aiops.itops03/fault-id- aiops.itops03/fault-scenario- aiops.itops03/fault-by- aiops.itops03/fault-at- >/dev/null; \
	fi

alerts:   ## recent alerts received by the webhook sink/backend
	@$(KUBECTL) get --raw /api/v1/namespaces/aiops/services/aiops-backend:8000/proxy/api/v1/alerts | python3 -c 'import json,sys; [print(a["received_at"], a["status"].ljust(8), str(a["severity"]).ljust(8), str(a["service"]).ljust(22), a["alertname"]) for a in json.load(sys.stdin)]'

# WITH_BOUTIQUE=0: namespace app (của khách) không có trong $(R)/manifests/namespaces nên không bị xoá.
down: render
ifeq ($(WITH_BOUTIQUE),1)
	-$(KUBECTL) delete -k manifests/boutique/ --ignore-not-found
endif
	-cd helm && helmfile destroy
	-$(KUBECTL) delete -f $(R)/manifests/aiops/ --ignore-not-found
	-$(KUBECTL) delete -f manifests/aiops-db/ --ignore-not-found   # PVC data-aiops-postgres-0 is kept
	-$(KUBECTL) delete -f $(R)/manifests/rbac/ --ignore-not-found
	-$(KUBECTL) delete -f $(R)/manifests/namespaces/ --ignore-not-found

# ---- run from the laptop ----
push:
	rsync -az --delete --exclude out/ --exclude local.env ./ $(HOST):$(REMOTE_DIR)/

remote-up: push
	ssh $(HOST) 'make -C $(REMOTE_DIR) up'
