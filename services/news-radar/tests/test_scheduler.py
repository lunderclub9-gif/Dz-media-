from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.scheduler import ingestion_scheduler


def test_scheduler_loop_runs_once_then_waits_for_configured_interval(monkeypatch, tmp_path):
    calls = []

    def fake_run(database_path, settings):
        calls.append((database_path, settings.auto_ingest_interval_minutes))
        return {"run_id": 1, "feeds_checked": 0, "articles_added": 0, "status": "completed"}

    async def fake_to_thread(function, *args):
        return function(*args)

    async def fake_sleep(seconds):
        assert seconds == 30 * 60
        raise asyncio.CancelledError

    import dz_news_radar.scheduler as scheduler
    monkeypatch.setattr(scheduler, "run_ingestion", fake_run)
    monkeypatch.setattr(scheduler.asyncio, "to_thread", fake_to_thread)
    monkeypatch.setattr(scheduler.asyncio, "sleep", fake_sleep)
    settings = Settings(
        database_path=tmp_path / "scheduler.sqlite3",
        request_timeout=5,
        max_entries_per_feed=10,
        auto_ingest_enabled=True,
        auto_ingest_interval_minutes=30,
    )

    try:
        asyncio.run(ingestion_scheduler(settings.database_path, settings))
    except asyncio.CancelledError:
        pass

    assert calls == [(settings.database_path, 30)]


def test_scheduler_status_reports_disabled_and_enabled_modes(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "scheduler-status.sqlite3"
    disabled = Settings(database_path=db, request_timeout=5, max_entries_per_feed=10)
    monkeypatch.setattr(main, "settings", disabled)
    with TestClient(main.app) as client:
        status = client.get("/api/scheduler/status").json()
    assert status["enabled"] is False
    assert status["eligible_sources"] == 0

    async def idle_scheduler(*args):
        await asyncio.Event().wait()

    enabled = Settings(
        database_path=db,
        request_timeout=5,
        max_entries_per_feed=10,
        auto_ingest_enabled=True,
        auto_ingest_interval_minutes=45,
    )
    monkeypatch.setattr(main, "settings", enabled)
    monkeypatch.setattr(main, "ingestion_scheduler", idle_scheduler)
    with TestClient(main.app) as client:
        status = client.get("/api/scheduler/status").json()
    assert status["enabled"] is True
    assert status["interval_minutes"] == 45
