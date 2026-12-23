"""Parse, validate, discover and checksum SQL migration filenames."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path


class MigrationFileError(Exception):
    """Base Exception for SQL migration file errors."""


class InvalidMigrationName(MigrationFileError):
    """Raised when a migration filename does not match the expected pattern."""


class DuplicateMigrationVersion(MigrationFileError):
    """Raised when two migration files share a version."""


@dataclass(frozen=True)
class MigrationFile:
    """Parsed representation of a SQL migration filename."""

    version: int
    name: str


MIGRATION_FILENAME_PATTERN = re.compile(r"(\d{4})_([a-z0-9]+(?:_[a-z0-9]+)*)\.sql")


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
