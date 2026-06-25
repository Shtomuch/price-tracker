.PHONY: install db migrate seed run ingest relay test lint down

install:
	python -m venv .venv && .venv/bin/pip install -e '.[dev]'

db:
	docker compose up -d

migrate:
	.venv/bin/alembic upgrade head

seed:
	.venv/bin/python -m scripts.seed

run:
	.venv/bin/uvicorn app.main:app --reload

ingest:
	.venv/bin/python -m scripts.run_ingestion

relay:
	.venv/bin/python -m scripts.outbox_relay --once

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check app tests scripts

down:
	docker compose down -v
