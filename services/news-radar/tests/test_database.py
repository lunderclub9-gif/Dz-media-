from dz_news_radar.database import connect, initialize_database
from dz_news_radar.normalization import utc_now


def test_schema_and_unique_article_url(tmp_path):
    db = tmp_path / "test.sqlite3"
    initialize_database(db)
    with connect(db) as connection:
        cursor = connection.execute(
            "INSERT INTO sources(name, feed_url, created_at) VALUES (?, ?, ?)",
            ("Example", "https://example.com/feed.xml", utc_now()),
        )
        source_id = cursor.lastrowid
        values = (source_id, "https://example.com/story", "Headline", utc_now(), "hash")
        connection.execute(
            """INSERT INTO articles(source_id, canonical_url, title, discovered_at, content_hash)
               VALUES (?, ?, ?, ?, ?)""", values
        )
        connection.execute(
            """INSERT OR IGNORE INTO articles(source_id, canonical_url, title, discovered_at, content_hash)
               VALUES (?, ?, ?, ?, ?)""", values
        )
        count = connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    assert count == 1


def test_initialize_database_upgrades_legacy_articles_without_losing_rows(tmp_path):
    import sqlite3

    db = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db) as connection:
        connection.executescript(
            """
            CREATE TABLE sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                feed_url TEXT NOT NULL UNIQUE,
                language TEXT NOT NULL DEFAULT 'unknown',
                category TEXT NOT NULL DEFAULT 'general',
                enabled INTEGER NOT NULL DEFAULT 1,
                last_fetched_at TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE RESTRICT,
                external_id TEXT,
                canonical_url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                summary TEXT,
                published_at TEXT,
                discovered_at TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'unknown',
                content_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'collected'
            );
            INSERT INTO sources(name, feed_url, created_at)
            VALUES ('Legacy source', 'https://legacy.test/feed.xml', '2026-01-01T00:00:00+00:00');
            INSERT INTO articles(source_id, canonical_url, title, discovered_at, content_hash)
            VALUES (1, 'https://legacy.test/story', 'Legacy article', '2026-01-01T00:00:00+00:00', 'legacy-hash');
            """
        )

    initialize_database(db)
    initialize_database(db)

    with connect(db) as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(articles)")}
        source_columns = {row["name"] for row in connection.execute("PRAGMA table_info(sources)")}
        source = connection.execute("SELECT reuse_policy FROM sources WHERE id = 1").fetchone()
        article = connection.execute("SELECT title FROM articles WHERE id = 1").fetchone()
        category_count = connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]

    assert "category_id" in columns
    assert {"reuse_policy", "terms_url", "permission_note", "permission_reference", "permission_verified_at"} <= source_columns
    assert source["reuse_policy"] == "unknown"
    assert article["title"] == "Legacy article"
    assert category_count == 12
