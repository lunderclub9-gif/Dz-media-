from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "publishing.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            source = connection.execute(
                "INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note) VALUES (?, ?, ?, ?, ?, 'link_only', 'https://source.test/terms', 'Test fixture allows link-only attribution')",
                ("Publisher source", "https://publisher.test/feed.xml", "ar", "general", utc_now()),
            ).lastrowid
            connection.execute(
                """
                INSERT INTO articles(source_id, canonical_url, title, discovered_at, language, content_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (source, "https://publisher.test/source-story", "Source headline", utc_now(), "ar", "pub-hash"),
            )
        yield test_client


def approved_draft(client):
    draft = client.post(
        "/api/drafts",
        json={
            "title": "عنوان مقال منشور تجريبي",
            "body": "هذا نص أصلي مكتوب تحريرياً ويحتوي على تفاصيل كافية للاختبار والنشر.",
            "content_type": "news",
            "language": "ar",
        },
    ).json()
    draft_id = draft["id"]
    client.post(f"/api/drafts/{draft_id}/sources", json={"article_id": 1, "usage_note": "مرجع أساسي"})
    client.post(f"/api/drafts/{draft_id}/submit")
    reviewed = client.post(
        f"/api/drafts/{draft_id}/review",
        json={"decision": "approved", "reviewer_name": "مراجع"},
    )
    assert reviewed.status_code == 200
    return draft_id


def test_only_approved_drafts_can_be_published(client):
    draft = client.post(
        "/api/drafts",
        json={"title": "مسودة غير معتمدة", "body": "هذه مسودة طويلة بما يكفي لاختبار عدم النشر قبل المراجعة."},
    ).json()
    denied = client.post(
        "/api/publications",
        json={"draft_id": draft["id"], "slug": "unapproved-draft"},
    )
    assert denied.status_code == 409


def test_publish_exposes_original_copy_and_source_attribution(client):
    draft_id = approved_draft(client)
    published = client.post(
        "/api/publications",
        json={"draft_id": draft_id, "slug": "national-story-test", "excerpt": "مقتطف تحريري قصير."},
    )
    assert published.status_code == 201
    post = published.json()
    assert post["status"] == "published"
    assert post["title"] == "عنوان مقال منشور تجريبي"

    listing = client.get("/api/public/articles")
    detail = client.get("/api/public/articles/national-story-test")
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert detail.status_code == 200
    assert detail.json()["body"].startswith("هذا نص أصلي")
    assert detail.json()["sources"][0]["source_name"] == "Publisher source"
    assert client.get("/news/national-story-test").status_code == 200


def test_slug_and_draft_are_unique_and_validated(client):
    draft_id = approved_draft(client)
    first = client.post("/api/publications", json={"draft_id": draft_id, "slug": "unique-slug"})
    duplicate_draft = client.post("/api/publications", json={"draft_id": draft_id, "slug": "another-slug"})
    invalid_slug = client.post("/api/publications", json={"draft_id": draft_id, "slug": "Bad Slug"})

    assert first.status_code == 201
    assert duplicate_draft.status_code == 409
    assert invalid_slug.status_code == 422


def test_unpublish_hides_post_and_republish_restores_it_with_audit_log(client):
    draft_id = approved_draft(client)
    post = client.post("/api/publications", json={"draft_id": draft_id, "slug": "reversible-post"}).json()
    post_id = post["id"]

    hidden = client.post(f"/api/publications/{post_id}/unpublish")
    assert hidden.status_code == 200
    assert hidden.json()["status"] == "unpublished"
    assert client.get("/api/public/articles/reversible-post").status_code == 404
    assert client.get("/news/reversible-post").status_code == 404

    restored = client.post(f"/api/publications/{post_id}/republish")
    assert restored.status_code == 200
    assert restored.json()["status"] == "published"
    actions = [row["action"] for row in client.get(f"/api/publications/{post_id}/logs").json()]
    assert actions == ["republished", "unpublished", "published"]


def test_publication_list_can_filter_and_public_site_is_served(client):
    draft_id = approved_draft(client)
    client.post("/api/publications", json={"draft_id": draft_id, "slug": "listed-post"})

    assert client.get("/api/publications?status=published").status_code == 200
    assert len(client.get("/api/publications?status=published").json()) == 1
    assert client.get("/api/publications?status=unpublished").json() == []
    assert client.get("/site").status_code == 200
    assert client.get("/site-assets/site.js").status_code == 200
    assert client.get("/site-assets/article.js").status_code == 200
    assert client.get("/site-assets/styles.css").status_code == 200


def test_publication_is_blocked_if_a_linked_source_becomes_unverified(client):
    draft_id = approved_draft(client)
    downgraded = client.patch(
        "/api/sources/1",
        json={"reuse_policy": "unknown", "terms_url": None, "permission_note": None},
    )
    assert downgraded.status_code == 200
    response = client.post(
        "/api/publications",
        json={"draft_id": draft_id, "slug": "source-permission-revoked"},
    )
    assert response.status_code == 409



def test_public_archive_search_and_type_filter(client):
    draft_id = approved_draft(client)
    client.post("/api/publications", json={"draft_id": draft_id, "slug": "archive-search-post", "excerpt": "مقتطف عن الاقتصاد الوطني."})

    searched = client.get("/api/public/articles?q=الاقتصاد")
    typed = client.get("/api/public/articles?content_type=analysis")
    paged = client.get("/api/public/articles?limit=1&offset=1")

    assert searched.status_code == 200
    assert [post["slug"] for post in searched.json()] == ["archive-search-post"]
    assert searched.headers["X-Total-Count"] == "1"
    assert typed.json() == []
    assert typed.headers["X-Total-Count"] == "0"
    assert paged.status_code == 200
    assert paged.json() == []


def test_public_rss_sitemap_and_robots_exclude_unpublished_posts(client):
    draft_id = approved_draft(client)
    post = client.post("/api/publications", json={"draft_id": draft_id, "slug": "public-feed-post"}).json()
    hidden = client.post(f"/api/publications/{post['id']}/unpublish")
    assert hidden.status_code == 200

    draft_id = approved_draft(client)
    client.post("/api/publications", json={"draft_id": draft_id, "slug": "public-visible-post"})

    rss = client.get("/feed.xml")
    sitemap = client.get("/sitemap.xml")
    robots = client.get("/robots.txt")

    assert rss.status_code == 200
    assert rss.headers["content-type"].startswith("application/rss+xml")
    assert "public-visible-post" in rss.text
    assert "public-feed-post" not in rss.text
    assert sitemap.status_code == 200
    assert "http://testserver/news/public-visible-post" in sitemap.text
    assert "http://testserver/editorial-policy" in sitemap.text
    assert "public-feed-post" not in sitemap.text
    assert robots.status_code == 200
    assert "Disallow: /dashboard" in robots.text
    assert "Sitemap: http://testserver/sitemap.xml" in robots.text
