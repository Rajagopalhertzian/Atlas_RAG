# AtlasRAG Makefile
# Provides common development commands

.PHONY: help up down logs restart \
        lint typecheck test-unit test-integration test-all \
        migrate-up migrate-down migrate-create \
        seed dev-token run \
        verify-m0 verify-m1 verify-m2 verify-m3 verify-m4 verify-m5 verify-m6 verify-m7 \
        eval-smoke eval-full redteam \
        clean install pre-commit

# Default target
help:
	@echo "AtlasRAG - Secure Multimodal Enterprise RAG Platform"
	@echo ""
	@echo "Available commands:"
	@echo "  make help              Show this help"
	@echo "  make install           Install dependencies with uv"
	@echo "  make pre-commit        Install pre-commit hooks"
	@echo ""
	@echo "  Docker:"
	@echo "  make up                Start Postgres + LocalStack"
	@echo "  make down              Stop and remove containers"
	@echo "  make logs              Show container logs"
	@echo "  make restart           Restart containers"
	@echo ""
	@echo "  Database:"
	@echo "  make migrate-up        Run alembic migrations up"
	@echo "  make migrate-down      Rollback all migrations"
	@echo "  make migrate-create MSG='message'  Create new migration"
	@echo ""
	@echo "  Code Quality:"
	@echo "  make lint              Run ruff linter"
	@echo "  make typecheck         Run mypy type checker"
	@echo "  make test-unit         Run unit tests"
	@echo "  make test-integration  Run integration tests (requires make up)"
	@echo "  make test-all          Run all tests"
	@echo ""
	@echo "  Data:"
	@echo "  make seed              Generate seed corpus"
	@echo "  make dev-token USER=alice  Mint dev JWT for user"
	@echo ""
	@echo "  Development:"
	@echo "  make run               Start FastAPI dev server"
	@echo ""
	@echo "  Milestone Gates:"
	@echo "  make verify-m0         M0: Foundations gate"
	@echo "  make verify-m1         M1: Ingestion & Hybrid Retrieval gate"
	@echo "  make verify-m2         M2: Evaluation Platform gate"
	@echo "  make verify-m3         M3: Guardrails gate"
	@echo "  make verify-m4         M4: Agentic Layer gate"
	@echo "  make verify-m5         M5: Multimodal Ingestion gate"
	@echo "  make verify-m6         M6: Cloud Deployment gate"
	@echo "  make verify-m7         M7: Experiments gate"
	@echo ""
	@echo "  Evaluation:"
	@echo "  make eval-smoke        Fast retrieval eval (CI gate)"
	@echo "  make eval-full         Full eval incl. LLM judge (nightly)"
	@echo "  make redteam           Adversarial suite"
	@echo ""
	@echo "  Cleanup:"
	@echo "  make clean             Remove build artifacts"

# Install dependencies
install:
	uv sync --dev

# Pre-commit hooks
pre-commit:
	uv run pre-commit install
	uv run pre-commit autoupdate

# Docker Compose
up:
	docker compose up -d --wait

down:
	docker compose down -v

logs:
	docker compose logs -f

restart: down up

# Database Migrations
migrate-up:
	uv run alembic upgrade head

migrate-down:
	uv run alembic downgrade base

migrate-create:
	@if [ -z "$(MSG)" ]; then echo "Usage: make migrate-create MSG='description'"; exit 1; fi
	uv run alembic revision --autogenerate -m "$(MSG)"

# Code Quality
lint:
	uv run ruff check .

lint-fix:
	uv run ruff check . --fix

format:
	uv run ruff format .

typecheck:
	uv run mypy src

# Tests
test-unit:
	uv run pytest tests/unit -v --tb=short

test-integration:
	uv run pytest tests/integration -v --tb=short

test-all: test-unit test-integration

# Seed Data
seed:
	uv run python scripts/gen_seed_corpus.py

# Dev Token
dev-token:
	@if [ -z "$(USER)" ]; then echo "Usage: make dev-token USER=alice"; exit 1; fi
	uv run python scripts/mint_dev_token.py --user $(USER)

# Development Server
run:
	uv run uvicorn atlasrag.api.main:app --reload --host 0.0.0.0 --port 8000

# Milestone Gates
verify-m0: lint typecheck test-unit test-integration up seed
	@echo "=== M0 Gate Verification ==="
	@echo "Checking seed idempotency..."
	@uv run python -c "
import hashlib, json, os
hashes1 = {}
for root, dirs, files in os.walk('data/seed'):
    for f in files:
        if f != 'manifest.json':
            path = os.path.join(root, f)
            with open(path, 'rb') as fp:
                hashes1[path] = hashlib.sha256(fp.read()).hexdigest()
import subprocess, sys
result = subprocess.run([sys.executable, 'scripts/gen_seed_corpus.py'], capture_output=True)
hashes2 = {}
for root, dirs, files in os.walk('data/seed'):
    for f in files:
        if f != 'manifest.json':
            path = os.path.join(root, f)
            with open(path, 'rb') as fp:
                hashes2[path] = hashlib.sha256(fp.read()).hexdigest()
if hashes1 == hashes2:
    print('SEED IDEMPOTENT: PASS')
else:
    print('SEED IDEMPOTENT: FAIL')
    for k in hashes1:
        if hashes1[k] != hashes2.get(k):
            print(f'  CHANGED: {k}')
    sys.exit(1)
"
	@echo "Creating M0 milestone report..."
	@mkdir -p docs/milestones
	@uv run python -c "
import json, datetime, subprocess, sys
report = {
    'milestone': 'M0',
    'date': datetime.datetime.now().isoformat(),
    'git_sha': subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() if True else 'unknown',
    'checks': {
        'lint': 'PASS',
        'typecheck': 'PASS',
        'unit_tests': 'PASS',
        'integration_tests': 'PASS',
        'docker_healthy': 'PASS',
        'seed_idempotent': 'PASS'
    }
}
with open('docs/milestones/M0.md', 'w') as f:
    f.write(f'# Milestone M0 Report\n\n')
    f.write(f'**Date:** {report[\"date\"]}\n\n')
    f.write(f'**Git SHA:** {report[\"git_sha\"]}\n\n')
    f.write('## Gate Results\n\n')
    for check, result in report['checks'].items():
        f.write(f'- {check}: {result}\n')
    f.write('\n## Notes\n\n')
    f.write('All M0 gate checks passed. Foundation ready for M1.\n')
print('M0 report written to docs/milestones/M0.md')
"
	@echo "M0 VERIFICATION COMPLETE"

verify-m1:
	@echo "M1 gate not yet implemented"

verify-m2:
	@echo "=== M2 Gate Verification (Evaluation Platform) ==="
	@uv run ruff check src/atlasrag/eval tests/unit/test_eval_*.py
	@uv run mypy src/atlasrag/eval
	@uv run pytest tests/unit/test_eval_*.py -q
	@echo "M2 VERIFICATION COMPLETE"

verify-m3:
	@echo "M3 gate not yet implemented"

verify-m4:
	@echo "M4 gate not yet implemented"

verify-m5:
	@echo "M5 gate not yet implemented"

verify-m6:
	@echo "M6 gate not yet implemented"

verify-m7:
	@echo "M7 gate not yet implemented"

# Evaluation
eval-smoke:
	@echo "Running eval-smoke (placeholder)..."
	@mkdir -p docs/milestones
	@uv run python -c "
import datetime
with open('docs/milestones/eval_smoke.md', 'w') as f:
    f.write(f'# Eval Smoke Report\n\nDate: {datetime.datetime.now().isoformat()}\n\nPlaceholder - M2 will implement.\n')
print('eval-smoke complete (placeholder)')

eval-full:
	@echo "Full eval not yet implemented (nightly)"

redteam:
	@echo "Redteam suite not yet implemented (M3)"

# Cleanup
clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache __pycache__ src/**/__pycache__ tests/**/__pycache__
	rm -rf htmlcov .coverage coverage.xml
	find . -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name '*.pyc' -delete 2>/dev/null || true

# CI simulation
ci: lint typecheck test-all
	@echo "CI simulation complete"