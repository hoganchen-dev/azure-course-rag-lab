"""Unit tests for SQL migration filename parsing and directory discovery."""

from pathlib import Path

import pytest

from core.migrations import (
    DuplicateMigrationVersion,
    InvalidMigrationName,
    MigrationFile,
    discover_migrations,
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
        "0002_typo.sq",
    ],
)
def test_rejects_bad_names(bad: str) -> None:
    with pytest.raises(InvalidMigrationName):
        parse_migration_filename(bad)


def test_returns_files_sorted_by_version_not_by_name(tmp_path: Path) -> None:
    for name in ("0010_c.sql", "0002_b.sql", "0001_a.sql"):
        (tmp_path / name).write_text("", encoding="utf-8")

    result = discover_migrations(tmp_path)
    assert [m.version for m in result] == [1, 2, 10]


def test_rejects_duplicate_versions(tmp_path: Path) -> None:
    (tmp_path / "0001_a.sql").write_text("", encoding="utf-8")
    (tmp_path / "0001_b.sql").write_text("", encoding="utf-8")

    with pytest.raises(DuplicateMigrationVersion, match=r"0001_a\.sql.*0001_b\.sql"):
        discover_migrations(tmp_path)


def test_ignores_hidden_files_and_subfolders(tmp_path: Path) -> None:
    (tmp_path / ".gitkeep").write_text("", encoding="utf-8")
    (tmp_path / "0003_x.sql").mkdir()
    (tmp_path / "0001_a.sql").write_text("", encoding="utf-8")

    result = discover_migrations(tmp_path)

    assert result == [MigrationFile(1, "a")]


def test_empty_folder_gives_an_empty_list(tmp_path: Path) -> None:
    assert discover_migrations(tmp_path) == []


def test_missing_folder_raises_file_not_found_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        discover_migrations(tmp_path / "does_not_exist")


def test_rejects_a_bad_name_in_the_folder(tmp_path: Path) -> None:
    (tmp_path / "0001_a.sql").write_text("", encoding="utf-8")
    (tmp_path / "0002_typo.sq").write_text("", encoding="utf-8")

    with pytest.raises(InvalidMigrationName):
        discover_migrations(tmp_path)


def test_filename_round_trips_through_the_parser() -> None:
    """Verify MigrationFile.filename reconstructs the original parsed filename."""
    original = "0001_enable_vector.sql"
    assert parse_migration_filename(original).filename == original
