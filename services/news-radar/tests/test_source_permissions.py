from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.ingestion import run_ingestion
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "permissions.sqlite3"
    settings = Settings(database_path=db, request_timeout=5, max_entries_per_feed=10)
    monkeypatch.setattr(main, "settings", settings)
    with TestClient(main.app) as test_client:
        yield test_client, db, settings


def test_source_defaults_to_unverified_and_cannot_be_ingested(client, monkeypatch):
    _, db, settings = client
    import dz_news_radar.ingestion as ingestion

    calls = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            calls.append(url)
            raise AssertionError("Unverified source must not be fetched")

    monkeypatch.setattr(ingestion.httpx, "Client", FakeClient)
    from dz_news_radar.database import initialize_database
    initialize_database(db)
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO sources(name, feed_url, language, category, created_at) VALUES (?, ?, ?, ?, ?)",
            ("Unverified", "https://unverified.test/feed.xml", "ar", "general", utc_now()),
        )

    result = run_ingestion(db, settings)
    assert result["feeds_checked"] == 0
    assert result["articles_added"] == 0
    assert calls == []


def test_source_permission_basis_is_required_and_history_is_audited(client):
    test_client, db, _ = client
    invalid = test_client.post(
        "/api/sources",
        json={
            "name": "Unverified source",
            "feed_url": "https://permission.test/feed.xml",
            "reuse_policy": "summary_only",
        },
    )
    assert invalid.status_code == 422

    created = test_client.post(
        "/api/sources",
        json={
            "name": "Permission source",
            "feed_url": "https://permission.test/feed.xml",
            "reuse_policy": "summary_only",
            "terms_url": "https://permission.test/terms",
            "permission_note": "Terms reviewed; short summaries allowed.",
        },
    )
    assert created.status_code == 201
    source = created.json()
    assert source["reuse_policy"] == "summary_only"
    assert source["permission_verified_at"]

    with connect(db) as connection:
        connection.execute(
            """
            INSERT INTO articles(source_id, canonical_url, title, summary, discovered_at, language, content_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (source["id"], "https://permission.test/story", "Test story", "RSS excerpt to be cleared", utc_now(), "ar", "permission-hash"),
        )
    history = test_client.get(f"/api/sources/{source['id']}/permission-history").json()
    assert len(history) == 1
    assert history[0]["previous_policy"] is None
    assert history[0]["new_policy"] == "summary_only"

    downgraded = test_client.patch(
        f"/api/sources/{source['id']}",
        json={
            "reuse_policy": "unknown",
            "terms_url": None,
            "permission_note": None,
        },
    )
    assert downgraded.status_code == 200
    assert downgraded.json()["reuse_policy"] == "unknown"
    assert downgraded.json()["permission_verified_at"] is None
    with connect(db) as connection:
        summary = connection.execute(
            "SELECT summary FROM articles WHERE canonical_url = ?",
            ("https://permission.test/story",),
        ).fetchone()["summary"]
    assert summary is None
    assert len(test_client.get(f"/api/sources/{source['id']}/permission-history").json()) == 2


def test_source_cannot_be_promoted_without_existing_permission_basis(client):
    test_client, _, _ = client
    created = test_client.post(
        "/api/sources",
        json={"name": "Pending source", "feed_url": "https://pending.test/feed.xml"},
    )
    source_id = created.json()["id"]

    invalid = test_client.patch(
        f"/api/sources/{source_id}",
        json={"reuse_policy": "link_only"},
    )
    assert invalid.status_code == 422
    null_policy = test_client.patch(f"/api/sources/{source_id}", json={"reuse_policy": None})
    assert null_policy.status_code == 422
    assert test_client.get("/api/sources").json()[0]["reuse_policy"] == "unknown"


def test_ingestion_fetches_only_sources_with_explicit_reuse_policy(client, monkeypatch):
    test_client, db, settings = client
    import dz_news_radar.ingestion as ingestion

    unknown = test_client.post(
        "/api/sources",
        json={"name": "Unknown source", "feed_url": "https://unknown.test/feed.xml"},
    ).json()
    approved = test_client.post(
        "/api/sources",
        json={
            "name": "Approved source",
            "feed_url": "https://approved.test/feed.xml",
            "reuse_policy": "link_only",
            "terms_url": "https://approved.test/terms",
            "permission_note": "Publisher terms permit RSS metadata retrieval.",
        },
    ).json()
    fetched = []

    class FakeResponse:
        content = b"<rss version='2.0'><channel><title>Empty</title></channel></rss>"

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            fetched.append(url)
            return FakeResponse()

    monkeypatch.setattr(ingestion.httpx, "Client", FakeClient)
    result = run_ingestion(db, settings)

    assert result["feeds_checked"] == 1
    assert fetched == [approved["feed_url"]]
    assert unknown["feed_url"] not in fetched


def test_link_only_source_does_not_store_rss_description(client, monkeypatch):
    _, db, settings = client
    import dz_news_radar.ingestion as ingestion

    class FakeResponse:
        content = b"""<rss version="2.0"><channel><title>Feed</title><item><title>Link only headline</title><link>https://link-only.test/story</link><description>Do not store this summary</description></item></channel></rss>"""

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            return FakeResponse()

    monkeypatch.setattr(ingestion.httpx, "Client", FakeClient)
    from dz_news_radar.database import initialize_database
    initialize_database(db)
    with connect(db) as connection:
        connection.execute(
            """
            INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note)
            VALUES (?, ?, ?, ?, ?, 'link_only', ?, ?)
            """,
            ("Link only", "https://link-only.test/feed.xml", "ar", "general", utc_now(),
             "https://link-only.test/terms", "Publisher permits link-only metadata."),
        )
    run_ingestion(db, settings)
    with connect(db) as connection:
        article = connection.execute("SELECT summary FROM articles WHERE title = ?", ("Link only headline",)).fetchone()
    assert article["summary"] is None


def test_unverified_source_cannot_be_linked_to_editorial_draft(client):
    test_client, db, _ = client
    source = test_client.post(
        "/api/sources",
        json={"name": "Unknown citation", "feed_url": "https://unknown-citation.test/feed.xml"},
    ).json()
    with connect(db) as connection:
        article_id = connection.execute(
            """
            INSERT INTO articles(source_id, canonical_url, title, discovered_at, language, content_hash)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (source["id"], "https://unknown-citation.test/story", "Unknown citation title", utc_now(), "ar", "unknown-citation-hash"),
        ).lastrowid
    draft = test_client.post(
        "/api/drafts",
        json={"title": "مسودة اختبار", "body": "هذه مسودة طويلة بما يكفي لاختبار بوابة المصدر قبل المراجعة."},
    ).json()
    response = test_client.post(
        f"/api/drafts/{draft['id']}/sources",
        json={"article_id": article_id, "usage_note": "مصدر غير متحقق"},
    )
    assert response.status_code == 403
