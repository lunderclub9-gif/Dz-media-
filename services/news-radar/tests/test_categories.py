from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "categories.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            cursor = connection.execute(
                "INSERT INTO sources(name, feed_url, language, category, created_at) VALUES (?, ?, ?, ?, ?)",
                ("Test source", "https://example.test/feed.xml", "ar", "general", utc_now()),
            )
            connection.execute(
                """
                INSERT INTO articles(source_id, canonical_url, title, summary, discovered_at, language, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (cursor.lastrowid, "https://example.test/story", "Test story", "Summary", utc_now(), "ar", "hash"),
            )
        yield test_client


def test_default_categories_are_seeded_in_arabic(client):
    response = client.get("/api/categories")
    assert response.status_code == 200
    assert len(response.json()) == 12
    politics = next(item for item in response.json() if item["slug"] == "politics")
    assert politics["name"] == "السياسة"
    assert politics["is_active"] is True


def test_custom_category_can_be_created_edited_and_deactivated(client):
    created = client.post(
        "/api/categories",
        json={"name": "الطاقة", "slug": "energy", "description": "الطاقة والمحروقات"},
    )
    assert created.status_code == 201
    category_id = created.json()["id"]

    updated = client.patch(
        f"/api/categories/{category_id}",
        json={"name": "الطاقة والمناجم", "is_active": False},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "الطاقة والمناجم"
    assert updated.json()["is_active"] is False
    assert all(item["id"] != category_id for item in client.get("/api/categories").json())
    assert any(item["id"] == category_id for item in client.get("/api/categories?include_inactive=true").json())


def test_category_slug_is_unique_and_validated(client):
    duplicate = client.post(
        "/api/categories",
        json={"name": "نسخة", "slug": "politics"},
    )
    invalid = client.post(
        "/api/categories",
        json={"name": "غير صالح", "slug": "Bad Slug"},
    )
    assert duplicate.status_code == 409
    assert invalid.status_code == 422


def test_article_can_be_assigned_and_filtered_by_editorial_category(client):
    categories = client.get("/api/categories").json()
    politics = next(item for item in categories if item["slug"] == "politics")

    assigned = client.patch(
        "/api/articles/1/category",
        json={"category_id": politics["id"]},
    )
    assert assigned.status_code == 200
    assert assigned.json()["category_name"] == "السياسة"

    articles = client.get("/api/articles?category=politics")
    assert articles.status_code == 200
    assert len(articles.json()) == 1
    assert articles.json()[0]["category_slug"] == "politics"


def test_article_category_can_be_cleared_and_invalid_ids_are_rejected(client):
    missing_category = client.patch("/api/articles/1/category", json={"category_id": 9999})
    missing_article = client.patch("/api/articles/9999/category", json={"category_id": None})
    cleared = client.patch("/api/articles/1/category", json={"category_id": None})

    assert missing_category.status_code == 404
    assert missing_article.status_code == 404
    assert cleared.status_code == 200
    assert cleared.json()["category_id"] is None


def test_article_category_patch_requires_category_id(client):
    assert client.patch("/api/articles/1/category", json={}).status_code == 422


def test_inactive_category_cannot_be_assigned(client):
    created = client.post(
        "/api/categories",
        json={"name": "مؤرشفة", "slug": "archived-topic"},
    )
    category_id = created.json()["id"]
    client.patch(f"/api/categories/{category_id}", json={"is_active": False})

    response = client.patch(
        "/api/articles/1/category",
        json={"category_id": category_id},
    )
    assert response.status_code == 404
