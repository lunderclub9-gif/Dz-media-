from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


# Load a local .env when present; real deployment secrets should be injected by the host.
load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_path: Path
    request_timeout: float
    max_entries_per_feed: int


def get_settings() -> Settings:
    return Settings(
        database_path=Path(os.getenv("DZ_NEWS_RADAR_DB_PATH", "./data/dz_media.sqlite3")),
        request_timeout=max(3.0, float(os.getenv("DZ_NEWS_RADAR_REQUEST_TIMEOUT", "15"))),
        max_entries_per_feed=max(1, min(200, int(os.getenv("DZ_NEWS_RADAR_MAX_ENTRIES_PER_FEED", "50")))),
    )
