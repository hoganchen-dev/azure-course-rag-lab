"""Integration tests for applying versioned SQL migrations to PostgreSQL."""

from pathlib import Path

import pytest

from core.db import connect
from core.migrations import apply_migrations, migration_checksum
from core.settings import DatabaseSettings


@pytest.mark.db
def test_empty_folder_creates_schema_migrations_with_no_rows(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify an empty directory bootstraps schema_migrations with zero rows."""
    assert apply_migrations(empty_db, tmp_path) == []

    with connect(empty_db) as conn:
        table_regclass = conn.execute("SELECT to_regclass('public.schema_migrations')").fetchone()
        assert table_regclass == ("schema_migrations",)

        count = conn.execute("SELECT count(*) FROM schema_migrations").fetchone()
        assert count == (0,)


@pytest.mark.db
def test_applies_one_file_and_records_it(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify a single migration executes, commits, and records its checksum."""
    content = b"CREATE TABLE widgets (id integer);\n"
    (tmp_path / "0001_create_widgets.sql").write_bytes(content)

    assert apply_migrations(empty_db, tmp_path) == [1]

    with connect(empty_db) as conn:
        widgets_regclass = conn.execute("SELECT to_regclass('public.widgets')").fetchone()
        assert widgets_regclass == ("widgets",)

        row = conn.execute(
            """
            SELECT version, name, checksum, duration_ms
            FROM schema_migrations
            """
        ).fetchone()
        assert row is not None
        assert row[:3] == (1, "create_widgets", migration_checksum(content))
        assert row[3] >= 0
