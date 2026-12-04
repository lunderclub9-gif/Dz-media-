from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from .ingestion import run_ingestion


logger = logging.getLogger(__name__)


async def ingestion_scheduler(database_path: Path | str, settings: Any) -> None:
    interval_seconds = settings.auto_ingest_interval_minutes * 60
    while True:
        try:
            result = await asyncio.to_thread(run_ingestion, database_path, settings)
            logger.info(
                "Scheduled ingestion finished: run_id=%s feeds_checked=%s articles_added=%s status=%s",
                result.get("run_id"),
                result.get("feeds_checked"),
                result.get("articles_added"),
                result.get("status"),
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Scheduled ingestion failed")
        await asyncio.sleep(interval_seconds)
