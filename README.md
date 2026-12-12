# azure-course-rag-lab
Course knowledge library on Azure: SharePoint → LangGraph indexer → pgvector, FastAPI + React, MCP, Langfuse, evals. Synthetic data only.

Built for [Prompthon-IO/agent-systems-handbook#245](https://github.com/Prompthon-IO/agent-systems-handbook/issues/245).
Milestones are in [`docs/plan.md`](docs/plan.md) and decisions in [`docs/adr/`](docs/adr/).

## Quick start

Needs Python 3.13 and Docker. On Windows, run these in Git Bash or adapt the activate line.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: source .venv/Scripts/activate
make install                       # dev tools + pre-commit hook (gitleaks runs in Docker)

cp .env.example .env               # fill in POSTGRES_* (and Azurite ports if 10000 is taken)
make up                            # PostgreSQL + pgvector, Azurite

make lint                          # ruff + mypy --strict
make test                          # pytest
```

No `make`? Every target in the [`Makefile`](Makefile) is a single `python -m …` or `docker compose` command you can run directly.
