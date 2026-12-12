# Progress log

Newest entry first. Each entry: date, done, blocked, next.

## 2026-12-11 — M0 setup (merged)

**Done**
- M0 merged to `main` via PR #1 (squash, `3da16be`). CI ran green on Python 3.13.
- Built:
  - pre-commit: gitleaks, ruff, hygiene hooks; LF line endings
  - Python tooling: `pyproject.toml`, `Makefile`
  - package skeleton and smoke test
  - Docker stack: PostgreSQL 17 + pgvector, Azurite
  - CI workflow and PR template
  - ADRs 0001–0003
- Verified locally:
  - ruff, mypy --strict and pytest (8 smoke tests) pass
  - gitleaks rejects a staged fake GitHub token
  - both containers healthy; the `vector` extension (1.0.0) can be created
- Decisions:
  - Python 3.13 instead of 3.14, because Azure Functions 3.14 support is uneven (ADR 0003 supersedes ADR 0002)
  - Python toolchain moves into a Linux VS Code Dev Container (host workarounds don't scale with Smart App Control)
  - Embeddings: `text-embedding-3-small`, `vector(1536)`, HNSW with cosine ops, no `halfvec` (ADR to write)
  - Full-history gitleaks job added to CI as part of the dev-container change
- Working mode: switched CLAUDE.md to learning mode. Hogan writes the application code and tests; Claude tutors and reviews.
- Lab 01 reviewed (read-only). M1 reuse candidates: TXT/PDF extractors, normalizer, embedding and chat adapter Protocols, `Depends()` wiring, test structure.

**Blocked / notes**
- Windows Application Control blocks unsigned binaries on the host. Temporary workarounds:
  - gitleaks hook runs in Docker (Docker Desktop must be running to commit)
  - hygiene hooks run via `python -m`
  - mypy installed without mypyc

  All are to be removed or revisited in the dev-container PR.
- Port 10000 is used by another local program, so Azurite's host ports are set in `.env` (10010–10012).

**Next**
- Dev-container PR: Linux and Python 3.13. Decide where Docker Compose runs and whether commits still happen on Windows. Add the full-history gitleaks CI job. Clean up the Application Control notes.
- Write the embedding ADR (0004).
- Plan the M1 units (outside Claude Code), then bring them here for review.
