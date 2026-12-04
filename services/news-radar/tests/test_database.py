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
