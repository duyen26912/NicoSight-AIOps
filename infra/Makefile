# ITOPS-03 live environment.
#
# On your laptop:          make push            (rsync infra/ to the server)
#                          make remote-up       (push + `make up` on the server)
# On the server (no sudo): make up | status | verify | urls | down
# One-time, needs root:    sudo ./bootstrap/install-k3s.sh $USER
SHELL := /bin/bash
HOST ?= khuathieu-server
REMOTE_DIR ?= ~/doan/infra
export PATH := $(HOME)/.local/bin:$(PATH)
export KUBECONFIG ?= $(HOME)/.kube/config
KUBECTL ?= kubectl

.PHONY: alerts dashboards up tools namespaces secrets charts boutique rbac monitoring wait status verify urls \
        aiops aiops-secrets aiops-llm-secret aiops-auth-secret kubeconfigs deployer-kubeconfig ghcr-pull-secret chaos-list chaos-clear down push remote-up $(addprefix chaos-,$(foreach c,$(CHAOS),$(word 1,$(subst :, ,$(c)))))

up: tools namespaces secrets charts boutique rbac monitoring dashboards aiops wait status
	@echo; echo "Environment ready. 'make urls' for endpoints, 'make verify' for checks."

tools:
	@./scripts/install-tools.sh

namespaces:
	$(KUBECTL) apply -f manifests/namespaces/

secrets:
	@$(KUBECTL) -n monitoring get secret grafana-admin >/dev/null 2>&1 || { \
	  pw=$$(head -c 18 /dev/urandom | base64 | tr -d '/+='); \
	  $(KUBECTL) -n monitoring create secret generic grafana-admin \
	    --from-literal=admin-user=admin --from-literal=admin-password="$$pw" >/dev/null; \
	  echo "grafana-admin secret created (make urls shows the password)"; }

charts:
	cd helm && helmfile sync

boutique:
	$(KUBECTL) apply -k manifests/boutique/

rbac:
	$(KUBECTL) apply -f manifests/rbac/

monitoring:
	@if ls manifests/monitoring/*.yaml >/dev/null 2>&1; then $(KUBECTL) apply -f manifests/monitoring/; fi

dashboards:   ## regenerate dashboard JSON and load into Grafana
	python3 dashboards/gen.py
	$(KUBECTL) apply -k dashboards/

aiops:
	$(KUBECTL) apply -f manifests/aiops/

wait:
	$(KUBECTL) -n boutique wait --for=condition=Available deploy --all --timeout=600s

status:
	@$(KUBECTL) get pods -A --sort-by=.metadata.namespace
	@echo; $(KUBECTL) top pods -A --sort-by=memory 2>/dev/null | head -15 || true
	@echo; free -h

verify:
	./scripts/verify-rbac.sh
	./scripts/smoke-test.sh

urls:
	@ip=$$(ip -4 -o addr show tailscale0 | awk '{print $$4}' | cut -d/ -f1); \
	echo "Reachable over Tailscale only:"; \
	echo "  Online Boutique  http://$$ip:30080"; \
	echo "  Grafana          http://$$ip:30300   admin / $$($(KUBECTL) -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d)"; \
	echo "  Prometheus       http://$$ip:30090"; \
	echo "  Alertmanager     http://$$ip:30093"; \
	echo "  Jaeger UI        http://$$ip:30686"; \
	echo "  Dashboard        http://$$ip:30030   $$($(KUBECTL) -n aiops get secret aiops-auth-passwords -o go-template='{{range $$u, $$p := .data}}{{$$u}} / {{base64decode $$p}}   {{end}}' 2>/dev/null || echo '(chưa có: make aiops-auth-secret)')"; \
	echo "  kubectl (laptop) scp $(HOST):~/.kube/config-tailscale ~/.kube/itops03 && KUBECONFIG=~/.kube/itops03 kubectl get nodes"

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
	$$(KUBECTL) delete --ignore-not-found -f $(CHAOS_DIR)/$(word 2,$(subst :, ,$(1))).yaml
	$$(KUBECTL) create -f $(CHAOS_DIR)/$(word 2,$(subst :, ,$(1))).yaml
endef
$(foreach c,$(CHAOS),$(eval $(call chaos_rule,$(c))))
chaos-list:
	@for c in $(CHAOS); do printf '  make chaos-%-10s %s\n' "$${c%%:*}" "$(CHAOS_DIR)/$${c#*:}.yaml"; done
chaos-clear:
	$(KUBECTL) -n boutique delete schedules.chaos-mesh.org,stresschaos,networkchaos,podchaos --all

alerts:   ## recent alerts received by the webhook sink/backend
	@$(KUBECTL) get --raw /api/v1/namespaces/aiops/services/aiops-backend:8000/proxy/api/v1/alerts | python3 -c 'import json,sys; [print(a["received_at"], a["status"].ljust(8), str(a["severity"]).ljust(8), str(a["service"]).ljust(22), a["alertname"]) for a in json.load(sys.stdin)]'

down:
	-$(KUBECTL) delete -k manifests/boutique/ --ignore-not-found
	-cd helm && helmfile destroy
	-$(KUBECTL) delete -f manifests/aiops/ --ignore-not-found
	-$(KUBECTL) delete -f manifests/rbac/ --ignore-not-found
	-$(KUBECTL) delete -f manifests/namespaces/ --ignore-not-found

# ---- run from the laptop ----
push:
	rsync -az --delete --exclude out/ ./ $(HOST):$(REMOTE_DIR)/

remote-up: push
	ssh $(HOST) 'make -C $(REMOTE_DIR) up'
