"""Integration tests for PostgreSQL connection handling."""

import pytest

from core.db import connect
from core.settings import DatabaseSettings


@pytest.mark.db
def test_connect_reaches_the_server(db_settings: DatabaseSettings) -> None:
    """Verify connect() opens a live session against the postgres database."""
    with connect(db_settings, dbname="postgres") as conn:
        row = conn.execute("SELECT 1").fetchone()
        assert row == (1,)
