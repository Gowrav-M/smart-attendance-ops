import ipaddress
import os
from pathlib import Path
from urllib.parse import urlparse

import pytest

from app.db.outbox import SQLiteOutbox
from app.services.ingestion_service import IngestionService
from app.services.rfid_simulator import MockRFIDReader

PROD_PROJECT_REF = "ncltsecnaxetotcjuddj"
PROD_SUBSTRINGS = ["ncltsecnaxetotcjuddj", "smart-attendance-platform"]


def _validate_test_url(var_name: str, url_str: str) -> None:
    """Strictly validates that any test URL is a valid local loopback address.
    Refuses execution if the URL targets production, remote hosts, deceptive hostnames,
    or non-local ports.
    """
    if not url_str:
        return

    lower_url = url_str.lower()
    for s in PROD_SUBSTRINGS:
        if s in lower_url:
            pytest.exit(
                f"EXECUTION REFUSED: {var_name} points to production ({PROD_PROJECT_REF}). "
                "Automated test suites must execute strictly against an isolated local Supabase instance. "
                "Production automated testing is strictly prohibited.",
                returncode=3,
            )

    try:
        parsed = urlparse(url_str)
    except ValueError as e:
        pytest.exit(
            f"EXECUTION REFUSED: {var_name} is not a valid URL: {e}",
            returncode=3,
        )

    if not parsed.scheme:
        pytest.exit(
            f"EXECUTION REFUSED: {var_name} missing scheme.",
            returncode=3,
        )

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        pytest.exit(
            f"EXECUTION REFUSED: {var_name} missing hostname.",
            returncode=3,
        )

    # Deceptive hostname rejection (e.g. localhost.attacker.com, evil-localhost.com)
    if "localhost" in hostname and hostname != "localhost":
        pytest.exit(
            f"EXECUTION REFUSED: {var_name} uses deceptive hostname '{hostname}'.",
            returncode=3,
        )

    # Validate loopback
    is_loopback = False
    if hostname == "localhost":
        is_loopback = True
    else:
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_loopback:
                is_loopback = True
        except ValueError:
            is_loopback = False

    if not is_loopback:
        pytest.exit(
            f"EXECUTION REFUSED: {var_name} hostname '{hostname}' is not a local loopback address (127.0.0.1, ::1, or localhost).",
            returncode=3,
        )

    # Port validation
    port = parsed.port
    if parsed.scheme in ("http", "https"):
        if port not in (54321, None):
            pytest.exit(
                f"EXECUTION REFUSED: {var_name} port {port} is not the expected local Supabase REST port (54321).",
                returncode=3,
            )
    elif parsed.scheme in ("postgresql", "postgres") and port not in (54322, 5432, None):
        pytest.exit(
            f"EXECUTION REFUSED: {var_name} port {port} is not an expected local PostgreSQL port (54322, 5432).",
            returncode=3,
        )


def pytest_sessionstart(session: pytest.Session) -> None:
    """Explicit production-target guard (Phase 5.2.2.4B Final Audit Integrity).
    Strictly refuses execution if test configuration targets the production Supabase instance
    or any non-loopback host.
    Loads isolated test configuration from .env.test.local if present.
    """
    env_local = Path(".env.test.local")
    if env_local.exists():
        with open(env_local, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

    for var in ("SUPABASE_URL", "SUPABASE_DB_URL", "DATABASE_URL", "POSTGRES_URL"):
        val = os.environ.get(var)
        if val:
            _validate_test_url(var, val)

    # Isolate automated pytest runs from any transient live STUDENT session written to .caller_session.json
    os.environ.setdefault("HERMES_CALLER_ROLE", "FACULTY")
    os.environ.setdefault("HERMES_CALLER_EMAIL", "demo-faculty@example.edu")


@pytest.fixture
def temp_db_path(tmp_path: Path) -> Path:
    """Yields a temporary path for isolated SQLite tests."""
    return tmp_path / "test_outbox.db"


@pytest.fixture
async def outbox(temp_db_path: Path):
    """Initializes a fresh SQLiteOutbox in WAL mode."""
    box = SQLiteOutbox(db_path=temp_db_path, synchronous="NORMAL")
    await box.initialize()
    return box


@pytest.fixture
def mock_rfid() -> MockRFIDReader:
    """Yields an initialized MockRFIDReader instance."""
    reader = MockRFIDReader(
        device_hardware_uuid="dev-sim-rfid-node-001", default_session_id="session-test-room-101"
    )
    return reader


@pytest.fixture
def ingestion_service() -> IngestionService:
    """Yields an IngestionService instance with default registrations."""
    return IngestionService()
