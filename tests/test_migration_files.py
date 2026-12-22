"""Unit tests for SQL migration filename parsing."""

import pytest

from core.migrations import (
    InvalidMigrationName,
    MigrationFile,
    parse_migration_filename,
)


def test_parses_version_and_name() -> None:
    result = parse_migration_filename("0001_enable_vector.sql")
    assert result == MigrationFile(version=1, name="enable_vector")


@pytest.mark.parametrize(
    "bad",
    [
        "enable_vector.sql",
        "0001.sql",
        "0001_Enable-vector.sql",
        "0001-enable.sql",
        "0001_Enable.sql",
        "0001_.sql",
        "0001_x.txt",
        "0001_x.sql.bak",
        "0000_init.sql",
        "1_x.sql",
        "00001_x.sql",
        "0001__x.sql",
        "0001_x_.sql",
    ],
)
def test_rejects_bad_names(bad: str) -> None:
    with pytest.raises(InvalidMigrationName):
        parse_migration_filename(bad)
