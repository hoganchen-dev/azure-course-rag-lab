# Plan

Detailed rules and constraints live in [`CLAUDE.md`](../CLAUDE.md). Decisions are in [`adr/`](adr/),
and session notes are in [`progress.md`](progress.md).

| # | Milestone | Scope | Status |
|---|---|---|---|
| M0 | Setup | Repo structure, gitleaks pre-commit hook, Docker stack (PostgreSQL + pgvector, Azurite), CI checks (ruff, mypy, pytest) | Done |
| M1 | Core RAG slice | Synthetic fixtures, LangGraph indexer reading local files, pgvector + HNSW, FastAPI chat with citations and refusal, minimal React page | In progress |
| M2 | Agent + observability | LangGraph chat agent, MCP tool, Langfuse traces/metrics, eval suite baseline | |
| M3 | Enterprise features | SharePoint sync + inventory, delete/move handling, Entra roles, enrollment CRUD, upload as signed-in user | |
| M4 | Azure | Bicep, GitHub Actions with OIDC, deploy + smoke test, Azure OpenAI | |
| M5 | Polish | Enrollment skill, prompt library, cost experiments, handbook PR | |

## M0 done when

- `make lint` and `make test` pass locally and in CI on Python 3.13.
- `pre-commit run --all-files` passes, and gitleaks rejects a committed fake token.
- `docker compose up -d` brings PostgreSQL (with the `vector` extension available) and Azurite to healthy.
- No `.env` or local settings are tracked.

## M1 units

Learning mode applies to every unit: Hogan writes the code and tests; Claude Code reviews.
One unit per PR unless a unit is too small to stand alone.

### Slice A: one TXT file → one cited answer

The thinnest end-to-end path, built as plain functions first.

| # | Unit | Notes and tests |
|---|---|---|
| A1 | Settings | `pydantic-settings` from environment variables; every variable in `.env.example` |
| A2 | Minimal schema + migration runner | Hogan's own runner; `CREATE EXTENSION vector` in the first migration. CI starts the database with `docker compose up -d --wait db`, reusing the pinned image |
| A3 | Embedding adapter | Protocol, deterministic fake, OpenAI implementation |
| A4 | Index one TXT file | A plain function, no LangGraph yet |
| A5 | Retrieval | `<=>`, `status = 'active'` filter, `SET LOCAL hnsw.iterative_scan` (ADR 0004). Tests: HNSW index used (`EXPLAIN ANALYZE`); filtered search still returns *k* |
| A6 | Chat endpoint | Citations, refusal, fake LLM. Test: startup fails on an embedding mismatch (ADR 0004, decision 6) |

### Slice B: the rest of M1

| # | Unit | Notes and tests |
|---|---|---|
| B1 | Inventory + idempotency | Design rules in `CLAUDE.md` |
| B2 | Indexer as a LangGraph graph | Refactor of A4; Slice A tests pass unchanged |
| B3 | PDF extraction | Text-layer PDFs; image-only PDFs skipped and logged as unsupported |
| B4 | Full fixtures + YAML seed | Synthetic data only |
| B5 | Negative tests | Prompt injection in documents, missing evidence, out-of-scope questions |
| B6 | Minimal React page | Renders answers and citations; no retrieval or secrets in the browser |
