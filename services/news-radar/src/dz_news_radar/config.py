from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


# Load a local .env when present; real deployment secrets should be injected by the host.
load_dotenv(dotenv_path=Path.cwd() / '.env')


@dataclass(frozen=True)
class Settings:
    database_path: Path
    request_timeout: float
    max_entries_per_feed: int
    ai_enabled: bool = False
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    ai_free_tier_data_consent: bool = False
    ai_daily_limit: int = 20
    ai_timeout: float = 25.0
    session_ttl_hours: int = 12
    auth_required: bool = False
    auto_ingest_enabled: bool = False
    auto_ingest_interval_minutes: int = 60


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_settings() -> Settings:
    return Settings(
        database_path=Path(os.getenv("DZ_NEWS_RADAR_DB_PATH", "./data/dz_media.sqlite3")),
        request_timeout=max(3.0, float(os.getenv("DZ_NEWS_RADAR_REQUEST_TIMEOUT", "15"))),
        max_entries_per_feed=max(1, min(200, int(os.getenv("DZ_NEWS_RADAR_MAX_ENTRIES_PER_FEED", "50")))),
        ai_enabled=_env_bool("DZ_NEWS_RADAR_AI_ENABLED"),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model=os.getenv("DZ_NEWS_RADAR_GEMINI_MODEL", "gemini-3.8-flash").strip(),
        ai_free_tier_data_consent=_env_bool("DZ_NEWS_RADAR_AI_FREE_TIER_DATA_CONSENT"),
        ai_daily_limit=max(1, min(100, int(os.getenv("DZ_NEWS_RADAR_AI_DAILY_LIMIT", "20")))),
        ai_timeout=max(5.0, min(60.0, float(os.getenv("DZ_NEWS_RADAR_AI_TIMEOUT", "25")))),
        session_ttl_hours=max(1, min(72, int(os.getenv("DZ_NEWS_RADAR_SESSION_TTL_HOURS", "12")))),
        auth_required=_env_bool("DZ_NEWS_RADAR_AUTH_REQUIRED", True),
        auto_ingest_enabled=_env_bool("DZ_NEWS_RADAR_AUTO_INGEST_ENABLED"),
        auto_ingest_interval_minutes=max(15, min(1440, int(os.getenv("DZ_NEWS_RADAR_AUTO_INGEST_INTERVAL_MINUTES", "60")))),
    )
