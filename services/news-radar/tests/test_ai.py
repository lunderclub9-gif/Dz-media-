from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.ai_assistant import AIProviderError, generate_json
from dz_news_radar.config import Settings
from dz_news_radar.database import connect
from dz_news_radar.normalization import utc_now


@pytest.fixture
def client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    db = tmp_path / "ai.sqlite3"
    settings = Settings(database_path=db, request_timeout=5, max_entries_per_feed=10)
    monkeypatch.setattr(main, "settings", settings)
    with TestClient(main.app) as test_client:
        with connect(db) as connection:
            source = connection.execute(
                "INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note) VALUES (?, ?, ?, ?, ?, 'summary_only', 'https://ai-source.test/terms', 'Test fixture permission basis')",
                ("AI source", "https://ai-source.test/feed.xml", "ar", "general", utc_now()),
            ).lastrowid
            connection.execute(
                """
                INSERT INTO articles(source_id, canonical_url, title, summary, discovered_at, language, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (source, "https://ai-source.test/story", "Public source title", "Public source summary", utc_now(), "ar", "ai-hash"),
            )
        yield test_client, main, db


def enable_ai(monkeypatch, main, *, consent=True, daily_limit=20):
    monkeypatch.setattr(
        main,
        "settings",
        Settings(
            database_path=main.settings.database_path,
            request_timeout=5,
            max_entries_per_feed=10,
            ai_enabled=True,
            gemini_api_key="test-key-not-real",
            gemini_model="gemini-3.8-flash",
            ai_free_tier_data_consent=consent,
            ai_daily_limit=daily_limit,
        ),
    )


def test_ai_is_disabled_by_default_and_key_is_never_returned(client):
    test_client, main, _ = client
    status = test_client.get("/api/ai/status").json()
    response = test_client.post("/api/ai/summarize", json={"article_ids": [1]})

    assert status["enabled"] is False
    assert status["configured"] is False
    assert "test-key" not in str(status)
    assert response.status_code == 503


def test_explicit_free_tier_consent_is_required(client, monkeypatch):
    test_client, main, _ = client
    enable_ai(monkeypatch, main, consent=False)

    response = test_client.post("/api/ai/summarize", json={"article_ids": [1]})
    assert response.status_code == 403
    assert response.json()["detail"] == "Explicit free-tier data-use consent is required"


def test_summarize_uses_only_selected_public_metadata_and_logs_usage(client, monkeypatch):
    test_client, main, db = client
    enable_ai(monkeypatch, main)
    captured = {}

    def fake_generate(prompt, settings):
        captured["prompt"] = prompt
        return {
            "summary": "ملخص موجز",
            "key_points": [{"text": "نقطة موثقة", "source_ids": [1]}],
            "uncertainties": ["التفاصيل الإضافية غير متاحة"],
        }

    monkeypatch.setattr(main, "generate_json", fake_generate)
    response = test_client.post("/api/ai/summarize", json={"article_ids": [1]})

    assert response.status_code == 200
    assert response.json()["saved"] is False
    assert response.json()["suggestion"]["summary"] == "ملخص موجز"
    assert "Public source summary" in captured["prompt"]
    assert "Public source title" in captured["prompt"]
    assert "body" not in captured["prompt"].lower()
    with connect(db) as connection:
        run = connection.execute("SELECT * FROM ai_runs ORDER BY id DESC LIMIT 1").fetchone()
    assert run["task"] == "summarize"
    assert run["status"] == "success"
    assert "prompt" not in run.keys()


def test_draft_suggestion_is_not_saved_and_requires_valid_source_citations(client, monkeypatch):
    test_client, main, _ = client
    enable_ai(monkeypatch, main)
    monkeypatch.setattr(
        main,
        "generate_json",
        lambda prompt, settings: {
            "title": "عنوان مقترح",
            "excerpt": "مقتطف",
            "body": "نص مقترح لا يزال يحتاج إلى تحرير ومراجعة بشرية.",
            "claims": [{"text": "ادعاء من المصدر", "source_ids": [1]}],
            "uncertainties": [],
        },
    )
    response = test_client.post(
        "/api/ai/draft",
        json={"article_ids": [1], "content_type": "news", "language": "ar"},
    )
    assert response.status_code == 200
    assert response.json()["saved"] is False
    assert response.json()["suggestion"]["title"] == "عنوان مقترح"

    monkeypatch.setattr(
        main,
        "generate_json",
        lambda prompt, settings: {
            "title": "عنوان مقترح",
            "excerpt": "مقتطف",
            "body": "نص مقترح يحتاج إلى تحرير ومراجعة بشرية.",
            "claims": [{"text": "ادعاء غير موثق", "source_ids": [999]}],
            "uncertainties": [],
        },
    )
    invalid = test_client.post("/api/ai/draft", json={"article_ids": [1]})
    assert invalid.status_code == 502


def test_ai_request_limits_and_daily_cap(client, monkeypatch):
    test_client, main, db = client
    enable_ai(monkeypatch, main, daily_limit=1)
    monkeypatch.setattr(
        main,
        "generate_json",
        lambda prompt, settings: {
            "summary": "ملخص",
            "key_points": [{"text": "نقطة", "source_ids": [1]}],
            "uncertainties": [],
        },
    )
    first = test_client.post("/api/ai/summarize", json={"article_ids": [1]})
    second = test_client.post("/api/ai/summarize", json={"article_ids": [1]})
    too_many = test_client.post("/api/ai/summarize", json={"article_ids": [1, 2, 3, 4, 5, 6]})
    duplicate = test_client.post("/api/ai/summarize", json={"article_ids": [1, 1]})

    assert first.status_code == 200
    assert second.status_code == 429
    assert too_many.status_code == 422
    assert duplicate.status_code == 422


def test_gemini_adapter_uses_header_key_and_parses_json_without_logging_prompt():
    class FakeResponse:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.request = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json):
            self.request = (url, json)
            return FakeResponse()

    settings = Settings(
        database_path=":memory:",
        request_timeout=5,
        max_entries_per_feed=10,
        ai_enabled=True,
        gemini_api_key="header-secret",
        ai_free_tier_data_consent=True,
    )
    instances = []

    def factory(**kwargs):
        instance = FakeClient(**kwargs)
        instances.append(instance)
        return instance

    result = generate_json("private prompt text", settings, client_factory=factory)
    assert result == {"ok": True}
    assert instances[0].kwargs["headers"]["x-goog-api-key"] == "header-secret"
    assert "header-secret" not in instances[0].request[0]
    assert instances[0].request[1]["generationConfig"]["responseMimeType"] == "application/json"


def test_gemini_adapter_maps_provider_rate_limit():
    class FakeResponse:
        status_code = 429

        def json(self):
            return {}

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json):
            return FakeResponse()

    settings = Settings(
        database_path=":memory:",
        request_timeout=5,
        max_entries_per_feed=10,
        ai_enabled=True,
        gemini_api_key="test-key",
        ai_free_tier_data_consent=True,
    )
    with pytest.raises(AIProviderError) as error:
        generate_json("prompt", settings, client_factory=FakeClient)
    assert error.value.http_status == 429
    assert error.value.code == "gemini_http_429"


def test_ai_rejects_sources_that_allow_links_only(client, monkeypatch):
    test_client, main, db = client
    enable_ai(monkeypatch, main)
    with connect(db) as connection:
        connection.execute("UPDATE sources SET reuse_policy = 'link_only' WHERE id = 1")
    monkeypatch.setattr(
        main,
        "generate_json",
        lambda prompt, settings: {
            "summary": "should not be generated",
            "key_points": [{"text": "point", "source_ids": [1]}],
            "uncertainties": [],
        },
    )
    response = test_client.post("/api/ai/summarize", json={"article_ids": [1]})
    assert response.status_code == 403
