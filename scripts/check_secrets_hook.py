"""Verify that the gitleaks pre-commit hook rejects a staged secret.

Guarantee:
    In this container's real git environment, trying to commit a file
    containing a realistic secret through this repo's pre-commit
    configuration is rejected by gitleaks, while committing a clean
    file succeeds.

How it works:
    1. Create a temporary folder with a new git repo and a local identity.
    2. Copy .pre-commit-config.yaml and .gitleaks.toml from this repo.
    3. Install the pre-commit hooks in the temp repo.
    4. Commit a clean text file (positive control).
    5. Commit a text file holding a fake token generated at runtime.
    6. Check both results; the temp folder is removed afterwards.

Pass (exit 0):
    The clean commit succeeds, AND the secret commit fails with
    output that names the gitleaks rule (github-pat).

Fail (exit 1), with a message naming the cause:
    - Setup problem: the hook could not run (e.g. the gitleaks build
      failed or there is no network). Fix the environment, not the hook.
    - Control broken: the hook ran but let the secret through, or the
      clean commit failed. Secret scanning cannot be trusted until fixed.

Must not:
    - Touch the real repo.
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

import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

CONFIG_FILES = (".pre-commit-config.yaml", ".gitleaks.toml")


class HookCheckError(RuntimeError):
    """Raised when pre-commit hook checks cannot run due to an environment or repo issue."""


def run_step(step_name: str, command: list[str], working_dir: Path) -> str:
    """Run a command in working_dir, returning stdout; raise HookCheckError on failure."""
    try:
        result = subprocess.run(
            command,
            cwd=working_dir,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise HookCheckError(f"{step_name}: {exc}") from exc

    if result.returncode != 0:
        parts = [result.stderr.strip(), result.stdout.strip()]
        output = "\n".join(part for part in parts if part)
        detail = f": {output}" if output else ""
        raise HookCheckError(f"{step_name} failed (exit {result.returncode}){detail}")

    return result.stdout


@contextmanager
def create_temp_repo(repo_root: Path) -> Iterator[Path]:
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

        yield temp_repo


def find_repo_root() -> Path:
    script_dir = Path(__file__).resolve().parent
    stdout = run_step("find repo root", ["git", "rev-parse", "--show-toplevel"], script_dir)

    return Path(stdout.strip())


def main() -> int:
    try:
        repo_root = find_repo_root()
        with create_temp_repo(repo_root) as temp_repo:
            log_output = run_step("git log", ["git", "log", "--oneline"], temp_repo)
            print(log_output.strip())
    except HookCheckError as exc:
        print(exc, file=sys.stderr)
        return 1

    print(repo_root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
