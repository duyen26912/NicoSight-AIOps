.PHONY: run test lint format typecheck eval check clean bench-dev bench-test track-b db-up db-migrate web-dev web-build release

run:
	uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

test:
	pytest tests/ -v

# Eval regression — chạy agent qua golden dataset, judge tách generator,
# xuất eval/results/report.md (good practice #8/#9: team 002 + 008).
# Không cần API key (offline stub mode); có key là chạy LLM thật.
eval:
	python3 eval/run_eval.py

eval-strict:
	python3 eval/run_eval.py --strict

lint:
	ruff check src/ tests/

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

bench-dev:
	python3 eval/bench/run_bench.py --split dev

bench-test:
	python3 eval/bench/run_bench.py --split test

# Track B — an toàn & HITL
track-b:
	pytest tests/test_hitl -v

db-up:
	docker compose up -d postgres

db-migrate:
	@echo "TODO: áp db/migrations/*.sql" && exit 1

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
