from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.event_suggestions import suggest_event_clusters
from dz_news_radar.normalization import utc_now


def article(article_id, source_id, title, published_at):
    return {
        "id": article_id,
        "source_id": source_id,
        "source_name": f"Source {source_id}",
        "title": title,
        "published_at": published_at,
        "discovered_at": published_at,
        "canonical_url": f"https://source-{source_id}.test/{article_id}",
    }


def test_title_similarity_clusters_arabic_titles_across_distinct_sources():
    now = datetime.now(UTC).isoformat()
    rows = [
        article(1, 1, "الجزائر تطلق مشروع جديد للسكك الحديدية", now),
        article(2, 2, "مشروع السكك الحديدية الجديد في الجزائر", now),
        article(3, 3, "نتائج مباراة كرة القدم اليوم", now),
    ]
    suggestions = suggest_event_clusters(rows)
    assert len(suggestions) == 1
    assert suggestions[0]["article_ids"] == [1, 2]
    assert suggestions[0]["source_count"] == 2
    assert suggestions[0]["score"] >= 0.35


def test_similarity_requires_multiple_sources_and_respects_time_window():
    now = datetime.now(UTC)
    rows = [
        article(1, 1, "الجزائر تطلق مشروع جديد للسكك الحديدية", now.isoformat()),
        article(2, 1, "مشروع السكك الحديدية الجديد في الجزائر", now.isoformat()),
        article(3, 2, "مشروع السكك الحديدية الجديد في الجزائر", (now - timedelta(days=8)).isoformat()),
    ]
    assert suggest_event_clusters(rows, window_hours=72) == []


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "event-suggestions.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            source_ids = []
            for name, url in [
                ("Source one", "https://source-one.test/feed.xml"),
                ("Source two", "https://source-two.test/feed.xml"),
                ("Unknown source", "https://source-unknown.test/feed.xml"),
            ]:
                source_ids.append(connection.execute(
                    """
                    INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note)
                    VALUES (?, ?, 'ar', 'general', ?, ?, ?, ?)
                    """,
                    (
                        name, url, utc_now(),
                        "unknown" if name == "Unknown source" else "link_only",
                        None if name == "Unknown source" else url.replace("/feed.xml", "/terms"),
                        None if name == "Unknown source" else "Publisher terms allow link-only metadata.",
                    ),
                ).lastrowid)
            titles = [
                (source_ids[0], "الجزائر تطلق مشروع جديد للسكك الحديدية"),
                (source_ids[1], "مشروع السكك الحديدية الجديد في الجزائر"),
                (source_ids[2], "مشروع السكك الحديدية الجديد في الجزائر"),
            ]
            for index, (source_id, title) in enumerate(titles, start=1):
                connection.execute(
                    """
                    INSERT INTO articles(source_id, canonical_url, title, discovered_at, published_at, language, content_hash)
                    VALUES (?, ?, ?, ?, ?, 'ar', ?)
                    """,
                    (source_id, f"https://article.test/{index}", title, utc_now(), utc_now(), f"event-hash-{index}"),
                )
        yield test_client, db


def test_api_suggests_only_unassigned_verified_articles_and_accepts_manually(client):
    test_client, db = client
    suggestions = test_client.get("/api/events/suggestions").json()
    assert len(suggestions) == 1
    assert suggestions[0]["article_ids"] == [1, 2]
    assert suggestions[0]["source_count"] == 2

    accepted = test_client.post(
        "/api/events/accept-suggestion",
        json={"title": "مشروع السكك الحديدية في الجزائر", "article_ids": [1, 2]},
    )
    assert accepted.status_code == 201
    event = accepted.json()
    assert event["article_count"] == 2
    assert event["independent_source_count"] == 0
    assert all(article["relation_type"] == "context" for article in event["articles"])
    assert test_client.get("/api/events/suggestions").json() == []


def test_accept_suggestion_rejects_unknown_and_already_assigned_articles(client):
    test_client, _ = client
    unknown = test_client.post(
        "/api/events/accept-suggestion",
        json={"title": "عنوان حدث تجريبي", "article_ids": [1, 3]},
    )
    assert unknown.status_code == 403

    accepted = test_client.post(
        "/api/events/accept-suggestion",
        json={"title": "مشروع السكك الحديدية في الجزائر", "article_ids": [1, 2]},
    )
    assert accepted.status_code == 201
    duplicate = test_client.post(
        "/api/events/accept-suggestion",
        json={"title": "حدث آخر للسكك الحديدية", "article_ids": [1, 2]},
    )
    assert duplicate.status_code == 409
