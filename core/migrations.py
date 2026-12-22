"""Parse and validate SQL migration filenames."""

import re
from dataclasses import dataclass


class MigrationFileError(Exception):
    """Base Exception for SQL migration file errors."""


class InvalidMigrationName(MigrationFileError):
    """Raised when a migration filename does not match the expected pattern."""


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
