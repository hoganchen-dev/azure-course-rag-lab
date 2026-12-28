"""Shared pytest fixtures for the test suite."""

from collections.abc import Iterator

import psycopg
import pytest
from psycopg.rows import TupleRow

from core.db import connect
from core.migrations import DEFAULT_MIGRATIONS_DIR, apply_migrations
from core.settings import DatabaseSettings
from tests.db_safety import (
    create_test_database,
    drop_test_database,
    random_test_database_name,
)


@pytest.fixture(scope="session")
def db_settings() -> DatabaseSettings:
    """Load PostgreSQL connection settings from the environment only."""
    return DatabaseSettings(_env_file=None)


@pytest.fixture
def empty_db(db_settings: DatabaseSettings) -> Iterator[DatabaseSettings]:
    """Create a fresh, empty _test database per test, then drop it."""
    name = random_test_database_name(db_settings)
    create_test_database(db_settings, name)
    try:
        yield db_settings.model_copy(update={"postgres_db": name})
    finally:
        drop_test_database(db_settings, name)


@pytest.fixture(scope="session")
def migrated_db(db_settings: DatabaseSettings) -> Iterator[DatabaseSettings]:
    """Create one migrated _test database for the session, then drop it."""
    name = random_test_database_name(db_settings)
    create_test_database(db_settings, name)
    try:
        settings = db_settings.model_copy(update={"postgres_db": name})
        apply_migrations(settings, DEFAULT_MIGRATIONS_DIR)
        yield settings
    finally:
        drop_test_database(db_settings, name)


@pytest.fixture
def schema_conn(migrated_db: DatabaseSettings) -> Iterator[psycopg.Connection[TupleRow]]:
    """Yield a connection inside a transaction that always rolls back."""
    with connect(migrated_db) as conn:
        try:
            yield conn
        finally:
            conn.rollback()
