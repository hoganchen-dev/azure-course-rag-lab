"""Shared pytest fixtures for the test suite."""

from collections.abc import Iterator

import pytest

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
