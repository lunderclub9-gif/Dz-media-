from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "api.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            sources = [
                ("Arabic Politics", "https://example.test/politics.xml", "ar", "politics"),
                ("French Economy", "https://example.test/economy.xml", "fr", "economy"),
            ]
            source_ids = []
            for name, url, language, category in sources:
                cursor = connection.execute(
                    """INSERT INTO sources(name, feed_url, language, category, created_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (name, url, language, category, utc_now()),
                )
                source_ids.append(cursor.lastrowid)

            articles = [
                (source_ids[0], "https://example.test/a", "Alpha politics", "first", "2026-12-01T08:00:00+00:00", "ar"),
                (source_ids[1], "https://example.test/b", "Beta economy", "second", "2026-12-02T08:00:00+00:00", "fr"),
                (source_ids[0], "https://example.test/c", "Gamma politics", "third", "2026-12-03T08:00:00+00:00", "ar"),
            ]
            for source_id, url, title, summary, published, language in articles:
                connection.execute(
                    """INSERT INTO articles(source_id, canonical_url, title, summary,
                       published_at, discovered_at, language, content_hash)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (source_id, url, title, summary, published, published, language, title),
                )
        yield test_client


def test_articles_pagination_returns_total_and_stable_pages(client):
    first = client.get("/api/articles?limit=2&offset=0")
    second = client.get("/api/articles?limit=2&offset=2")

    assert first.status_code == 200
    assert [item["title"] for item in first.json()] == ["Gamma politics", "Beta economy"]
    assert [item["title"] for item in second.json()] == ["Alpha politics"]
    assert first.headers["X-Total-Count"] == "3"
    assert first.headers["X-Page-Limit"] == "2"
    assert second.headers["X-Page-Offset"] == "2"


def test_articles_can_filter_by_category_language_and_date_range(client):
    response = client.get(
        "/api/articles?category=politics&language=ar&date_from=2026-12-02&date_to=2026-12-03"
    )

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["Gamma politics"]
    assert response.headers["X-Total-Count"] == "1"


def test_articles_can_filter_by_source_and_search_text(client):
    response = client.get("/api/articles?source_id=1&q=Alpha")

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["Alpha politics"]


def test_articles_support_oldest_and_title_sorting(client):
    oldest = client.get("/api/articles?sort=oldest")
    title = client.get("/api/articles?sort=title")

    assert [item["title"] for item in oldest.json()] == [
        "Alpha politics",
        "Beta economy",
        "Gamma politics",
    ]
    assert [item["title"] for item in title.json()] == [
        "Alpha politics",
        "Beta economy",
        "Gamma politics",
    ]


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=201",
        "offset=-1",
        "sort=untrusted_sql",
        "date_from=2026-12-04&date_to=2026-12-01",
    ],
)
def test_articles_reject_invalid_pagination_and_filter_values(client, query):
    response = client.get(f"/api/articles?{query}")
    assert response.status_code == 422


def test_feed_check_endpoint_records_metadata_without_articles(client, monkeypatch):
    import dz_news_radar.main as main

    result = {
        "checked_at": "2026-12-04T12:00:00+00:00",
        "url": "https://tsa-algerie.com/feed/",
        "final_url": "https://tsa-algerie.com/feed/",
        "status_code": 200,
        "content_type": "application/rss+xml",
        "feed_type": "rss",
        "title": "TSA",
        "feed_link": "https://tsa-algerie.com/",
        "item_count": 7,
        "latest_published_at": "2026-12-04T10:00:00+00:00",
        "ok": True,
        "reason": None,
    }
    monkeypatch.setattr(main, "check_feed", lambda url, timeout: result)

    checked = client.post("/api/sources/check", json={"url": result["url"]})
    history = client.get("/api/feed-checks")

    assert checked.status_code == 200
    assert checked.json()["item_count"] == 7
    assert history.status_code == 200
    assert history.json()[0]["ok"] is True
    assert history.json()[0]["title"] == "TSA"
    assert len(client.get("/api/articles").json()) == 3  # The checker must not add any article rows.


def test_feed_check_history_limit_is_validated(client):
    assert client.get("/api/feed-checks?limit=0").status_code == 422
