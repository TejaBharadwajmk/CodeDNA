import os
import shutil
import subprocess
from pathlib import Path

import pytest


def _find_git_bash() -> str | None:
    git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    if git_bash.is_file():
        return str(git_bash)
    found = shutil.which("bash")
    if found and "system32" not in found.lower():
        return found
    return None


BASH_EXE = _find_git_bash()
SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "backup_postgres.sh"


def _write_mock_docker(bin_dir: Path, log_file: Path, mode: str = "success") -> None:
    docker_sh = bin_dir / "docker"
    docker_sh.write_text(
        f"""#!/usr/bin/env bash
set -euo pipefail
echo "$*" >> "{log_file.as_posix()}"

if [[ "$*" == *"pg_dump"* ]]; then
  if [[ "{mode}" == "compose_fail" ]]; then
    echo "mock docker compose pg_dump error" >&2
    exit 1
  fi
  if [[ "{mode}" == "corrupt_gzip" ]]; then
    # Output invalid gzip bytes only when caller doesn't re-gzip, or handled via gzip wrapper
    echo "-- valid sql"
    exit 0
  fi
  echo "-- PostgreSQL database dump"
  echo "CREATE TABLE users (id text);"
  exit 0
fi

if [[ "$*" == *"SELECT 1 FROM pg_database"* ]]; then
  if [[ "{mode}" == "db_collision" ]]; then
    echo "1"
  else
    echo ""
  fi
  exit 0
fi

if [[ "$*" == *"createdb"* ]]; then
  exit 0
fi

if [[ "$*" == *"psql -v ON_ERROR_STOP=1"*"SELECT table_name"* ]]; then
  if [[ "{mode}" == "missing_tables" ]]; then
    printf "alembic_version\\nusers\\n"
  else
    printf "alembic_version\\nusers\\nworkspaces\\ntasks\\npolicies\\napprovals\\naudit_logs\\nworkspace_integrations\\n"
  fi
  exit 0
fi

if [[ "$*" == *"psql -v ON_ERROR_STOP=1"* ]]; then
  cat >/dev/null
  if [[ "{mode}" == "restore_fail" ]]; then
    echo "mock psql restore error" >&2
    exit 1
  fi
  exit 0
fi

if [[ "$*" == *"dropdb"* ]]; then
  exit 0
fi

exit 0
""",
        encoding="utf-8",
        newline="\n",
    )
    docker_sh.chmod(0o755)


def _run_backup_script(tmp_path: Path, mode: str = "success") -> tuple[subprocess.CompletedProcess[str], Path, Path]:
    assert BASH_EXE is not None
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log_file = tmp_path / "docker_calls.log"
    _write_mock_docker(bin_dir, log_file, mode=mode)

    if mode == "corrupt_gzip":
        mock_gzip = bin_dir / "gzip"
        mock_gzip.write_text(
            """#!/usr/bin/env bash
if [[ "${1:-}" == "-t" ]]; then
  echo "gzip: invalid compressed data" >&2
  exit 1
fi
cat >/dev/null
printf "NOT_A_GZIP_STREAM"
""",
            encoding="utf-8",
            newline="\n",
        )
        mock_gzip.chmod(0o755)

    env_file = tmp_path / ".env.prod"
    env_file.write_text("POSTGRES_USER=codedna\nPOSTGRES_DB=codedna\n", encoding="utf-8")

    env = os.environ.copy()
    env["PATH"] = f"{str(bin_dir)}{os.pathsep}{env.get('PATH', '')}"
    env["ENV_FILE"] = env_file.as_posix()
    env["BACKUP_DIR"] = tmp_path.as_posix()
    env["COMPOSE_FILE"] = "docker-compose.prod.yml"

    proc = subprocess.run(
        [
            BASH_EXE,
            "-c",
            f'BIN_UNIX="$(cygpath -u "{bin_dir.as_posix()}" 2>/dev/null || echo "{bin_dir.as_posix()}")"; '
            f'export PATH="$BIN_UNIX:$PATH"; '
            f'exec "{SCRIPT_PATH.as_posix()}"',
        ],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if "0xC0000022" in proc.stderr or "NtCreateDirectoryObject" in proc.stderr:
        pytest.skip("Git Bash MSYS2 shared-memory blocked by Windows sandbox")
    return proc, log_file, tmp_path


@pytest.mark.skipif(BASH_EXE is None, reason="Git Bash is not available")
def test_backup_script_success(tmp_path: Path) -> None:
    proc, log_file, out_dir = _run_backup_script(tmp_path, mode="success")
    assert proc.returncode == 0, proc.stderr
    assert "Backup and restore verification succeeded:" in proc.stdout
    calls = log_file.read_text(encoding="utf-8")
    assert f"--env-file {(tmp_path / '.env.prod').as_posix()}" in calls
    assert "createdb" in calls
    assert "dropdb --if-exists" in calls
    assert len(list(out_dir.glob("codedna_backup_*.sql.gz"))) == 1


@pytest.mark.skipif(BASH_EXE is None, reason="Git Bash is not available")
def test_backup_script_corrupt_archive_fails_and_cleans_up(tmp_path: Path) -> None:
    proc, log_file, out_dir = _run_backup_script(tmp_path, mode="corrupt_gzip")
    assert proc.returncode != 0
    assert "gzip integrity verification" in proc.stderr
    calls = log_file.read_text(encoding="utf-8")
    assert "createdb" not in calls
    assert list(out_dir.glob("codedna_backup_*.sql.gz")) == []


@pytest.mark.skipif(BASH_EXE is None, reason="Git Bash is not available")
def test_backup_script_restore_failure_triggers_cleanup_trap(tmp_path: Path) -> None:
    proc, log_file, out_dir = _run_backup_script(tmp_path, mode="restore_fail")
    assert proc.returncode != 0
    assert "Failed to restore backup" in proc.stderr
    calls = log_file.read_text(encoding="utf-8")
    assert "createdb" in calls
    assert "dropdb --if-exists" in calls
    assert list(out_dir.glob("codedna_backup_*.sql.gz")) == []


@pytest.mark.skipif(BASH_EXE is None, reason="Git Bash is not available")
def test_backup_script_missing_tables_triggers_cleanup_trap(tmp_path: Path) -> None:
    proc, log_file, out_dir = _run_backup_script(tmp_path, mode="missing_tables")
    assert proc.returncode != 0
    assert "missing required table" in proc.stderr
    calls = log_file.read_text(encoding="utf-8")
    assert "dropdb --if-exists" in calls
    assert list(out_dir.glob("codedna_backup_*.sql.gz")) == []


@pytest.mark.skipif(BASH_EXE is None, reason="Git Bash is not available")
def test_backup_script_existing_db_collision_refuses_to_drop(tmp_path: Path) -> None:
    proc, log_file, _ = _run_backup_script(tmp_path, mode="db_collision")
    assert proc.returncode != 0
    assert "already exists" in proc.stderr
    calls = log_file.read_text(encoding="utf-8")
    assert "createdb" not in calls
    assert "dropdb" not in calls


@pytest.mark.skipif(BASH_EXE is None, reason="Git Bash is not available")
def test_backup_script_compose_failure(tmp_path: Path) -> None:
    proc, _, out_dir = _run_backup_script(tmp_path, mode="compose_fail")
    assert proc.returncode != 0
    assert "backup command failed" in proc.stderr
    assert list(out_dir.glob("codedna_backup_*.sql.gz")) == []
