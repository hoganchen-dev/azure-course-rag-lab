"""Unit tests for migration history verification rules."""

import pytest

from core.migrations import ChecksumMismatch, MigrationFile, verify_history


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
