from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "backups.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            source_id = connection.execute(
                "INSERT INTO sources(name, feed_url, language, category, created_at) VALUES (?, ?, ?, ?, ?)",
                ("Backup source", "https://backup.test/feed.xml", "ar", "general", utc_now()),
            ).lastrowid
            connection.execute(
                """
                INSERT INTO articles(source_id, canonical_url, title, discovered_at, language, content_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (source_id, "https://backup.test/story", "Before backup", utc_now(), "ar", "backup-hash"),
            )
        yield test_client, db


def test_create_backup_restore_and_automatic_safety_backup(client):
    test_client, db = client
    created = test_client.post("/api/backups")
    assert created.status_code == 201
    filename = created.json()["filename"]
    backup_path = db.parent / "backups" / filename
    assert backup_path.is_file()

    with connect(db) as connection:
        connection.execute("UPDATE articles SET title = 'Changed after backup' WHERE id = 1")

    restored = test_client.post(
        f"/api/backups/{filename}/restore",
        json={"confirmation": "RESTORE"},
    )
    assert restored.status_code == 200
    assert restored.json()["safety_backup"]
    with connect(db) as connection:
        title = connection.execute("SELECT title FROM articles WHERE id = 1").fetchone()["title"]
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]

    assert title == "Before backup"
    assert integrity == "ok"
    assert len(test_client.get("/api/backups").json()) == 2


def test_restore_requires_exact_confirmation_and_safe_backup_name(client):
    test_client, _ = client
    created = test_client.post("/api/backups").json()
    filename = created["filename"]

    wrong_confirmation = test_client.post(
        f"/api/backups/{filename}/restore",
        json={"confirmation": "yes"},
    )
    traversal = test_client.post(
        "/api/backups/..%2F..%2Fsecrets.sqlite3/restore",
        json={"confirmation": "RESTORE"},
    )
    assert wrong_confirmation.status_code == 422
    assert traversal.status_code == 404


def test_corrupt_backup_is_rejected_and_current_database_is_preserved(client):
    test_client, db = client
    directory = db.parent / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    corrupt = directory / "dz-media-20261204-120000-deadbeef.sqlite3"
    corrupt.write_bytes(b"not a sqlite database")

    response = test_client.post(
        f"/api/backups/{corrupt.name}/restore",
        json={"confirmation": "RESTORE"},
    )
    with connect(db) as connection:
        title = connection.execute("SELECT title FROM articles WHERE id = 1").fetchone()["title"]

    assert response.status_code == 422
    assert title == "Before backup"
