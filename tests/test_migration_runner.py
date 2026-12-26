"""Integration tests for applying versioned SQL migrations to PostgreSQL."""

from pathlib import Path

import psycopg
import pytest

from core.db import connect
from core.migrations import (
    MIGRATION_LOCK_KEY,
    ChecksumMismatch,
    MigrationExecutionError,
    MigrationLockHeld,
    MissingMigrationFile,
    OutOfOrderMigration,
    apply_migrations,
    migration_checksum,
)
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


@pytest.mark.db
def test_a_second_run_is_a_no_op(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify re-running apply_migrations on an up-to-date DB applies nothing."""
    content = b"CREATE TABLE widgets (id integer);\n"
    (tmp_path / "0001_create_widgets.sql").write_bytes(content)

    assert apply_migrations(empty_db, tmp_path) == [1]
    assert apply_migrations(empty_db, tmp_path) == []

    with connect(empty_db) as conn:
        count = conn.execute("SELECT count(*) FROM schema_migrations").fetchone()
        assert count == (1,)


@pytest.mark.db
def test_a_file_added_later_is_applied_on_the_next_run(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify only newly added migrations are applied on subsequent runs."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [1]

    (tmp_path / "0002_create_gadgets.sql").write_bytes(b"CREATE TABLE gadgets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [2]

    with connect(empty_db) as conn:
        versions = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        assert versions == [(1,), (2,)]


@pytest.mark.db
def test_a_multi_statement_file_runs_in_one_call(
    empty_db: DatabaseSettings, tmp_path: Path
) -> None:
    """Verify a migration with comments and several statements runs every statement."""
    content = (
        b"-- a comment line, like real migrations have\n"
        b"CREATE TABLE widgets (id integer);\n"
        b"INSERT INTO widgets (id) VALUES (1), (2);\n"
    )
    (tmp_path / "0001_create_widgets.sql").write_bytes(content)

    assert apply_migrations(empty_db, tmp_path) == [1]

    with connect(empty_db) as conn:
        count = conn.execute("SELECT count(*) FROM widgets").fetchone()
        assert count == (2,)


@pytest.mark.db
def test_a_failing_file_is_rolled_back_and_stops_the_run(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify a failed migration rolls back its DDL, keeps prior files, and halts."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")
    (tmp_path / "0002_create_gadgets.sql").write_bytes(
        b"CREATE TABLE gadgets (id integer);\nSELECT * FROM no_such_table;\n"
    )
    (tmp_path / "0003_create_sprockets.sql").write_bytes(b"CREATE TABLE sprockets (id integer);\n")

    with pytest.raises(
        MigrationExecutionError,
        match=r"0002_create_gadgets\.sql",
    ) as exc_info:
        apply_migrations(empty_db, tmp_path)

    assert isinstance(exc_info.value.__cause__, psycopg.errors.UndefinedTable)

    with connect(empty_db) as conn:
        versions = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        assert versions == [(1,)]

        assert conn.execute("SELECT to_regclass('public.widgets')").fetchone() == ("widgets",)
        assert conn.execute("SELECT to_regclass('public.gadgets')").fetchone() == (None,)
        assert conn.execute("SELECT to_regclass('public.sprockets')").fetchone() == (None,)


@pytest.mark.db
def test_the_file_and_its_record_commit_together(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify DDL and the schema_migrations insert roll back together on failure."""
    (tmp_path / "0001_sneaky.sql").write_bytes(
        b"INSERT INTO schema_migrations (version, name, checksum, duration_ms) "
        b"VALUES (1, 'x', 'y', 0);\n"
        b"CREATE TABLE widgets (id integer);\n"
    )

    with pytest.raises(MigrationExecutionError, match=r"0001_sneaky\.sql"):
        apply_migrations(empty_db, tmp_path)

    with connect(empty_db) as conn:
        assert conn.execute("SELECT to_regclass('public.widgets')").fetchone() == (None,)
        count = conn.execute("SELECT count(*) FROM schema_migrations").fetchone()
        assert count == (0,)


@pytest.mark.db
def test_an_edited_applied_file_is_rejected_and_nothing_new_is_applied(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify editing an applied migration blocks the run before new files apply."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [1]

    (tmp_path / "0001_create_widgets.sql").write_bytes(
        b"CREATE TABLE widgets (id integer, label text);\n"
    )
    (tmp_path / "0002_create_gadgets.sql").write_bytes(b"CREATE TABLE gadgets (id integer);\n")

    with pytest.raises(ChecksumMismatch, match=r"0001_create_widgets\.sql"):
        apply_migrations(empty_db, tmp_path)
    with connect(empty_db) as conn:
        versions = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        assert versions == [(1,)]
        assert conn.execute("SELECT to_regclass('public.gadgets')").fetchone() == (None,)


@pytest.mark.db
def test_a_crlf_checkout_is_not_an_edit(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify CRLF line endings on an already-applied file do not trigger drift."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [1]

    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\r\n")
    assert apply_migrations(empty_db, tmp_path) == []


@pytest.mark.db
def test_a_deleted_applied_file_is_rejected_and_nothing_new_is_applied(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify deleting an applied file blocks the run before new files apply."""
    m1_path = tmp_path / "0001_create_widgets.sql"
    m1_path.write_bytes(b"CREATE TABLE widgets (id integer);\n")
    (tmp_path / "0002_create_gadgets.sql").write_bytes(b"CREATE TABLE gadgets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [1, 2]

    m1_path.unlink()
    (tmp_path / "0003_create_sprockets.sql").write_bytes(b"CREATE TABLE sprockets (id integer);\n")

    with pytest.raises(MissingMigrationFile, match=r"0001"):
        apply_migrations(empty_db, tmp_path)

    with connect(empty_db) as conn:
        versions = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        assert versions == [(1,), (2,)]
        assert conn.execute("SELECT to_regclass('public.sprockets')").fetchone() == (None,)


@pytest.mark.db
def test_a_late_arriving_older_migration_is_rejected(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify adding a back-dated migration after newer ones are applied is rejected."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")
    (tmp_path / "0003_create_sprockets.sql").write_bytes(b"CREATE TABLE sprockets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [1, 3]

    (tmp_path / "0002_create_gadgets.sql").write_bytes(b"CREATE TABLE gadgets (id integer);\n")
    with pytest.raises(OutOfOrderMigration, match=r"0002"):
        apply_migrations(empty_db, tmp_path)

    with connect(empty_db) as conn:
        versions = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        assert versions == [(1,), (3,)]
        assert conn.execute("SELECT to_regclass('public.gadgets')").fetchone() == (None,)


@pytest.mark.db
def test_a_held_lock_stops_the_run_before_anything_changes(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify a held advisory lock aborts before bootstrapping schema_migrations."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")

    with connect(empty_db, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))

        with pytest.raises(MigrationLockHeld):
            apply_migrations(empty_db, tmp_path)

        schema_table = holder.execute("SELECT to_regclass('public.schema_migrations')").fetchone()
        assert schema_table == (None,)

    assert apply_migrations(empty_db, tmp_path) == [1]


@pytest.mark.db
def test_the_lock_is_released_after_a_successful_run(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify the session advisory lock is released when apply_migrations finishes."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")
    assert apply_migrations(empty_db, tmp_path) == [1]

    with connect(empty_db, autocommit=True) as other:
        acquired = other.execute(
            "SELECT pg_try_advisory_lock(%s)",
            (MIGRATION_LOCK_KEY,),
        ).fetchone()
        assert acquired == (True,)


@pytest.mark.db
def test_the_lock_is_released_after_a_failed_run(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify the session advisory lock is released after a migration error."""
    (tmp_path / "0001_broken.sql").write_bytes(b"SELECT * FROM missing_table;\n")

    with pytest.raises(MigrationExecutionError):
        apply_migrations(empty_db, tmp_path)

    with connect(empty_db, autocommit=True) as other:
        acquired = other.execute(
            "SELECT pg_try_advisory_lock(%s)",
            (MIGRATION_LOCK_KEY,),
        ).fetchone()
        assert acquired == (True,)


@pytest.mark.db
def test_the_lock_is_held_while_migrations_run(
    empty_db: DatabaseSettings,
    tmp_path: Path,
) -> None:
    """Verify the advisory lock remains held during migration execution."""
    (tmp_path / "0001_probe.sql").write_bytes(
        b"CREATE TABLE lock_probe AS\n"
        b"SELECT count(*) AS held\n"
        b"FROM pg_locks\n"
        b"WHERE locktype = 'advisory' AND pid = pg_backend_pid();\n"
    )

    assert apply_migrations(empty_db, tmp_path) == [1]

    with connect(empty_db) as conn:
        held = conn.execute("SELECT held FROM lock_probe").fetchone()
        assert held == (1,)
