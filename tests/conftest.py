"""Shared pytest fixtures for the test suite."""

import pytest

from core.settings import DatabaseSettings


@pytest.fixture(scope="session")
def db_settings() -> DatabaseSettings:
    """Load PostgreSQL connection settings from the environment only."""
    return DatabaseSettings(_env_file=None)
