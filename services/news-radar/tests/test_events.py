from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "events.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            sources = []
            for index in range(2):
                cursor = connection.execute(
                    "INSERT INTO sources(name, feed_url, language, category, created_at) VALUES (?, ?, ?, ?, ?)",
                    (f"Source {index + 1}", f"https://source{index + 1}.test/feed.xml", "ar", "general", utc_now()),
                )
                sources.append(cursor.lastrowid)
            for index, source_id in enumerate([sources[0], sources[0], sources[1]], start=1):
                connection.execute(
                    """
                    INSERT INTO articles(source_id, canonical_url, title, discovered_at, language, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (source_id, f"https://source.test/story-{index}", f"Story {index}", utc_now(), "ar", f"hash-{index}"),
                )
        yield test_client


def test_event_can_be_created_and_listed(client):
    created = client.post("/api/events", json={"title": "تطورات مشروع وطني", "summary": "ملخص أولي"})
    assert created.status_code == 201
    assert created.json()["status"] == "open"
    assert created.json()["article_count"] == 0

    listed = client.get("/api/events?q=مشروع&status=open")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.headers["X-Total-Count"] == "1"


def test_event_links_articles_and_counts_only_editorially_independent_sources(client):
    event = client.post("/api/events", json={"title": "حدث تجريبي وطني"}).json()
    event_id = event["id"]

    first = client.post(
        f"/api/events/{event_id}/articles",
        json={"article_id": 1, "relation_type": "independent", "match_reason": "تغطية مستقلة"},
    )
    second_same_source = client.post(
        f"/api/events/{event_id}/articles",
        json={"article_id": 2, "relation_type": "independent"},
    )
    syndicated = client.post(
        f"/api/events/{event_id}/articles",
        json={"article_id": 3, "relation_type": "syndicated"},
    )

    assert first.status_code == 201
    assert second_same_source.status_code == 201
    assert syndicated.status_code == 201
    detail = client.get(f"/api/events/{event_id}").json()
    assert detail["article_count"] == 3
    assert detail["independent_source_count"] == 1
    assert len(detail["articles"]) == 3
    assert detail["articles"][0]["source_name"] in {"Source 1", "Source 2"}


def test_event_rejects_duplicate_and_missing_article_links(client):
    event = client.post("/api/events", json={"title": "حدث آخر مهم"}).json()
    event_id = event["id"]

    client.post(f"/api/events/{event_id}/articles", json={"article_id": 1})
    duplicate = client.post(f"/api/events/{event_id}/articles", json={"article_id": 1})
    missing_article = client.post(f"/api/events/{event_id}/articles", json={"article_id": 999})

    assert duplicate.status_code == 409
    assert missing_article.status_code == 404


def test_event_can_be_updated_and_article_link_removed(client):
    event = client.post("/api/events", json={"title": "عنوان حدث قابل للتحديث"}).json()
    event_id = event["id"]
    client.post(f"/api/events/{event_id}/articles", json={"article_id": 1, "relation_type": "independent"})

    updated = client.patch(
        f"/api/events/{event_id}",
        json={"title": "عنوان جديد للحدث", "status": "monitoring"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "عنوان جديد للحدث"
    assert updated.json()["status"] == "monitoring"

    removed = client.delete(f"/api/events/{event_id}/articles/1")
    detail = client.get(f"/api/events/{event_id}").json()
    assert removed.status_code == 204
    assert detail["article_count"] == 0
    assert detail["independent_source_count"] == 0


def test_event_not_found_and_invalid_status_are_handled(client):
    assert client.get("/api/events/999").status_code == 404
    assert client.patch("/api/events/999", json={"status": "unknown"}).status_code == 422
