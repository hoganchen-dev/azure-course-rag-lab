# Run inside the dev container (.devcontainer/). Targets use `python -m` so
# they behave the same there and in CI. The dev container starts and stops
# db and azurite itself, so there are no up/down targets.
PYTHON ?= python

.PHONY: help install lint format test

help:
	@echo "install  Install dev tools and the pre-commit hook (postCreateCommand does this)"
	@echo "lint     ruff check, ruff format --check, mypy"
	@echo "format   Apply ruff fixes and formatting"
	@echo "test     Run pytest"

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
