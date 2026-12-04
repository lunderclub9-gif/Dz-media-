from fastapi.testclient import TestClient

from dz_news_radar.config import Settings


def test_dashboard_and_static_assets_are_served(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    monkeypatch.setattr(
        main,
        "settings",
        Settings(database_path=tmp_path / "dashboard.sqlite3", request_timeout=5, max_entries_per_feed=10),
    )

    with TestClient(main.app) as client:
        home = client.get("/")
        dashboard = client.get("/dashboard")
        script = client.get("/assets/app.js")
        styles = client.get("/assets/styles.css")

    assert home.status_code == 200
    assert home.url.path == "/site"
    assert dashboard.status_code == 200
        policy = client.get("/editorial-policy")
        assert policy.status_code == 200
        assert "التجمع من أجل الثقافة والديمقراطية" in policy.text
        assert "لا تقدم نفسها كمنصة محايدة حزبياً" in policy.text
    assert 'lang="ar" dir="rtl"' in dashboard.text
    assert "مركز إدارة الأخبار" in dashboard.text
    assert 'data-panel="events"' in dashboard.text
    assert 'data-panel="editorial"' in dashboard.text
    assert 'data-panel="website"' in dashboard.text
    assert 'data-panel="backups"' in dashboard.text
    assert 'id="event-suggestions"' in dashboard.text
    assert 'id="scheduler-summary"' in dashboard.text
    assert 'id="auth-overlay"' in dashboard.text
    assert script.status_code == 200
    assert "api" in script.text
    assert "loadEvents" in script.text
    assert "relationLabel" in script.text
    assert "loadEditorial" in script.text
    assert "draft.revisions" in script.text
    assert "loadWebsiteManager" in script.text
    assert "loadBackups" in script.text
    assert "loadEventSuggestions" in script.text
    assert "/api/scheduler/status" in script.text
    assert "runAI" in script.text
    assert "initAuth" in script.text
    assert "ai-source-select" in dashboard.text
    assert styles.status_code == 200
    assert "grid-template-columns" in styles.text
