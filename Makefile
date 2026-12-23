.PHONY: bootstrap migrate api web test build schema verify restart-dev production-check
bootstrap:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.lock
	npm ci
migrate:
	PYTHONPATH=services/api .venv/bin/alembic upgrade head
api:
	PYTHONPATH=services/api .venv/bin/uvicorn grove.main:app --host 0.0.0.0 --port 8004 --no-access-log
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
