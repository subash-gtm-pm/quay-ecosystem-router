.PHONY: install lint format test demo serve migrate ci

export PYTHONPATH := .

PY ?= python3

install:
	$(PY) -m pip install -e ".[dev]"

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .
	ruff check --fix .

test:
	pytest

migrate:
	alembic upgrade head

demo:
	@echo "=== Quay demo: synthetic catalog, offline CRM, no Slack credentials ==="
	$(PY) -m quay.demo.run

serve:
	QUAY_AS_OF=$${QUAY_AS_OF:-2026-12-02} uvicorn quay.main:app --host 0.0.0.0 --port 8741

ci: lint test
