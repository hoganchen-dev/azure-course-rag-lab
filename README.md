# azure-course-rag-lab
Course knowledge library on Azure: SharePoint → LangGraph indexer → pgvector, FastAPI + React, MCP, Langfuse, evals. Synthetic data only.

Built for [Prompthon-IO/agent-systems-handbook#245](https://github.com/Prompthon-IO/agent-systems-handbook/issues/245).
Milestones are in [`docs/plan.md`](docs/plan.md) and decisions in [`docs/adr/`](docs/adr/).

## Quick start

Development runs in a VS Code dev container (Linux, Python 3.13). You need Docker Desktop, VS Code and
the Dev Containers extension; nothing Python-related on the host. See [ADR 0005](docs/adr/0005-dev-container.md).

1. Start Docker Desktop.
2. Create `.env` from the template and fill in `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and
   `LAB01_PATH`. The container won't start without them.
   ```bash
   cp .env.example .env
   ```
3. Delete any old host virtual environment (`.venv/`) in the repo. It's unused: the container keeps
   its own venv at `/home/vscode/.venv`.
4. In VS Code: **Dev Containers: Reopen in Container**. The first build installs uv, syncs the venv
   from `uv.lock` (see [ADR 0006](docs/adr/0006-uv.md)), installs the pre-commit hook, and starts
   PostgreSQL + pgvector (`db:5432`) and Azurite (`azurite:10000`).

Then, in the container terminal:

```bash
make lint                          # ruff + mypy --strict
make test                          # pytest
uv lock                            # after changing dependencies in pyproject.toml
```

Commit `uv.lock` together with any `pyproject.toml` dependency change: CI runs `uv sync --locked`
and fails if the lock file is out of date.

Commit from inside the container: the pre-commit hook (gitleaks, ruff) is installed there.
The first commit takes a few minutes while pre-commit builds gitleaks.

### Cleanup (on the host)

```bash
docker compose down                # stop db and azurite
docker compose down -v             # also delete volumes: database, Azurite data AND the
                                   # Claude Code login volume
```
