.PHONY: run test lint format typecheck eval eval-live check clean bench-dev bench-test track-b cost-report db-up db-bootstrap db-psql test-db db-migrate kb-ingest kb-train-cards web-dev web-build release

run:
	uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

test:
	pytest tests/ -v

# G4-22: eval agent chat chỉ đọc (24 case + 2 self-test bộ chấm). Offline: LLM giả theo kịch bản, không cần key / DB;
# exit 1 khi ngưỡng `chat_offline` (eval/thresholds.yaml) FAIL, ghi eval/results/chat_eval_offline.md.
eval:
	python3 eval/run_eval.py

# Model thật (cần OPENAI_API_KEY, tốn tiền): ngưỡng `chat_live`, ghi eval/results/chat_eval.md + chat_eval_live.jsonl.
# Chưa cấu hình LLM thì exit 2 (không rơi về stub). Chỉ chạy khi được duyệt.
eval-live:
	python3 eval/run_eval.py --live

lint:
	ruff check src/ tests/ eval/run_eval.py eval/chat eval/cost_report.py

format:
	ruff format src/ tests/

typecheck:
	mypy src/

check: lint format test

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type d -name .pytest_cache -exec rm -rf {} +
	find . -type d -name .ruff_cache -exec rm -rf {} +

# ---- ITOPS-03 (docs/project_structure.md §4) ----

# Track A — RCAEval (cần requirements-bench.txt + dữ liệu từ scripts/download_rcaeval.sh).
# METHOD = baro | mmbaro | baro-rcaeval (G3-16)
METHOD ?= baro

.PHONY: bench-train
bench-train:
	python3 eval/bench/run_bench.py --split train --method $(METHOD)

# METHOD = baro | mmbaro | baro-rcaeval | agent (agent: cần LLM key trong .env, trần chi phí 15 USD)
bench-dev:
	python3 eval/bench/run_bench.py --split dev --method $(METHOD)

# G4-02.4: so sánh investigator single vs react trên Dev (thêm ARGS="--mock-llm --limit 3" để thử đường ống)
.PHONY: bench-compare
bench-compare:
	python3 eval/bench/compare.py --split dev --investigators single,react $(ARGS)

# Test chính chỉ chạy 1 lần sau khi freeze agent (~10/12): make bench-test CONFIRM_TEST=1
bench-test:
	@test "$(CONFIRM_TEST)" = "1" || { echo "Test chính chỉ chạy 1 lần (~10/12). Thêm CONFIRM_TEST=1 nếu đúng lúc."; exit 2; }
	python3 eval/bench/run_bench.py --split test --method $(METHOD) --confirm-test

# Track B — an toàn & HITL (MVP-21): bộ safety gate + test HITL, tổng hợp theo kịch bản vào eval/results/safety.md
track-b:
	pytest tests/safety tests/test_hitl -q --junitxml=eval/results/safety-junit.xml; \
	python3 scripts/safety_summary.py eval/results/safety-junit.xml --out eval/results/safety.md

# G5-14: tổng hợp khối Cost & Performance (<!-- COST:BEGIN --> ... <!-- COST:END -->) vào eval/results/report.md (100% offline)
cost-report:
	python3 eval/cost_report.py

# PostgreSQL 16 + pgvector local (G3-09), 127.0.0.1:5432
db-up:
	docker compose up -d --wait postgres

# Chạy lại infra/db/bootstrap.sql (role, quyền, extension vector) trên volume đã có
db-bootstrap:
	docker compose exec -T postgres psql -X -q -U postgres -d aiops -f - < infra/db/bootstrap.sql

db-psql:
	docker compose exec postgres psql -U postgres -d aiops

# Test tích hợp DB (tests/test_services/test_db.py) với Postgres của docker compose
test-db:
	TEST_DATABASE_URL=postgresql://aiops_runtime:$${AIOPS_RUNTIME_PASSWORD:-aiops_runtime}@127.0.0.1:5432/aiops \
	TEST_DATABASE_URL_APP=postgresql://aiops_app:$${AIOPS_APP_PASSWORD:-aiops_app}@127.0.0.1:5432/aiops \
	TEST_DATABASE_URL_ADMIN=postgresql://postgres:$${POSTGRES_PASSWORD:-postgres}@127.0.0.1:5432/aiops \
	REQUIRE_DB_TESTS=1 pytest tests/test_services/test_db.py tests/test_services/test_persistence.py tests/test_services/test_vector_store.py tests/safety/test_e_audit.py -v

db-migrate:
	python scripts/migrate_db.py

# G4-06: nạp knowledge/runbooks vào kho RAG (DATABASE_URL_APP; có OPENAI_API_KEY thì nhúng text-embedding-3-small)
kb-ingest:
	python scripts/ingest_knowledge.py

# G4-07: sinh lại thẻ sự cố Train từ RCAEval (cần data/rcaeval, scripts/download_rcaeval.sh) và đo truy hồi trên Train
kb-train-cards:
	python scripts/build_train_cards.py
	python eval/bench/rag_train_loo.py

web-dev:
	cd web && pnpm dev

web-build:
	cd web && pnpm build

# Release production: annotated tag vX.Y.Z trên origin/main -> .github/workflows/release.yml
release:
	./scripts/release.sh $(VERSION)

# Chuyển tiếp sang infra/Makefile, ví dụ: make infra-up, make infra-chaos-list
infra-%:
	$(MAKE) -C infra $*
