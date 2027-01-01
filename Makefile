.PHONY: bootstrap migrate api web test build schema verify restart-dev production-check
bootstrap:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.lock
	npm ci
migrate:
	PYTHONPATH=services/api .venv/bin/alembic upgrade head
api:
	PYTHONPATH=services/api .venv/bin/uvicorn grove.main:app --no-proxy-headers --host 0.0.0.0 --port 8004 --no-access-log
web:
	npm run dev
test:
	PYTHONPATH=services/api .venv/bin/pytest -q
	.venv/bin/ruff check services scripts tests
	npm run typecheck
build:
	npm run build
schema:
	PYTHONPATH=services/api .venv/bin/python scripts/generate_schema.py
	npx openapi-typescript packages/api-client/openapi.json -o packages/api-client/schema.d.ts
verify:
	.venv/bin/python scripts/release_readiness.py --report
	.venv/bin/python scripts/validate_traceability.py
	.venv/bin/python scripts/check_docs.py
	PYTHONPATH=services/api .venv/bin/python scripts/check_contracts.py
	.venv/bin/python scripts/verify_release.py
restart-dev:
	docker compose stop web worker api
	docker compose stop db
	docker compose up --no-build -d --wait --wait-timeout 240
production-check: verify
	.venv/bin/python scripts/release_readiness.py

.PHONY: up down health seed reset-dev backup-dev restore-dev
up:
	docker compose up -d --build --wait --wait-timeout 300
down:
	docker compose down
health:
	docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8004/health/ready',timeout=10).close()"
	curl --fail --silent --output /dev/null http://localhost:3000/
	docker compose ps
seed reset-dev:
	.venv/bin/python scripts/dev_fixture.py
backup-dev:
	.venv/bin/python scripts/recovery.py snapshot "$(FIXTURE)/grove.db" "$(FIXTURE)/documents" "$(DESTINATION)"
restore-dev:
	.venv/bin/python scripts/recovery.py restore "$(BACKUP)" "$(DESTINATION)"

.PHONY: test-pg security e2e
test-pg:
	@test -n "$$TEST_DATABASE_URL" || (echo "Set TEST_DATABASE_URL to a disposable PostgreSQL database" >&2 && exit 1)
	PYTHONPATH=services/api .venv/bin/pytest -q
security:
	.venv/bin/ruff check services scripts tests
	.venv/bin/bandit -r services/api/grove -ll
	.venv/bin/python scripts/release_readiness.py --ci
e2e:
	npx playwright test
