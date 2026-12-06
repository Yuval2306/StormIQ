"""Runtime configuration from environment variables (never hard-code secrets).
See backend/.env.example for the full list."""
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore",
                                      env_ignore_empty=True)  # KEY= (blank) means "not set"

    environment: str = "production"               # fail closed: local dev must set ENVIRONMENT=development
    # Access gate
    app_password: SecretStr | None = None          # shared password; unset = gate disabled (local dev only)
    session_secret: SecretStr = SecretStr("dev-only-change-me")
    session_ttl_hours: int = 12
    cors_origins: list[str] = ["http://localhost:3000"]
    # Data
    database_url: str | None = None                # Supabase Postgres (postgresql+psycopg://...)
    snapshot_path: Path = BACKEND_DIR / "data/snapshots/hubs_probe_2026-12-06.json"
    snapshot_as_of: str = "2026-12-06"
    storms_path: Path = BACKEND_DIR / "data/snapshots/storms_100km_2026-12-06.json"  # scripts/build_storm_history.py
    hubs_csv: Path = BACKEND_DIR / "data/hubs.csv"
    nws_user_agent: str = "StormIQ/0.1 (logistics weather risk)"
    # AI
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "low"
    agent_dev_model: bool = False                  # dev only: scripted stand-in when no API key (UI work)
    daily_token_cap: int = 2_000_000               # input+output tokens per UTC day, all users
    # Voice
    azure_speech_key: SecretStr | None = None
    azure_speech_region: str | None = None
    daily_tts_char_cap: int = 50_000
    # Email alerts
    resend_api_key: SecretStr | None = None
    alert_email_from: str | None = None
    alert_email_to: list[str] = []

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.environment != "development":
        missing = [n for n, v in (("APP_PASSWORD", s.app_password), ("DATABASE_URL", s.database_url)) if not v]
        if missing or s.session_secret.get_secret_value() == "dev-only-change-me":
            raise RuntimeError(f"Production config incomplete: {missing or ['SESSION_SECRET']}")
    return s
