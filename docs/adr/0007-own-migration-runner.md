# 7. Apply schema migrations with our own runner

- **Status:** Accepted
- **Date:** 2026-12-27

## Context

M1 needs a PostgreSQL schema: the pgvector extension, the course tables, the document inventory
and the chunks table. `CLAUDE.md` requires every schema change to go through migrations in `db/`.
The stack has no ORM. The code uses psycopg with parameterized SQL, so the schema is written in
plain SQL and there are no models to generate migrations from.

The migration path must:

- run the same files in the same order on every database (dev container, CI, Azure);
- be safe to rerun, and detect when files and history disagree;
- be safe when two runners start at once (app replicas, a deploy overlapping a manual run);
- end with an exit code a pipeline can act on.

This is also a learning and portfolio project. Knowing what a migration tool actually guarantees
is part of the point.

## Decision

Write a small runner in `core/migrations.py`. Every rule below is pinned by a test.

- **Files.** Migrations are forward-only plain SQL files in `db/migrations/`, named
  `NNNN_name.sql`: four digits (version 0001 to 9999), then lowercase words joined by `_`. Every
  regular, non-hidden file in the folder must match. Hidden files and subfolders are ignored. Two
  files with the same version are an error.
- **Identity.** The integer version identifies a migration. Renaming a file without changing its
  version or contents is allowed, and the name stored in the history is just a label.
- **History.** The runner creates `schema_migrations` (`version` primary key, `name`, `checksum`,
  `applied_at`, `duration_ms`) on first run.
- **Checksum.** SHA-256 of the file's bytes after CRLF is converted to LF, so a Windows checkout
  doesn't count as an edit.
- **Check everything, then apply anything.** Before any file runs, the runner refuses to continue
  if:
  - an applied file has changed (its checksum differs);
  - an applied file is missing;
  - a pending file's version is lower than the newest applied version. Renumber it above the
    newest one instead.

  Gaps in the numbering (0001, 0003) are allowed.
- **One transaction per file.** A file and its `schema_migrations` row commit together or not at
  all. A failing file is rolled back and stops the run. Files applied before it stay applied.
  Migration files must therefore not contain `BEGIN`/`COMMIT`, or statements that can't run inside
  a transaction (`CREATE INDEX CONCURRENTLY`, `VACUUM`).
- **One runner at a time.** Right after connecting, before creating `schema_migrations`, the
  runner takes a session-level `pg_try_advisory_lock` on a fixed key. It's session-level because
  the runner commits once per file, and a transaction-level lock would be released after the first
  file. The runner doesn't wait: if another run holds the lock, it stops. The server releases the
  lock when the connection closes, even after a crash.
- **CLI.** `python -m core.migrations [--migrations-dir PATH]` returns:

  | Code | Meaning | What the caller does |
  |---|---|---|
  | 0 | Migrations applied, or nothing to do | Continue |
  | 1 | A migration failed and was rolled back | Fix the SQL |
  | 2 | Files or history are inconsistent, or the folder is missing | Fix the repo; don't retry |
  | 3 | Bad settings, server unreachable, or the lock is held | Retry, or fix the configuration |

  Errors are printed as one `error:` line on stderr. Settings and passwords are never printed.
- **Settings.** The runner reads only `DatabaseSettings`, so it doesn't need the OpenAI variables.

### Chunk offsets

The chunks table (migration 0002) stores where each chunk sits in its document. Citations depend
on this definition:

- `start_char` and `end_char` are `NOT NULL`, with
  `CHECK (start_char >= 0 AND end_char > start_char)`.
- The range is half-open: `end_char` is exclusive, as in a Python slice, so
  `text[start_char:end_char]` is the chunk.
- Offsets count Unicode code points in the document's extracted, normalized text, not bytes of
  the original file. A PDF's raw bytes mean nothing to a reader. The exact normalization is
  defined together with the extractors (A3/A4).
- Only the API slices text with these offsets. The browser never does, because JavaScript strings
  count UTF-16 units and would shift the offsets after characters such as emoji.
- The same definition is written in `COMMENT ON COLUMN` in migration 0002.

## Alternatives considered

- **Alembic.** Its autogenerate feature needs SQLAlchemy models, which this project doesn't have.
  Written by hand, an Alembic migration is a Python script that wraps SQL. It adds a dependency
  and its own concepts (revision graph, `env.py`) for features we don't need: branching histories
  and downgrades.
- **Flyway or Liquibase.** Mature, and built on the same ideas (versioned SQL, checksums). But
  each is a JVM tool, or an extra container, in a Python stack. Our rules follow Flyway's
  defaults, including refusing out-of-order migrations.
- **`CREATE TABLE IF NOT EXISTS` scripts with no history.** These can't change a table that
  already exists, don't guarantee an order, and can't tell that a file was edited.

## Consequences

- Migrations are plain SQL, reviewed as SQL. The runner is about 300 lines with no new
  dependency, and each guarantee has a test, including tests that two runners can't overlap and
  that a password is never printed.
- We own the runner's bugs. Anything new that a migration tool usually provides has to be built
  and tested here.
- Rules for anyone adding a migration:
  - Never edit or delete an applied migration. Add a new one.
  - If main gained a newer migration while your branch was open, renumber yours above it.
  - There are no down-migrations. To undo a change, write a forward migration that reverts it.
  - No `CONCURRENTLY` or other non-transactional statements until the runner supports them.
    Revisit this if a large index needs to be built without locking the table.
- Revisit this decision if several teams start writing migrations in parallel, histories need to
  branch, or the project adopts an ORM. At that point Alembic becomes the better fit.
- `make migrate` will run the CLI against `db/migrations` (next PR).
