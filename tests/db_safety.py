"""Safety guards that keep test fixtures away from non-test databases."""

from typing import Final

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
