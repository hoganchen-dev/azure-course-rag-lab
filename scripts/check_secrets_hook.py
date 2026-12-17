"""Verify that the gitleaks pre-commit hook rejects a staged secret.

Guarantee:
    - In a temporary repo using this repo's pre-commit configuration,
      gitleaks rejects a commit holding a realistic secret, while a
      clean commit succeeds.
    - Git writes nothing to stderr in the real repo. Any warning there
      makes gitleaks skip its scan and still report "no leaks found".
      The temporary repo can't show this: git only reads safe.directory
      for folders owned by someone else (ADR 0005).

How it works:
    1. Run a read-only git command in the real repo; stderr must be empty.
    2. Create a temporary folder with a new git repo and a local identity.
    3. Copy .pre-commit-config.yaml and .gitleaks.toml from this repo.
    4. Install the pre-commit hooks in the temp repo.
    5. Commit a clean text file (positive control).
    6. Try to commit a text file holding a fake token generated at runtime.
    The temp folder is removed afterwards, also on failure.

Pass (exit 0):
    Git is quiet in the real repo, the clean commit succeeds, AND the
    secret commit fails with output that names the gitleaks rule
    (github-pat).

Fail (exit 1), with a message naming the cause:
    - Setup problem: the hook could not run (e.g. the gitleaks build
      failed or there is no network). Fix the environment, not the hook.
    - Control broken: git writes to stderr in the real repo, the secret
      got through, or the clean commit failed. Secret scanning cannot be
      trusted until fixed.

Must not:
    - Change the real repo.
    - Print the token.
    - Edit the global gitconfig.

Known limits:
    - After a container rebuild, the first run builds gitleaks (about
      381 MB, needs network), so it is slow and fails offline.
    - Test files must be well-formed text (newline at the end, no
      trailing spaces, not .py), or other hooks may fail the commit.
    - Results apply to the pinned gitleaks version (v8.30.1); re-run
      the canary whenever the pre-commit config changes.
"""

import secrets
import shutil
import string
import subprocess
import sys
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

CONFIG_FILES = (".pre-commit-config.yaml", ".gitleaks.toml")
GITLEAKS_RULE = "github-pat"


class ControlBrokenError(RuntimeError):
    """Raised when secret scanning gives the wrong result or can't be trusted."""


class HookCheckError(RuntimeError):
    """Raised when pre-commit hook checks cannot run due to an environment or repo issue."""


def run_command(
    step_name: str, command: list[str], working_dir: Path
) -> subprocess.CompletedProcess[str]:
    """Run a command in working_dir, whatever its exit code; raise HookCheckError if it can't start.

    The environment is passed on unchanged: the checks must see the real git configuration.
    """
    try:
        return subprocess.run(
            command,
            cwd=working_dir,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise HookCheckError(f"{step_name}: {exc}") from exc


def combined_output(result: subprocess.CompletedProcess[str]) -> str:
    """Return the non-empty parts of stderr and stdout, stderr first."""
    parts = [result.stderr.strip(), result.stdout.strip()]
    return "\n".join(part for part in parts if part)


def run_step(step_name: str, command: list[str], working_dir: Path) -> str:
    """Run a command in working_dir, returning stdout; raise HookCheckError on failure."""
    result = run_command(step_name, command, working_dir)

    if result.returncode != 0:
        output = combined_output(result)
        detail = f": {output}" if output else ""
        raise HookCheckError(f"{step_name} failed (exit {result.returncode}){detail}")

    return result.stdout


@contextmanager
def create_temp_repo(repo_root: Path) -> Generator[Path]:
    """Create an isolated temporary git repo with copied configs, initial commit, and hooks."""
    with tempfile.TemporaryDirectory(prefix="secrets-canary-") as tmp_dir:
        temp_repo = Path(tmp_dir)

        run_step("git init", ["git", "init", "-b", "main"], temp_repo)
        run_step("set git user.name", ["git", "config", "user.name", "Secrets Canary"], temp_repo)
        run_step(
            "set git user.email",
            ["git", "config", "user.email", "secrets-canary@example.local"],
            temp_repo,
        )

        try:
            for filename in CONFIG_FILES:
                shutil.copy2(repo_root / filename, temp_repo / filename)
        except OSError as exc:
            raise HookCheckError(f"copy config files: {exc}") from exc

        run_step("stage config files", ["git", "add", *CONFIG_FILES], temp_repo)
        run_step(
            "commit config files",
            ["git", "commit", "-m", "Add pre-commit and gitleaks config"],
            temp_repo,
        )
        run_step(
            "install pre-commit hook", [sys.executable, "-m", "pre_commit", "install"], temp_repo
        )
        run_step(
            "install pre-commit hook environments",
            [sys.executable, "-m", "pre_commit", "install-hooks"],
            temp_repo,
        )

        yield temp_repo


def find_repo_root() -> Path:
    script_dir = Path(__file__).resolve().parent
    stdout = run_step("find repo root", ["git", "rev-parse", "--show-toplevel"], script_dir)

    return Path(stdout.strip())


def check_git_is_quiet(repo_root: Path) -> None:
    """Verify that git writes nothing to stderr in the real repo (read-only)."""
    step_name = "read staged changes in the real repo"
    result = run_command(step_name, ["git", "diff", "--staged", "--name-only"], repo_root)

    if result.returncode != 0:
        raise HookCheckError(
            f"{step_name} failed (exit {result.returncode}): {combined_output(result)}"
        )

    warnings = result.stderr.strip()
    if warnings:
        raise ControlBrokenError(
            f"git writes to stderr in the real repo, so gitleaks may skip its scan: {warnings}"
        )


def check_clean_commit(temp_repo: Path) -> None:
    """Create and commit a clean file to verify hooks allow non-secret changes."""
    clean_file = temp_repo / "clean.txt"
    try:
        clean_file.write_text(
            "This is a clean test file for hook verification.\n", encoding="utf-8"
        )
    except OSError as exc:
        raise HookCheckError(f"write clean file: {exc}") from exc
    run_step("stage clean file", ["git", "add", "clean.txt"], temp_repo)

    try:
        run_step("commit clean file", ["git", "commit", "-m", "Add clean test file"], temp_repo)
    except HookCheckError as exc:
        raise ControlBrokenError(f"clean commit was rejected: {exc}") from exc


def make_fake_token() -> str:
    """Build a random string shaped like a GitHub token, so none is stored in this file."""
    alphabet = string.ascii_letters + string.digits
    return "ghp_" + "".join(secrets.choice(alphabet) for _ in range(36))


def check_secret_commit(temp_repo: Path) -> None:
    """Try to commit a fake token and verify that gitleaks is what rejects it."""
    token = make_fake_token()
    secret_file = temp_repo / "secret.txt"
    try:
        secret_file.write_text(f"github_token = {token}\n", encoding="utf-8")
    except OSError as exc:
        raise HookCheckError(f"write secret file: {exc}") from exc
    run_step("stage secret file", ["git", "add", "secret.txt"], temp_repo)

    result = run_command(
        "commit secret file", ["git", "commit", "-m", "Add fake secret"], temp_repo
    )
    # The hook redacts too; this keeps the token out of our output even if that changes.
    output = combined_output(result).replace(token, "[REDACTED]")

    if result.returncode == 0:
        raise ControlBrokenError(f"the fake secret was committed: {output}")
    if GITLEAKS_RULE not in output:
        raise ControlBrokenError(
            f"the secret commit failed, but not on the {GITLEAKS_RULE} rule: {output}"
        )


def main() -> int:
    try:
        repo_root = find_repo_root()
        check_git_is_quiet(repo_root)
        with create_temp_repo(repo_root) as temp_repo:
            check_clean_commit(temp_repo)
            check_secret_commit(temp_repo)
    except ControlBrokenError as exc:
        print(f"control broken: {exc}", file=sys.stderr)
        return 1
    except HookCheckError as exc:
        print(f"setup problem: {exc}", file=sys.stderr)
        return 1

    print("OK: gitleaks rejects a staged secret, and git is quiet in this repo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
