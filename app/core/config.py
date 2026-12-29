from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    # Edge SQLite Configuration
    EDGE_SQLITE_PATH: str = "./data/edge_outbox.db"
    EDGE_SQLITE_SYNCHRONOUS: str = "NORMAL"  # OFF, NORMAL, FULL, EXTRA
    EDGE_OUTBOX_BATCH_SIZE: int = 50
    EDGE_SYNC_INTERVAL_SECONDS: float = 5.0
    EDGE_SYNC_MAX_RETRIES: int = 5
    EDGE_RETENTION_DAYS: int = 30

    # Backend / Ingestion
    BACKEND_API_BASE_URL: str = "http://localhost:8000"
    SERVER_HMAC_MASTER_KEY: str = "development-master-key-change-in-production-32bytes"

    # Known Simulation Device Hardware IDs
    MOCK_GATEWAY_DEVICE_UUID: str = "dev-sim-laptop-gateway-001"
    MOCK_RFID_DEVICE_UUID: str = "dev-sim-rfid-node-001"

    # Cloud Supabase & Edge Secret Configuration
    NEXT_PUBLIC_SUPABASE_URL: str = ""
    NEXT_PUBLIC_SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    EDGE_DEVICE_SECRET: str = ""
    HERMES_PAIRING_TOKEN: str = ""

    @property
    def sqlite_db_path(self) -> Path:
        path = Path(self.EDGE_SQLITE_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
