from dz_news_radar.database import connect, initialize_database
from dz_news_radar.ingestion import run_ingestion
from dz_news_radar.normalization import utc_now
from dz_news_radar.config import Settings


RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Test Feed</title>
<item><title>Test Algeria headline</title>
<link>https://example.test/news/1?utm_source=rss</link>
<guid>item-1</guid><description>Short test summary</description>
<pubDate>Wed, 03 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""


class FakeResponse:
    content = RSS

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


def test_ingestion_saves_feed_items_and_deduplicates(tmp_path, monkeypatch):
    import dz_news_radar.ingestion as ingestion

    monkeypatch.setattr(ingestion.httpx, "Client", FakeClient)
    db = tmp_path / "ingestion.sqlite3"
    initialize_database(db)
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note) VALUES (?, ?, ?, ?, ?, 'summary_only', 'https://example.test/terms', 'Test fixture permission basis')",
            ("Test feed", "https://example.test/rss.xml", "en", "test", utc_now()),
        )

    settings = Settings(database_path=db, request_timeout=5, max_entries_per_feed=10)
    first = run_ingestion(db, settings)
    second = run_ingestion(db, settings)

    assert first["feeds_checked"] == 1
    assert first["articles_added"] == 1
    assert second["articles_added"] == 0
    with connect(db) as connection:
        rows = connection.execute("SELECT * FROM articles").fetchall()
    assert len(rows) == 1
    assert rows[0]["canonical_url"] == "https://example.test/news/1"
