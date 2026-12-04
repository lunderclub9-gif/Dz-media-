from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "editorial.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=db, request_timeout=5, max_entries_per_feed=10),
    )
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            cursor = connection.execute(
                "INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note) VALUES (?, ?, ?, ?, ?, 'link_only', 'https://source.test/terms', 'Test fixture allows link-only attribution')",
                ("Editorial source", "https://editorial.test/feed.xml", "ar", "general", utc_now()),
            )
            connection.execute(
                """
                INSERT INTO articles(source_id, canonical_url, title, summary, discovered_at, language, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (cursor.lastrowid, "https://editorial.test/story", "Original source headline", "Source summary", utc_now(), "ar", "editorial-hash"),
            )
        yield test_client


def create_draft(client):
    return client.post(
        "/api/drafts",
        json={
            "title": "مسودة خبر تجريبية",
            "body": "هذا نص تحريري تجريبي يحتوي على أكثر من عشرين حرفاً.",
            "content_type": "news",
            "language": "ar",
        },
    )


def test_draft_requires_source_before_submission(client):
    draft = create_draft(client)
    assert draft.status_code == 201
    draft_id = draft.json()["id"]

    submitted = client.post(f"/api/drafts/{draft_id}/submit")
    assert submitted.status_code == 422
    assert "source" in submitted.json()["detail"].lower()


def test_source_link_review_and_approval_workflow(client):
    draft = create_draft(client).json()
    draft_id = draft["id"]

    linked = client.post(
        f"/api/drafts/{draft_id}/sources",
        json={"article_id": 1, "usage_note": "يدعم الفقرة الأولى"},
    )
    assert linked.status_code == 201
    assert linked.json()["source_count"] == 1
    assert linked.json()["sources"][0]["title"] == "Original source headline"

    submitted = client.post(f"/api/drafts/{draft_id}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "needs_review"

    reviewed = client.post(
        f"/api/drafts/{draft_id}/review",
        json={"decision": "approved", "reviewer_name": "محرر محلي", "notes": "تم التحقق من الإسناد"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "approved"
    assert reviewed.json()["reviews"][0]["decision"] == "approved"

    locked = client.patch(f"/api/drafts/{draft_id}", json={"title": "تعديل بعد الموافقة"})
    assert locked.status_code == 409


def test_changes_requested_returns_draft_for_revision_and_resubmission(client):
    draft = create_draft(client).json()
    draft_id = draft["id"]
    client.post(f"/api/drafts/{draft_id}/sources", json={"article_id": 1})
    client.post(f"/api/drafts/{draft_id}/submit")

    review = client.post(
        f"/api/drafts/{draft_id}/review",
        json={"decision": "changes_requested", "notes": "أضف توضيحاً للمصدر"},
    )
    assert review.status_code == 200
    assert review.json()["status"] == "needs_changes"

    previous_body = client.get(f"/api/drafts/{draft_id}").json()["body"]
    edited = client.patch(
        f"/api/drafts/{draft_id}",
        json={"body": "هذا نص محرر بعد المراجعة ويحتوي على تفاصيل أوضح من المسودة الأولى."},
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "needs_changes"
    assert edited.json()["revisions"][0]["body"] == previous_body

    resubmitted = client.post(f"/api/drafts/{draft_id}/submit")
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "needs_review"


def test_duplicate_and_missing_source_links_are_handled(client):
    draft = create_draft(client).json()
    draft_id = draft["id"]

    missing = client.post(f"/api/drafts/{draft_id}/sources", json={"article_id": 99})
    first = client.post(f"/api/drafts/{draft_id}/sources", json={"article_id": 1})
    duplicate = client.post(f"/api/drafts/{draft_id}/sources", json={"article_id": 1})
    removed = client.delete(f"/api/drafts/{draft_id}/sources/1")

    assert missing.status_code == 404
    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert removed.status_code == 204


def test_draft_list_filters_and_invalid_review_state(client):
    draft = create_draft(client).json()
    draft_id = draft["id"]

    assert len(client.get("/api/drafts?status=draft").json()) == 1
    assert client.get("/api/drafts?status=approved").json() == []
    assert client.post(f"/api/drafts/{draft_id}/review", json={"decision": "approved"}).status_code == 409
    assert client.post(f"/api/drafts/{draft_id}/review", json={"decision": "not-valid"}).status_code == 422
    assert client.get("/api/drafts/999").status_code == 404
