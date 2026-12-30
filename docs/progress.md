# Progress log

Newest entry first. Each entry: date, done, blocked, next.

## 2026-12-30 — A3: the embedding adapter (PR open)

**Done**
- A2 part 3 merged as PR #13. A2 is complete.
- `core/embeddings.py`:
  - the `Embedder` protocol (`info`, `embed(texts)`), batch-first, with a query as a list of one
  - `EmbeddingInfo` (provider, model, dimensions): the provenance ADR 0004 stores with each chunk
  - `EmbeddingError` and a shared empty-text check
  - `FakeEmbedder`: deterministic unit vectors seeded from sha256(text). It records its calls in a
    public `calls`, so B1 can prove an unchanged file is not re-embedded.
- `core/adapters/openai_embeddings.py`:
  - `OpenAIEmbedder`: batches of 100, an explicit `dimensions`, order restored by `index`, and
    checks on the vector count and length
  - SDK errors become `EmbeddingError` with the type name and HTTP status only. Never `str(exc)`,
    because OpenAI's 401 message echoes part of the key.
  - `build_embedder(settings)`: `timeout=30s`, `max_retries=2`. Azure is refused until M4.
- Dependencies: `openai` (runtime) and `httpx2` (dev).
- Tests: 27 new, 143 in total. The OpenAI tests drive the real SDK through `httpx2.MockTransport`,
  with no network and no key. 13 mutations were tried on a scratch copy, and each one fails at
  least one test.
- Who wrote what: Hogan wrote all the code and tests. Claude reviewed them, added the two
  dependencies and made the commits, at Hogan's request.
- Lessons:
  - The openai 3.x SDK sends its requests through `httpx2`, not `httpx`. Lab 01's `import httpx2`
    was correct, not a typo; installing the package and checking showed it.
  - `make lint` runs mypy only on `core/`, not on `tests/`. A `texts: str` hint in `core/` still
    type-checked there (a `str` is a `Sequence[str]`), and only the editor caught it, through the
    test file.
  - `isinstance()` with a `@runtime_checkable` protocol only checks that the attribute names exist.
    It doesn't check signatures.
  - Test names had shifted by one against their bodies, which hid a check with no test. The mutation
    run found it.

**Blocked / notes**
- Edits were unsaved at the first "check it now" again. Save all (Ctrl+K S) before a review.
- To consider: run mypy on `tests/` in `make lint`. It already passes `--strict` on the two new
  test files.

**Next**
- Mark the PR ready and squash-merge. A3 is then complete (3 of 12 M1 units).
- A4: index one TXT file as a plain function, with no LangGraph yet. It reads the file, chunks it,
  embeds the chunks, and writes the `documents` and `chunks` rows. The first real OpenAI call
  happens here.

## 2026-12-28 — A2 part 3: the first schema (PR open)

**Done**
- Part 2 merged as PR #12.
- `0001_enable_vector.sql`: `CREATE EXTENSION IF NOT EXISTS vector`.
- `0002_create_documents_and_chunks.sql`, the minimal schema for Slice A:
  - `documents`, the inventory from `CLAUDE.md`: an identity `id`, a unique `source_item_id`
    (Graph item ID later, `local:<path>` in M1), `status` as text with a CHECK (not an enum, so it
    can change in a plain migration), hashes, `last_error` and timestamps.
  - `chunks`: content, half-open code-point offsets with `COMMENT ON COLUMN` (ADR 0007),
    `vector(1536)` with provenance (ADR 0004), and a cosine HNSW index.
    `UNIQUE (document_id, chunk_index)` enforces "retries never duplicate chunks" and also serves
    lookups by document, so no separate foreign-key index.
  - Every constraint is named, including a length check (`end_char - start_char =
    char_length(content)`) and `embedding_dimensions = vector_dims(embedding)`.
  - Course tables wait for B4 (fixtures and seed) as migration 0003.
- Tests: a session `migrated_db` fixture applies the real `db/migrations/` once per run;
  `schema_conn` gives each test a transaction that is always rolled back. 18 schema tests check
  structure and every data rule, by constraint name. Each rule was removed once on a scratch copy
  to confirm a test fails (11 of 11). 116 tests in total, 41 against a real database.
- `make migrate` runs the CLI against the dev database. First real run: `applied 0001, 0002`, then
  `no pending migrations`; the recorded checksums match the files.
- Who wrote what: Hogan wrote the fixtures, tests and 0001. The first draft of 0002 was
  AI-assisted; Claude applied the review fixes to it and wrote the `make migrate` target, both at
  Hogan's request. Hogan went through the design questions (identity keys, cascade, the unique
  chunk key, why `<=>` must match the index, code points vs UTF-16 vs bytes) before 0002 became
  final.
- Lessons:
  - A test-data helper that accepts `**overrides` must reject unknown keys, or a typo silently
    tests the default.
  - Assert which constraint fired (`diag.constraint_name`), not just that one did.
  - A psycopg connection's `with` block commits on exit; a shared-database fixture must roll back
    explicitly.

**Blocked / notes**
- The dev database already held a test migration (`create_widgets`, applied 2026-12-27) and a
  `widgets` table, most likely from an early CLI test that ran before the `cli_db` fixture existed.
  The runner correctly refused `make migrate` (checksum mismatch). Cleaned up with Hogan's OK:
  dropped both tables, and a leftover `_test` database. Current tests can't reach `course_rag`.
- An edit to a test was lost once before saving; check the test count after adding a test.

**Next**
- Mark the PR ready and squash-merge. A2 is then complete.
- A3: the embedding adapter (protocol, deterministic fake, OpenAI implementation).

## 2026-12-27 — A2 part 2: the migration runner (PR open)

**Done**
- Part 1 merged as PR #11. Part 2, all written by Hogan test-first, reviewed by Claude:
  - `tests/db_safety.py`: test helpers refuse any database name that doesn't end in `_test` or is
    longer than PostgreSQL's 63-byte limit (counted in UTF-8 bytes, not characters). The `empty_db`
    fixture creates a fresh, randomly named test database per test and always drops it.
  - `DatabaseSettings` (PostgreSQL fields only), which `Settings` inherits, and a single
    `core/db.py` `connect()`.
  - `apply_migrations`: reads and checksums every file first, then connects; takes a session
    advisory lock; creates `schema_migrations`; checks the history; applies each pending file in its
    own transaction together with its history row.
  - `verify_history`, a pure function, refuses to run when an applied file was edited, an applied
    file is missing, or a pending file is older than the newest applied one. Gaps are allowed.
  - `python -m core.migrations` with exit codes 0 (ok), 1 (migration failed), 2 (inconsistent
    files or history: don't retry), 3 (settings, connection or lock: a retry may work).
  - ADR 0007 records the runner's rules and the definition of the chunk offsets.
- CI (Claude, at Hogan's request): the `checks` job starts the pinned `db` service through a compose
  overlay publishing `127.0.0.1:5432`, with a throwaway password generated per job. Database tests
  fail, never skip, when PostgreSQL is unreachable (`db` marker).
- 98 tests, 23 of them against a real database. Each step was hand mutation-checked on a scratch copy.
  This found two tests that couldn't fail, both fixed:
  - the "missing versions are listed sorted" test used small ints, which a Python set already
    iterates in order, so removing `sorted()` changed nothing. Versions 2 and 9 do expose it;
  - nothing proved the lock is session-level. A probe migration that counts its own session's
    advisory locks in `pg_locks` now fails if the runner uses `pg_try_advisory_xact_lock`.
- Lessons:
  - A test that has never been red proves nothing. Break the code on purpose and watch it fail.
  - A check that depends on a missing file can't live in a loop over the files: checking history is
    a separate phase that runs before anything is applied.
  - `main()` builds its own settings, so CLI tests point `POSTGRES_DB` at the test database with
    `monkeypatch.setenv`; otherwise they would migrate the dev database.

**Blocked / notes**
- Nothing blocked. A stale VS Code diagnostic (Pylance or the mypy extension) twice disagreed with
  `make lint`. Restarting the language server fixed it. `make lint` is the source of truth.
- A test database left by an interrupted run had to be dropped by hand. If that recurs, add a
  cleanup command for `*_test` databases.

**Next**
- Mark the PR ready and squash-merge.
- A2 part 3 (next PR): migrations 0001 (`CREATE EXTENSION vector`) and 0002 (course tables,
  inventory, chunks with `COMMENT ON COLUMN` for the offsets), a session `migrated_db` fixture,
  schema tests, `make migrate`, and the `make migrate` line in `CLAUDE.md`.
- Then A3: the embedding adapter.

## 2026-12-23 — A2 part 1: migration files, no database (PR open)

**Done**
- `core/migrations.py`, written by Hogan test-first: parse `NNNN_snake_case.sql` names into a frozen
  `MigrationFile`; discover a folder in version order (numeric, not by name); reject duplicate
  versions and any non-hidden file that isn't a valid name; SHA-256 checksum after CRLF → LF.
  50 tests, no database. Errors share a base class, `MigrationFileError`, for exit code 2 later.
- Added `psycopg[binary]` 3.3.10 for the runner (Claude, approved).
- Lesson: a test that was never red proves nothing. A hand mutation check (put the old loose regex
  back) showed four cases that only the new tests catch.
- A2 design settled (review in plan mode):
  - `DatabaseSettings` with only the PostgreSQL fields; `Settings` inherits it. The runner and the
    test fixtures don't need OpenAI variables.
  - Test fixtures read only the environment (`_env_file=None`) and swap in a `_test` database name.
  - The runner connects with `autocommit=True`, uses one transaction per file and a session advisory
    lock (`pg_try_advisory_lock`; lock held → exit 3). `version` is an int primary key.
  - CI reaches the database through a small compose overlay that publishes `127.0.0.1:5432`.
  - `chunks.start_char` / `end_char`: NOT NULL, a half-open range (end exclusive, as in Python
    slices), in code points into the extracted, normalized text, not the raw file. To be recorded
    in `COMMENT ON COLUMN` and ADR 0007. The browser never slices with them, because JavaScript
    counts UTF-16 units.

**Blocked / notes**
- `core/migrations.py` isn't called yet; the runner follows in part 2.
- A missing migrations folder raises Python's `FileNotFoundError`, so the CLI must also catch
  `OSError` for a clean exit code.

**Next**
- Step 4: the `_test` guard. Step 5: `DatabaseSettings`, `core/db.py` `connect()`, the CI overlay.
- Then the runner (steps 6–15), migrations 0001/0002, schema tests, `make migrate`, ADR 0007.

## 2026-12-20 — A1: typed settings (merged, #10)

**Done**
- PR #10 squash-merged (`6aa0b67`): `core/settings.py` loads typed settings with pydantic-settings
  (the LLM provider, OpenAI and PostgreSQL), with secrets as `SecretStr` and input hidden in
  validation errors. 25 tests. Hogan wrote the code and tests; Claude changed the fixture's list of
  variables to clear (at Hogan's request) and enabled the pydantic mypy plugin.
- Found while testing: the dev container loads `.env` into the environment, so real values leaked
  into a test that didn't use the `fake_env` fixture. The fixture now clears every settings field.
  An empty `OPENAI_API_KEY` now counts as missing (`env_ignore_empty`).

**Next**
- A2: minimal schema plus our own migration runner.

## 2026-12-17 — Secrets hook canary (merged, #8)

**Done**
- PR #8 squash-merged (`35c3d74`): `make check-secrets-hook` proves that the gitleaks hook rejects a
  fake token and accepts a clean commit. It runs on every container attach and in CI.
- Found while testing the design: a throwaway repo can't show the `safe.directory` warnings that made
  gitleaks skip its scan, because git only reads that setting for folders owned by someone else. The
  canary therefore also fails if git writes to stderr in the real repo. Lesson: check that a test
  fails on the original bug before trusting it.
- Hogan wrote the script up to the clean-commit check. Claude wrote the last two checks and the
  wiring at Hogan's request, to get back to the M1 plan.
- Also merged: pgvector image pinned by version and digest (#6), M1 units in `docs/plan.md` (#7),
  ruff format on save (#9).

**Blocked / notes**
- The attach command was confirmed on a real rebuild: cleanup, then canary `OK`. The host gitconfig is
  clean now, so the cleanup itself was only tested with a throwaway bad gitconfig.
- CI can't catch a developer's bad gitconfig. Only the check on attach does.
- The canary has no pytest tests; its failure cases were run by hand. `scripts/` isn't in mypy's
  `files` list.

**Next**
- M1 Slice A, starting with A1 (Settings).
- Post-mortems for the two fail-open incidents in `docs/incidents/`.

## 2026-12-15 — uv for dependency management (merged, #5)

**Done**
- PR #5 squash-merged (`9430c0a`): uv 0.13.15 manages dependencies with a committed `uv.lock`
  (ADR 0006). Venv at `/home/vscode/.venv`, outside the Windows bind mount. Makefile and CI use
  `--locked`, so a stale lock fails. `setup-uv` pinned to a commit SHA.
- Found on a real rebuild and fixed: `uv` wasn't on PATH during the first `postCreateCommand`, so
  the venv was never created. Now called as `python -m uv`. Lesson: test under first-build
  conditions, not in a container that already has the state.
- Found and fixed: a probe commit **got through** after a rebuild. VS Code merges the host gitconfig
  during startup in no fixed order with `postCreateCommand`. Once uv made it fast, the Windows
  `safe.directory` entries came back after the cleanup. Fixed in layers: host gitconfig cleaned,
  cleanup moved to `postAttachCommand`, ADR 0005 updated. The probe was undone locally, never pushed.

**Blocked / notes**
- `postAttachCommand` ordering is not yet verified on a real rebuild (tested by seeding an entry).

**Next**
- Rebuild, then confirm `safe.directory` has only the repo path and a probe commit is rejected.
- Secrets-hook canary PR: prove on every attach that the gitleaks hook rejects a fake token, and
  warn loudly if it doesn't. Now the top priority: a cleanup that "works" silently stopped working.
- Plan the M1 units, then review them here.

## 2026-12-14 — Dev container (merged, #3)

**Done**
- PR #3 squash-merged (`2fecca4`). CI green; the gitleaks job scanned the full history; `docker ps`
  on the host shows no published ports for db/azurite. All dev-container done-when checks passed.
- ADR 0004 (embeddings) written: `text-embedding-3-small`, `vector(1536)`, HNSW cosine, per-chunk
  provenance, fail-fast startup check, and the HNSW post-filtering risk with an M1 test.
- Committed `72274e2` on `chore/dev-container`: Compose-based dev container (ADR 0005), Python
  3.13.18 + Node LTS, `.gitleaks.toml` allow-listing only the Azurite dev key, full-history gitleaks
  CI job. The M0 Application Control workarounds are gone.
- Done-when checks passed in the container: lint + tests (8), SQLTools connects to `db`, Lab 01 is
  read-only, a commit containing a fake `ghp_` token is rejected, Claude Code login survived a rebuild.
- Found and fixed: the gitleaks hook **failed open**. Windows `safe.directory` entries copied from the
  host gitconfig made git warn on stderr; gitleaks then skipped the scan and reported "no leaks found".
  `postCreateCommand` now removes non-Linux entries. Lesson: test that a security control actually
  fires; a green hook isn't proof. Also, `pre-commit run --all-files` skips untracked files.
- Found and fixed: `postCreateCommand` exited 3 because the Windows-created `.git/hooks/pre-commit` was
  root-owned on the bind mount. Reinstalled it from the container.
- pgvector 1.0.0 is available but not created in `course_rag`; `CREATE EXTENSION` goes in the first
  M1 migration.
- Ignored SQLTools `*.session.sql` scratch files.

**Blocked / notes**
- Claude Code sessions from before the container live on the host's `~/.claude`, so they aren't
  visible in the container.
- The Windows gitconfig is no longer copied into the container (see ADR 0005).
- The M0 note about Azurite ports 10010–10012 is obsolete: no host ports are published now.

**Next**
- Consider a guard that proves the secret hook fires, e.g. a CI step that commits a probe token
  and expects a failure.
- Plan the M1 units, then review them here.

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
