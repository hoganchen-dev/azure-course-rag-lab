"""Integration tests for PostgreSQL connection handling."""

import pytest

from core.db import connect
from core.settings import DatabaseSettings
from tests.db_safety import (
    UnsafeTestDatabaseName,
    create_test_database,
    drop_test_database,
    random_test_database_name,
)


@pytest.mark.db
def test_connect_reaches_the_server(db_settings: DatabaseSettings) -> None:
    """Verify connect() opens a live session against the postgres database."""
    with connect(db_settings, dbname="postgres") as conn:
        row = conn.execute("SELECT 1").fetchone()
        assert row == (1,)


@pytest.mark.db
def test_helpers_refuse_a_non_test_name(db_settings: DatabaseSettings) -> None:
    """Verify DDL helpers refuse non-_test name before connecting."""
    with pytest.raises(UnsafeTestDatabaseName):
        drop_test_database(db_settings, "course_rag")
    with pytest.raises(UnsafeTestDatabaseName):
        create_test_database(db_settings, "course_rag")


@pytest.mark.db
def test_create_then_drop_removes_the_database(db_settings: DatabaseSettings) -> None:
    """Verify create_test_database and drop_test_database manage pg_database."""
    name = random_test_database_name(db_settings)

    create_test_database(db_settings, name)
    try:
        with connect(db_settings, dbname="postgres") as conn:
            exists = (
                conn.execute(
                    "SELECT 1 FROM pg_database WHERE datname = %s",
                    (name,),
                ).fetchone()
                is not None
            )
            assert exists is True
    finally:
        drop_test_database(db_settings, name)

    with connect(db_settings, dbname="postgres") as conn:
        exists_after_drop = (
            conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (name,),
            ).fetchone()
            is not None
        )
        assert exists_after_drop is False


@pytest.mark.db
def test_empty_db_is_a_fresh_test_database_with_no_tables(
    empty_db: DatabaseSettings,
) -> None:
    """Verify empty_db yields a _test database with an empty public schema."""
    assert empty_db.postgres_db.endswith("_test")

    with connect(empty_db) as conn:
        current_db = conn.execute("SELECT current_database()").fetchone()
        assert current_db == (empty_db.postgres_db,)

        table_count = conn.execute(
            """
            SELECT count(*)
            FROM information_schema.tables
            WHERE table_schema = 'public'
            """
        ).fetchone()
        assert table_count == (0,)
