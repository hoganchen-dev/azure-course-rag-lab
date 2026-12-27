"""Safety guards that keep test fixtures away from non-test databases."""

import secrets
from typing import Final

from psycopg import sql

from core.db import connect
from core.settings import DatabaseSettings

MAX_IDENTIFIER_BYTES: Final[int] = 63  # PostgreSQL NAMEDATALEN - 1
REQUIRED_TEST_SUFFIX: Final[str] = "_test"


class UnsafeTestDatabaseName(Exception):
    """Raised when a database name fails safety checks for test DDL operations."""


def assert_safe_test_database_name(name: str) -> None:
    """Raise unless name ends in a non-empty _test and fits in 63 UTF-8 bytes.

    Args:
        name: Candidate database name prior to CREATE/DROP operations.

    Raises:
        UnsafeTestDatabaseName: if the name does not end with a non-empty
        "_test" suffix or exceeds PostgreSQL's 63-byte identifier limit.
    """
    if not name.endswith(REQUIRED_TEST_SUFFIX) or name == REQUIRED_TEST_SUFFIX:
        raise UnsafeTestDatabaseName(
            f"Database name {name!r} must have a non-empty prefix and end with "
            f"{REQUIRED_TEST_SUFFIX!r}."
        )

    encoded_len = len(name.encode("utf-8"))
    if encoded_len > MAX_IDENTIFIER_BYTES:
        raise UnsafeTestDatabaseName(
            f"Database name {name!r} is {encoded_len} UTF-8 bytes (max "
            f"{MAX_IDENTIFIER_BYTES}) and would be truncated by PostgreSQL."
        )


def create_test_database(db_settings: DatabaseSettings, db_name: str) -> None:
    """Create a guarded PostgreSQL test database using autocommit DDL.

    Args:
        db_settings: Connection settings used to reach the administrative database.
        db_name: Candidate database name, validated before any connection is opened.
    """
    assert_safe_test_database_name(db_name)
    stmt = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name))
    with connect(db_settings, dbname="postgres", autocommit=True) as conn:
        conn.execute(stmt)


def drop_test_database(db_settings: DatabaseSettings, db_name: str) -> None:
    """Drop a guarded PostgreSQL test database, closing any open sessions first.

    Args:
        db_settings: Connection settings used to reach the administrative database.
        db_name: Candidate database name, validated before any connection is opened.
    """
    assert_safe_test_database_name(db_name)
    stmt = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db_name))
    with connect(db_settings, dbname="postgres", autocommit=True) as conn:
        conn.execute(stmt)


def random_test_database_name(settings: DatabaseSettings) -> str:
    """Return a unique, guarded ''_test'' database name for a test run."""

    return f"{settings.postgres_db}_{secrets.token_hex(4)}_test"
