# Run inside the dev container (.devcontainer/). Targets run through uv, against the venv
# synced from uv.lock (ADR 0006), so they behave the same there and in CI. --locked makes
# a stale uv.lock an error instead of silently rewriting it: after editing pyproject.toml,
# run `uv lock` and commit uv.lock. The dev container starts and stops db and azurite
# itself, so there are no up/down targets.
UV_RUN ?= uv run --locked

.PHONY: help install lint format test migrate check-secrets-hook

help:
	@echo "install  Sync the venv from uv.lock and install the pre-commit hook (postCreateCommand does this)"
	@echo "lint     ruff check, ruff format --check, mypy"
	@echo "format   Apply ruff fixes and formatting"
	@echo "test     Run pytest"
	@echo "migrate  Apply pending SQL migrations in db/migrations to the dev database (ADR 0007)"
	@echo "check-secrets-hook  Prove that the gitleaks pre-commit hook rejects a secret"

install:
	uv sync --locked
	$(UV_RUN) pre-commit install

lint:
	$(UV_RUN) ruff check .
	$(UV_RUN) ruff format --check .
	$(UV_RUN) mypy

format:
	$(UV_RUN) ruff check --fix .
	$(UV_RUN) ruff format .

test:
	$(UV_RUN) pytest

migrate:
	$(UV_RUN) python -m core.migrations

check-secrets-hook:
	$(UV_RUN) python scripts/check_secrets_hook.py
