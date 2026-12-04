from __future__ import annotations

import httpx

from dz_news_radar.config import Settings
from dz_news_radar.database import connect, initialize_database
from dz_news_radar.ingestion import run_ingestion
from dz_news_radar.normalization import utc_now


ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Algeria test feed</title>
  <entry>
    <title>Atom headline</title>
    <id>tag:example.test,2026:atom-1</id>
    <updated>2026-12-03T10:15:00Z</updated>
    <link rel="alternate" href="https://example.test/atom/1?utm_medium=feed" />
    <summary>Atom summary</summary>
  </entry>
</feed>
"""


class Response:
    def __init__(self, content: bytes, status_code: int = 200, url: str = "https://example.test/feed"):
        self.content = content
        self._response = httpx.Response(
            status_code,
            request=httpx.Request("GET", url),
        )

    def raise_for_status(self):
        self._response.raise_for_status()


class RoutingClient:
    responses: dict[str, object] = {}

    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url):
        outcome = self.responses[url]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _add_source(db, name: str, url: str) -> None:
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO sources(name, feed_url, language, category, created_at, reuse_policy, terms_url, permission_note) VALUES (?, ?, ?, ?, ?, 'summary_only', 'https://example.test/terms', 'Test fixture permission basis')",
            (name, url, "ar", "general", utc_now()),
        )


def _settings(db):
    return Settings(database_path=db, request_timeout=5, max_entries_per_feed=10)


def test_atom_feed_is_ingested_and_updated_date_is_normalized(tmp_path, monkeypatch):
    import dz_news_radar.ingestion as ingestion

    monkeypatch.setattr(ingestion.httpx, "Client", RoutingClient)
    db = tmp_path / "atom.sqlite3"
    initialize_database(db)
    feed_url = "https://example.test/atom.xml"
    _add_source(db, "Atom source", feed_url)
    RoutingClient.responses = {feed_url: Response(ATOM, url=feed_url)}

    result = run_ingestion(db, _settings(db))

    assert result["status"] == "completed"
    assert result["articles_added"] == 1
    with connect(db) as connection:
        article = connection.execute("SELECT * FROM articles").fetchone()
    assert article["title"] == "Atom headline"
    assert article["canonical_url"] == "https://example.test/atom/1"
    assert article["published_at"] == "2026-12-03T10:15:00+00:00"


def test_http_error_is_recorded_and_next_source_is_still_processed(tmp_path, monkeypatch):
    import dz_news_radar.ingestion as ingestion

    monkeypatch.setattr(ingestion.httpx, "Client", RoutingClient)
    db = tmp_path / "http-error.sqlite3"
    initialize_database(db)
    bad_url = "https://example.test/unavailable.xml"
    good_url = "https://example.test/good.xml"
    _add_source(db, "Unavailable", bad_url)
    _add_source(db, "Available", good_url)
    RoutingClient.responses = {
        bad_url: Response(b"", status_code=503, url=bad_url),
        good_url: Response(ATOM, url=good_url),
    }

    result = run_ingestion(db, _settings(db))

    assert result["status"] == "completed_with_errors"
    assert result["feeds_checked"] == 2
    assert result["articles_added"] == 1
    assert len(result["errors"]) == 1
    with connect(db) as connection:
        sources = connection.execute(
            "SELECT name, last_error FROM sources ORDER BY id"
        ).fetchall()
    assert "HTTPStatusError" in sources[0]["last_error"]
    assert sources[1]["last_error"] is None


def test_malformed_feed_is_recorded_without_stopping_run(tmp_path, monkeypatch):
    import dz_news_radar.ingestion as ingestion

    monkeypatch.setattr(ingestion.httpx, "Client", RoutingClient)
    db = tmp_path / "malformed.sqlite3"
    initialize_database(db)
    bad_url = "https://example.test/broken.xml"
    _add_source(db, "Broken feed", bad_url)
    RoutingClient.responses = {bad_url: Response(b"<not-valid-xml")}

    result = run_ingestion(db, _settings(db))

    assert result["status"] == "completed_with_errors"
    assert result["feeds_checked"] == 1
    assert result["articles_added"] == 0
    assert "ValueError" in result["errors"][0]
    with connect(db) as connection:
        run = connection.execute("SELECT status, errors_json FROM ingestion_runs").fetchone()
    assert run["status"] == "completed_with_errors"
    assert "Broken feed" in run["errors_json"]


def test_network_error_is_recorded_for_source(tmp_path, monkeypatch):
    import dz_news_radar.ingestion as ingestion

    monkeypatch.setattr(ingestion.httpx, "Client", RoutingClient)
    db = tmp_path / "network-error.sqlite3"
    initialize_database(db)
    feed_url = "https://example.test/offline.xml"
    _add_source(db, "Offline", feed_url)
    request = httpx.Request("GET", feed_url)
    RoutingClient.responses = {feed_url: httpx.ConnectError("connection refused", request=request)}

    result = run_ingestion(db, _settings(db))

    assert result["status"] == "completed_with_errors"
    assert result["feeds_checked"] == 1
    assert result["articles_added"] == 0
    assert "ConnectError" in result["errors"][0]
