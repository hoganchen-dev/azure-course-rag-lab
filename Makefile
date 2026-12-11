# Run from an activated virtual environment (.venv). Targets use `python -m`
# so they behave the same locally and in CI.
PYTHON ?= python

.PHONY: help install lint format test up down

help:
	@echo "install  Install dev tools and the pre-commit hook"
	@echo "lint     ruff check, ruff format --check, mypy"
	@echo "format   Apply ruff fixes and formatting"
	@echo "test     Run pytest"
	@echo "up       Start PostgreSQL + pgvector and Azurite"
	@echo "down     Stop the local stack"

install:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install --group dev
	$(PYTHON) -m pre_commit install

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	$(PYTHON) -m mypy

format:
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m ruff format .

test:
	$(PYTHON) -m pytest

up:
	docker compose up -d

down:
	docker compose down
