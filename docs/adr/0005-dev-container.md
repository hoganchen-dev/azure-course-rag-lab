# 5. Develop in a Compose-based dev container

- **Status:** Accepted
- **Date:** 2026-12-14
- **Superseded in part by:** [0006](0006-uv.md) (dependencies are managed with uv in a venv)

## Context

The development machine is Windows with Smart App Control (Windows Application Control). It blocks
unsigned binaries and cannot make per-folder exceptions. In M0 this already forced workarounds:
- gitleaks ran from a Docker image
- pre-commit hooks ran via `python -m`
- mypy was installed without its compiled extensions

M1 adds more native-extension packages (pydantic-core, psycopg, pgvector), which would hit the same
block.

The deployed targets are Linux: Azure Functions, Container Apps, and CI on `ubuntu-latest`. Developing
on Windows also meant the local environment differed from everywhere the code actually runs.

## Decision

All Python development and all commits happen inside a VS Code dev container, configured in
`.devcontainer/`.

- **Image:** `mcr.microsoft.com/devcontainers/python:3.13` (ADR 0003), with Node LTS for `web/`.
  There is no virtual environment: the container *is* the environment, and dev tools install from
  `pyproject.toml`.
- **Compose-based:** `devcontainer.json` merges `docker-compose.yml` with
  `compose.devcontainer.yml`, which adds a `dev` service on the same network. Services are reached
  by name (`db:5432`, `azurite:10000`). No host ports are published.
- **Pre-commit:** the standard hooks run inside the container, so the Windows workarounds are gone.
  `.gitleaks.toml` extends the default rules and allow-lists only Azurite's public development key.
- **CI:** a separate job scans the full git history with a pinned gitleaks image on every run.
- **Lab 01:** mounted read-only at `/workspaces/lab01` from `LAB01_PATH` in `.env`.
- **Claude Code:** its login is kept in a named volume (`/home/vscode/.claude`).

## Consequences

- One Linux toolchain matches CI and Azure. Native wheels install normally.
- Docker Desktop is required to develop. Commits made from the Windows host are unsupported: the
  git hook points at the container's Python.
- Host tools (database GUIs, a browser) can't reach `db` or `azurite` without adding
  `forwardPorts`. SQLTools inside the container is the supported database client.
- The repo is bind-mounted from the Windows filesystem, so file I/O is slower than a native Linux
  clone. That's acceptable at the current size; cloning into WSL is the fix if it becomes a problem.
- `LAB01_PATH` is required, so someone without Lab 01 must point it at any existing folder.
- `docker compose down -v` also deletes the Claude Code login volume.
- The named-volume ownership fix lives in `postCreateCommand` (`sudo chown`). It should move into a
  Dockerfile when one is added, likely in M3/M4 for the Azure CLI and Functions Core Tools.
- The gitleaks pre-commit hook fails open: if git writes anything to stderr, gitleaks skips the
  staged diff and still reports "no leaks found". Windows-only `safe.directory` entries (`C:/...`)
  from the host gitconfig caused exactly this. `postAttachCommand` removes `safe.directory` entries
  that aren't absolute Linux paths and trusts the repo path. It first ran in `postCreateCommand`,
  but VS Code copies the host gitconfig during startup in no fixed order with that command: once
  `postCreateCommand` got faster (ADR 0006), the copy re-added the entries afterwards and a probe
  commit got through. Prevention is layered: remove `C:/...` entries from the host gitconfig, clean up on
  every attach, then run `make check-secrets-hook` (`scripts/check_secrets_hook.py`). It fails if git
  writes to stderr in this repo, or if the hook doesn't reject a fake token in a throwaway repo. CI
  runs it too, which covers the hook and its config but not a developer's own gitconfig.
- VS Code merges the host gitconfig into the container's `~/.gitconfig` at startup, whether or not
  the file already exists, so host settings (including any future `C:/...` paths) can reappear
  after a rebuild. Do not rely on the container's `~/.gitconfig` content: commit identity is set in
  the repo's `.git/config`, and VS Code supplies the git credential helper.
- A `.git/hooks/pre-commit` created from Windows is owned by `root` on the bind mount, so
  `pre-commit install` cannot `chmod` it and `postCreateCommand` fails with exit code 3. Delete that
  hook once and reinstall it from the container. Files created inside the container belong to
  `vscode` and don't have this problem.
