# Plan

Detailed rules and constraints live in [`CLAUDE.md`](../CLAUDE.md). Decisions are in [`adr/`](adr/),
and session notes are in [`progress.md`](progress.md).

| # | Milestone | Scope | Status |
|---|---|---|---|
| M0 | Setup | Repo structure, gitleaks pre-commit hook, Docker stack (PostgreSQL + pgvector, Azurite), CI checks (ruff, mypy, pytest) | In review |
| M1 | Core RAG slice | Synthetic fixtures, LangGraph indexer reading local files, pgvector + HNSW, FastAPI chat with citations and refusal, minimal React page | Next |
| M2 | Agent + observability | LangGraph chat agent, MCP tool, Langfuse traces/metrics, eval suite baseline | |
| M3 | Enterprise features | SharePoint sync + inventory, delete/move handling, Entra roles, enrollment CRUD, upload as signed-in user | |
| M4 | Azure | Bicep, GitHub Actions with OIDC, deploy + smoke test, Azure OpenAI | |
| M5 | Polish | Enrollment skill, prompt library, cost experiments, handbook PR | |

## M0 done when

- `make lint` and `make test` pass locally and in CI on Python 3.14.
- `pre-commit run --all-files` passes, and gitleaks rejects a committed fake token.
- `docker compose up -d` brings PostgreSQL (with the `vector` extension available) and Azurite to healthy.
- No `.env` or local settings are tracked.
