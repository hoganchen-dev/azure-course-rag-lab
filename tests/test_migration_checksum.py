"""Unit tests for SQL migration byte normalization and SHA-256 checksums."""

from core.migrations import migration_checksum, normalize_migration_bytes


def test_crlf_and_lf_give_the_same_checksum() -> None:
    """Verify CRLF and LF line endings normalize to the same checksum."""
    assert migration_checksum(b"SELECT 1;\r\nSELECT 2;\r\n") == migration_checksum(
        b"SELECT 1;\nSELECT 2;\n"
    )


def test_real_edit_changes_the_checksum() -> None:
    """Verify distinct SQL content produces different checksum."""
    assert migration_checksum(b"SELECT 1;\n") != migration_checksum(b"SELECT 2;\n")


def test_known_value_pins_the_algorithm() -> None:
    """Verify empty input matches the published SHA-256 hex digest."""
    assert (
        migration_checksum(b"")
        == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


def test_normalize_only_replaces_crlf() -> None:
    """Verify only CRLF is normalized; lone CR and trailing spaces are kept."""
    raw = b"SELECT 1;   \r\nSELECT 2;\rSELECT 3; \n"
    assert normalize_migration_bytes(raw) == b"SELECT 1;   \nSELECT 2;\rSELECT 3; \n"
