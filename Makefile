.PHONY: install lint format typecheck test up down ingest

install:
	python -m pip install -r requirements.txt -r requirements-dev.txt

format:
	ruff format .

lint:
	ruff format --check .
	ruff check .

typecheck:
	mypy config

test:
	pytest

up:
	docker compose up --build

down:
	docker compose down

ingest:
	@echo "ingestion not implemented yet"