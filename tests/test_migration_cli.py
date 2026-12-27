"""CLI tests for python -m core.migrations exit codes and output rules."""

from pathlib import Path

import pytest

from core.db import connect
from core.migrations import MIGRATION_LOCK_KEY, main
from core.settings import DatabaseSettings


@pytest.fixture
def cli_db(
    empty_db: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> DatabaseSettings:
    """Point the process environment at empty_db so main() never hits course_rag."""
    monkeypatch.setenv("POSTGRES_DB", empty_db.postgres_db)
    return empty_db


def test_a_missing_folder_exits_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify a missing migration directory reaches handling and exits 2."""
    missing_dir = tmp_path / "nope"
    code = main(["--migrations-dir", str(missing_dir)])
    captured = capsys.readouterr()

    assert code == 2
    assert "error:" in captured.err


def test_an_invalid_filename_exits_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify malformed migration filenames return exit code 2."""
    (tmp_path / "1_bad.sql").write_text("", encoding="utf-8")

    code = main(["--migrations-dir", str(tmp_path)])
    captured = capsys.readouterr()

    assert code == 2
    assert "error:" in captured.err


def test_invalid_settings_exit_3(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify invalid settings returns exit code 3."""
    monkeypatch.setenv("POSTGRES_PORT", "not-a-port")

    code = main(["--migrations-dir", str(tmp_path)])
    captured = capsys.readouterr()

    assert code == 3
    assert "error:" in captured.err


def test_an_unreachable_server_exits_3(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify an unreachable server returns exit code 3."""
    monkeypatch.setenv("POSTGRES_PORT", "1")

    code = main(["--migrations-dir", str(tmp_path)])
    captured = capsys.readouterr()

    assert code == 3
    assert "error:" in captured.err


@pytest.mark.db
def test_applying_exits_0_and_lists_versions(
    cli_db: DatabaseSettings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify CLI prints applied versions on first run and no-op on second."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")

    first_code = main(["--migrations-dir", str(tmp_path)])
    first_captured = capsys.readouterr()
    assert first_code == 0
    assert "0001" in first_captured.out

    second_code = main(["--migrations-dir", str(tmp_path)])
    second_captured = capsys.readouterr()
    assert second_code == 0
    assert "no pending migrations" in second_captured.out


@pytest.mark.db
def test_a_failing_migration_exits_1_and_names_the_file(
    cli_db: DatabaseSettings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify SQL execution failure returns exit 1 and names the failing file."""
    (tmp_path / "0001_broken.sql").write_bytes(b"SELECT * FROM missing_table;\n")

    code = main(["--migrations-dir", str(tmp_path)])
    captured = capsys.readouterr()

    assert code == 1
    assert "0001_broken.sql" in captured.err


@pytest.mark.db
def test_a_held_lock_exits_3(
    cli_db: DatabaseSettings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify lock contention returns exit 3."""
    (tmp_path / "0001_create_widgets.sql").write_bytes(b"CREATE TABLE widgets (id integer);\n")

    with connect(cli_db, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))
        code = main(["--migrations-dir", str(tmp_path)])
        captured = capsys.readouterr()

    assert code == 3
    assert "error:" in captured.err


@pytest.mark.db
def test_a_wrong_password_is_never_printed(
    cli_db: DatabaseSettings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify auth failures return exit code 3 without leaking password."""
    sentinel = "sentinel-not-a-real-password"
    monkeypatch.setenv("POSTGRES_PASSWORD", sentinel)

    code = main(["--migrations-dir", str(tmp_path)])
    captured = capsys.readouterr()

    assert code == 3
    assert sentinel not in (captured.out + captured.err)
