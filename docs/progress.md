# Progress log

Newest entry first. Each entry: date, done, blocked, next.

## 2026-12-11 — M0 setup

**Done**
- Branch `chore/m0-setup`: pre-commit (gitleaks, ruff, hygiene hooks), LF line endings, Python 3.14
  tooling (`pyproject.toml`, `Makefile`), package skeleton and smoke test, Docker stack (PostgreSQL 17 +
  pgvector, Azurite), CI workflow, PR template, ADR 0001 and ADR 0002.
- Verified locally: ruff, mypy --strict and pytest pass. Gitleaks rejects a staged fake GitHub token.
  Both containers report healthy. The `vector` extension (1.0.0) can be created.
- Lab 01 reviewed (read-only). M1 reuse candidates: TXT/PDF extractors, normalizer, embedding and
  chat adapter Protocols, `Depends()` wiring, test structure.

**Blocked / notes**
- Windows Application Control on the dev machine blocks unsigned binaries. Workarounds: gitleaks runs
  via Docker, the hygiene hooks run via `python -m`, and mypy is installed without mypyc. M1 native
  dependencies (pydantic-core, psycopg, etc.) may hit the same block.
- Port 10000 is used by another program locally, so Azurite's host ports are configurable via `.env`.
- `make` is not installed on the dev machine (`winget install ezwinports.make`, or run the
  `python -m` commands directly).

**Next**
- Merge the M0 PR, set CLAUDE.md's milestone line to M1, and plan M1.
- Before M1: check Python 3.14 wheels for LangGraph, LangChain, psycopg, pgvector, pydantic-settings.
