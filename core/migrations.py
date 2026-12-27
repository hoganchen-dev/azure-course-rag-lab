"""Parse, validate, discover and checksum SQL migration files, and handle CLI."""

import argparse
import hashlib
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import psycopg
from pydantic import ValidationError

from core.db import connect
from core.settings import REPO_ROOT, DatabaseSettings


class MigrationFileError(Exception):
    """Base Exception for SQL migration file errors."""


class InvalidMigrationName(MigrationFileError):
    """Raised when a migration filename does not match the expected pattern."""


class DuplicateMigrationVersion(MigrationFileError):
    """Raised when two migration files share a version."""


class MigrationExecutionError(Exception):
    """A migration file failed; it was rolled back."""


class ChecksumMismatch(MigrationFileError):
    """An applied migration file was changed."""


class MissingMigrationFile(MigrationFileError):
    """An applied migration has no file on disk."""


class OutOfOrderMigration(MigrationFileError):
    """A pending migration is older than the newest applied one."""


class MigrationLockHeld(Exception):
    """Another runner holds the migration lock."""


@dataclass(frozen=True)
class MigrationFile:
    """Immutable representation of a parsed SQL migration file."""

    version: int
    name: str

    @property
    def filename(self) -> str:
        """Return the canonical migration filename for this version and name."""
        return f"{self.version:04d}_{self.name}.sql"


MIGRATION_FILENAME_PATTERN = re.compile(r"(\d{4})_([a-z0-9]+(?:_[a-z0-9]+)*)\.sql")


# PostgreSQL advisory lock key; any fixed int64, shared across every runner.
MIGRATION_LOCK_KEY: Final[int] = 726_384_001


DEFAULT_MIGRATIONS_DIR: Final[Path] = REPO_ROOT / "db" / "migrations"


def parse_migration_filename(filename: str) -> MigrationFile:
    """Parse a migration filename like '0001_enable_vector.sql' into version and name."""
    match = MIGRATION_FILENAME_PATTERN.fullmatch(filename)
    if match is None:
        raise InvalidMigrationName(f"Invalid migration filename: {filename!r}")

    version = int(match.group(1))
    if version <= 0:
        raise InvalidMigrationName(f"Migration version must be positive: {filename!r}")

    name = match.group(2)
    return MigrationFile(version=version, name=name)


def discover_migrations(directory: Path) -> list[MigrationFile]:
    """Discover and sort SQL migration files in directory.

    Skips non-file entries (such as subdirectories) and dotfiles. Raises
    FileNotFoundError if directory does not exist, InvalidMigrationName for
    malformed filenames, and DuplicateMigrationVersion for duplicate versions.
    """
    seen: dict[int, str] = {}
    migrations: list[MigrationFile] = []

    for entry in sorted(directory.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        if entry.name.startswith("."):
            continue

        migration = parse_migration_filename(entry.name)
        if migration.version in seen:
            raise DuplicateMigrationVersion(
                f"Duplicate migration version {migration.version}: "
                f"{seen[migration.version]!r} and {entry.name!r}"
            )

        seen[migration.version] = entry.name
        migrations.append(migration)

    return sorted(migrations, key=lambda m: m.version)


def normalize_migration_bytes(content: bytes) -> bytes:
    """Normalize CRLF line endings to LF while preserving other bytes."""
    return content.replace(b"\r\n", b"\n")


def migration_checksum(content: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of content after CRLF -> LF."""
    normalized = normalize_migration_bytes(content)
    return hashlib.sha256(normalized).hexdigest()


SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations(
    version integer PRIMARY KEY,
    name text NOT NULL,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now(),
    duration_ms integer NOT NULL
)
"""


def verify_history(
    files: list[tuple[MigrationFile, str]],
    applied: dict[int, str],
) -> None:
    """Raise if files on disk disagree with schema_migrations.

    Checks for missing applied files, checksum drift and out-of-order pending files.
    """
    on_disk = {migration.version for migration, _ in files}
    missing = sorted(set(applied) - on_disk)
    if missing:
        listed = ", ".join(f"{version:04d}" for version in missing)
        raise MissingMigrationFile(
            f"schema_migrations records version(s) {listed} but their files are missing; "
            "restore them (applied migrations are never deleted)"
        )

    for migration, checksum in files:
        recorded = applied.get(migration.version)
        if recorded is not None and recorded != checksum:
            raise ChecksumMismatch(
                f"{migration.filename} was changed after it was applied "
                f"(recorded {recorded[:12]}, now {checksum[:12]}); "
                "add a new migration instead"
            )

    if not applied:
        return

    latest = max(applied)
    late = [
        migration
        for migration, _ in files
        if migration.version not in applied and migration.version < latest
    ]
    if late:
        names = ", ".join(migration.filename for migration in late)
        raise OutOfOrderMigration(
            f"Pending migration(s) {names} are older than"
            f" the newest applied migration ({latest:04d}); "
            f"renumber to {latest + 1:04d} or higher"
        )


def apply_migrations(settings: DatabaseSettings, directory: Path) -> list[int]:
    """Apply pending SQL migrations in one transaction per file.

    Discovers and validates migration files before connecting. Already-applied
    versions (recorded in schema_migrations) are skipped, so a second run is a
    no-op. Files must not contain BEGIN/COMMIT statements, and execution is
    forward-only. Returns the list of versions applied during this call.
    """
    migrations = discover_migrations(directory)
    # Read, normalize, and checksum all files up front so bad files fail
    # before connecting and applied checksums are computed once.
    payloads: list[tuple[MigrationFile, bytes, str]] = []

    for migration in migrations:
        content = normalize_migration_bytes((directory / migration.filename).read_bytes())
        checksum = migration_checksum(content)
        payloads.append((migration, content, checksum))

    applied_now: list[int] = []
    with connect(settings, autocommit=True) as conn:
        lock_row = conn.execute(
            "SELECT pg_try_advisory_lock(%s)",
            (MIGRATION_LOCK_KEY,),
        ).fetchone()
        if lock_row is None or not lock_row[0]:
            raise MigrationLockHeld(
                "another migration run holds the lock; try again when it finishes"
            )
        # Session-level lock: released automatically when this connection closes.
        conn.execute(SCHEMA_MIGRATIONS_DDL)
        applied: dict[int, str] = {
            version: checksum
            for version, checksum in conn.execute("SELECT version, checksum FROM schema_migrations")
        }
        verify_history(
            [(migration, checksum) for migration, _, checksum in payloads],
            applied,
        )
        for migration, content, checksum in payloads:
            if migration.version in applied:
                continue
            try:
                with conn.transaction():
                    start = time.perf_counter()
                    conn.execute(content)
                    duration_ms = round((time.perf_counter() - start) * 1000)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, checksum, duration_ms) "
                        "VALUES (%s, %s, %s, %s)",
                        (
                            migration.version,
                            migration.name,
                            checksum,
                            duration_ms,
                        ),
                    )
            except psycopg.Error as exc:
                raise MigrationExecutionError(f"{migration.filename} failed: {exc}") from exc
            applied_now.append(migration.version)

    return applied_now


def _print_error(exc: BaseException) -> None:
    """Write a single-line CLI error without exposing secrets or settings."""
    print(f"error: {exc}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """Run pending SQL migrations via the CLI.

    Exit codes:
        0: Applied migrations or no pending work.
        1: A migration failed and was rolled back (MigrationExecutionError).
        2: Files or history are inconsistent (MigrationFileError, OSError).
        3: Environment issue/config failure (MigrationLockHeld, ValidationError, psycopg.Error).
    """
    parser = argparse.ArgumentParser(
        prog="python -m core.migrations",
        description="Apply pending PostgreSQL SQL migrations.",
    )
    parser.add_argument(
        "--migrations-dir",
        type=Path,
        default=DEFAULT_MIGRATIONS_DIR,
        help="Directory containing versioned .sql migration files.",
    )
    args = parser.parse_args(argv)

    try:
        settings = DatabaseSettings()
        applied = apply_migrations(settings, args.migrations_dir)
    except MigrationExecutionError as exc:
        _print_error(exc)
        return 1
    except (MigrationFileError, OSError) as exc:
        _print_error(exc)
        return 2
    except (MigrationLockHeld, ValidationError, psycopg.Error) as exc:
        _print_error(exc)
        return 3

    if applied:
        formatted = ", ".join(f"{version:04d}" for version in applied)
        print(f"applied {formatted}")
    else:
        print("no pending migrations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
