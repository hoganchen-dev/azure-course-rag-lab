"""Unit tests for the test-database safety guard."""

import pytest

from tests.db_safety import UnsafeTestDatabaseName, assert_safe_test_database_name


def test_accepts_a_test_name() -> None:
    """Verify a standard lowercase _test database name passes."""
    assert_safe_test_database_name("course_rag_test")


@pytest.mark.parametrize(
    "name",
    [
        "course_rag",
        "course_rag_test_backup",
        "course_rag_TEST",
        "_test",
        "",
        "é" * 30 + "_test",  # 35 characters, but 65 UTF-8 bytes ("é" is 2 bytes), must be rejected
    ],
)
def test_rejects_unsafe_names(name: str) -> None:
    """Verify non-_test, malformed, or overly long database names are rejected."""
    with pytest.raises(UnsafeTestDatabaseName):
        assert_safe_test_database_name(name)


def test_accepts_exactly_63_bytes() -> None:
    """Verify a 63-byte _test identifier passes the boundary check."""
    assert_safe_test_database_name("a" * 58 + "_test")


def test_rejects_a_name_over_63_bytes_and_says_why() -> None:
    """Rejects a database name over 63 bytes and explicitly tells the reason."""
    with pytest.raises(
        UnsafeTestDatabaseName,
        match=r"64 UTF-8 bytes.*63.*truncated by PostgreSQL",
    ):
        assert_safe_test_database_name("a" * 59 + "_test")
