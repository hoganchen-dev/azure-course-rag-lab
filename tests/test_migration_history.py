"""Unit tests for migration history verification rules."""

import pytest

from core.migrations import (
    ChecksumMismatch,
    MigrationFile,
    MissingMigrationFile,
    OutOfOrderMigration,
    verify_history,
)


def test_matching_checksums_pass() -> None:
    """Verify matching applied checksums pass without error."""
    m1 = MigrationFile(1, "a")
    verify_history([(m1, "aaa")], {1: "aaa"})


def test_a_pending_file_is_not_checked() -> None:
    """Verify unapplied files on disk do not fail history verification."""
    m1 = MigrationFile(1, "a")
    m2 = MigrationFile(2, "b")
    verify_history([(m1, "aaa"), (m2, "bbb")], {1: "aaa"})


def test_a_changed_applied_file_is_rejected() -> None:
    """Verify checksum drift on an applied migration raises ChecksumMismatch."""
    m1 = MigrationFile(1, "a")

    with pytest.raises(ChecksumMismatch, match=r"0001_a\.sql"):
        verify_history([(m1, "new")], {1: "old"})


def test_a_missing_applied_file_is_rejected() -> None:
    """Verify an applied version without a matching file raises MissingMigrationFile."""
    m1 = MigrationFile(1, "a")

    with pytest.raises(MissingMigrationFile, match=r"0002"):
        verify_history([(m1, "aaa")], {1: "aaa", 2: "bbb"})


def test_every_missing_file_is_listed() -> None:
    """Verify all missing applied versions are sorted and listed together."""
    m1 = MigrationFile(1, "a")

    with pytest.raises(MissingMigrationFile, match=r"0002, 0009"):
        verify_history([(m1, "aaa")], {1: "aaa", 2: "bbb", 9: "iii"})


def test_an_empty_folder_against_an_applied_history_is_rejected() -> None:
    """Verify pointing at an empty directory with applied history fails fast."""
    with pytest.raises(MissingMigrationFile, match=r"0001"):
        verify_history([], {1: "aaa"})


def test_a_pending_file_older_than_the_newest_applied_one_is_rejected() -> None:
    """Verify an unapplied file below the highest applied version is rejected."""
    m1 = MigrationFile(1, "a")
    m2 = MigrationFile(2, "b")
    m3 = MigrationFile(3, "c")

    with pytest.raises(OutOfOrderMigration, match=r"0002_b\.sql"):
        verify_history([(m1, "aaa"), (m2, "bbb"), (m3, "ccc")], {1: "aaa", 3: "ccc"})


def test_the_message_suggests_the_next_free_version() -> None:
    """Verify the out-of-order error recommends max(applied) + 1."""
    m1 = MigrationFile(1, "a")
    m2 = MigrationFile(2, "b")
    m3 = MigrationFile(3, "c")

    with pytest.raises(OutOfOrderMigration, match=r"0004"):
        verify_history([(m1, "aaa"), (m2, "bbb"), (m3, "ccc")], {1: "aaa", 3: "ccc"})


def test_a_gap_in_versions_is_allowed() -> None:
    """Verify non-contiguous version numbers do not trigger out-of-order errors."""
    m1 = MigrationFile(1, "a")
    m3 = MigrationFile(3, "c")

    verify_history([(m1, "aaa"), (m3, "ccc")], {1: "aaa", 3: "ccc"})
    verify_history([(m1, "aaa"), (m3, "ccc")], {1: "aaa"})


def test_a_fresh_database_accepts_any_files() -> None:
    """Verify an empty applied history does not fail max() or ordering checks."""
    m1 = MigrationFile(1, "a")
    m2 = MigrationFile(2, "b")

    verify_history([(m1, "aaa"), (m2, "bbb")], {})
