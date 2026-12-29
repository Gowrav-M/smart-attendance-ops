"""Negative and boundary tests for the production-target loopback guard in tests/conftest.py.

Verifies that the test harness strictly rejects any attempt to target production,
remote networks, deceptive hostnames, or invalid ports by asserting on exit code 3.
"""

import os
import subprocess
import sys


def _run_pytest_with_env(env_overrides: dict) -> subprocess.CompletedProcess:
    """Executes pytest in a clean child process with the specified environment overrides."""
    env = os.environ.copy()
    # Remove existing .env.test.local defaults to avoid shadowing test cases
    env.pop("SUPABASE_URL", None)
    env.pop("SUPABASE_DB_URL", None)
    env.pop("DATABASE_URL", None)
    env.pop("POSTGRES_URL", None)
    env.update(env_overrides)

    # Run a lightweight test file
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "tests/test_crypto_token.py",
        "-q",
        "--tb=no",
    ]
    return subprocess.run(
        cmd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_guard_rejects_production_supabase_url():
    """Verify that targeting production Supabase REST URL halts with exit code 3."""
    res = _run_pytest_with_env({"SUPABASE_URL": "https://ncltsecnaxetotcjuddj.supabase.co"})
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)
    assert "points to production" in (res.stdout + res.stderr)


def test_guard_rejects_production_db_url():
    """Verify that targeting production database URL halts with exit code 3."""
    res = _run_pytest_with_env({
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_DB_URL": "postgresql://postgres:secret@db.ncltsecnaxetotcjuddj.supabase.co:5432/postgres",
    })
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)
    assert "points to production" in (res.stdout + res.stderr)


def test_guard_rejects_production_project_name():
    """Verify that targeting URLs containing the production project name halts with exit code 3."""
    res = _run_pytest_with_env({"SUPABASE_URL": "https://smart-attendance-platform.supabase.co"})
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)


def test_guard_rejects_remote_database_with_local_rest():
    """Verify that a remote DB URL with a local REST URL halts with exit code 3."""
    res = _run_pytest_with_env({
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_DB_URL": "postgresql://postgres:postgres@remote-db.cloud.invalid:54322/postgres",
    })
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)
    assert "is not a local loopback address" in (res.stdout + res.stderr)


def test_guard_rejects_deceptive_hostname():
    """Verify that deceptive hostnames like localhost.attacker.com halt with exit code 3."""
    res = _run_pytest_with_env({"SUPABASE_URL": "http://localhost.attacker.com:54321"})
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)
    assert "deceptive hostname" in (res.stdout + res.stderr)


def test_guard_rejects_remote_ip_address():
    """Verify that non-loopback IP addresses (e.g. 192.168.1.100) halt with exit code 3."""
    res = _run_pytest_with_env({"SUPABASE_URL": "http://192.168.1.100:54321"})
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)
    assert "is not a local loopback address" in (res.stdout + res.stderr)


def test_guard_rejects_wrong_rest_port():
    """Verify that targeting an unexpected port halts with exit code 3."""
    res = _run_pytest_with_env({"SUPABASE_URL": "http://127.0.0.1:8080"})
    assert res.returncode == 3
    assert "EXECUTION REFUSED" in (res.stdout + res.stderr)
    assert "not the expected local Supabase REST port" in (res.stdout + res.stderr)


def test_guard_allows_valid_local_loopback():
    """Verify that authentic local loopback configuration succeeds with exit code 0."""
    res = _run_pytest_with_env({
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_DB_URL": "postgresql://postgres:postgres@127.0.0.1:54322/postgres",
    })
    assert res.returncode == 0
