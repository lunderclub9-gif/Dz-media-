from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    feed_url TEXT NOT NULL UNIQUE,
    language TEXT NOT NULL DEFAULT 'unknown',
    category TEXT NOT NULL DEFAULT 'general',
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    last_fetched_at TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL,
    reuse_policy TEXT NOT NULL DEFAULT 'unknown'
        CHECK (reuse_policy IN ('unknown', 'link_only', 'summary_only', 'licensed')),
    terms_url TEXT,
    permission_note TEXT,
    permission_reference TEXT,
    permission_verified_at TEXT
);

CREATE TABLE IF NOT EXISTS source_permission_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    previous_policy TEXT,
    new_policy TEXT NOT NULL,
    terms_url TEXT,
    permission_note TEXT,
    permission_reference TEXT,
    changed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_source_permission_history_source
    ON source_permission_history(source_id, id DESC);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS articles (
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
    status TEXT NOT NULL DEFAULT 'collected',
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_articles_discovered_at ON articles(discovered_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_source_id ON articles(source_id);
CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_sources_enabled ON sources(enabled);

CREATE TABLE IF NOT EXISTS editorial_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER REFERENCES news_events(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    content_type TEXT NOT NULL CHECK (content_type IN ('news', 'analysis', 'opinion', 'statement', 'correction')),
    language TEXT NOT NULL DEFAULT 'ar',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'needs_review', 'needs_changes', 'approved', 'rejected')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS draft_sources (
    draft_id INTEGER NOT NULL REFERENCES editorial_drafts(id) ON DELETE CASCADE,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE RESTRICT,
    usage_note TEXT,
    added_at TEXT NOT NULL,
    PRIMARY KEY (draft_id, article_id)
);

CREATE TABLE IF NOT EXISTS editorial_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES editorial_drafts(id) ON DELETE CASCADE,
    reviewer_name TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'changes_requested')),
    notes TEXT,
    reviewed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_editorial_drafts_status ON editorial_drafts(status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_draft_sources_article_id ON draft_sources(article_id);
CREATE INDEX IF NOT EXISTS idx_editorial_reviews_draft_id ON editorial_reviews(draft_id);

CREATE TABLE IF NOT EXISTS editorial_draft_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES editorial_drafts(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    content_type TEXT NOT NULL,
    language TEXT NOT NULL,
    status TEXT NOT NULL,
    saved_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_editorial_revisions_draft_id
    ON editorial_draft_revisions(draft_id, id DESC);

CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    username TEXT NOT NULL UNIQUE,
    password_salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    password_changed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_admin_sessions_token ON admin_sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_admin_sessions_expiry ON admin_sessions(expires_at);

CREATE TABLE IF NOT EXISTS login_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    succeeded INTEGER NOT NULL CHECK (succeeded IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_login_attempts_username_date
    ON login_attempts(username, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT NOT NULL CHECK (task IN ('summarize', 'draft')),
    model TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'error')),
    http_status INTEGER,
    article_count INTEGER NOT NULL DEFAULT 0,
    input_chars INTEGER NOT NULL DEFAULT 0,
    output_chars INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ai_runs_created_at ON ai_runs(created_at DESC);

CREATE TABLE IF NOT EXISTS published_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL UNIQUE REFERENCES editorial_drafts(id) ON DELETE RESTRICT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    excerpt TEXT,
    body TEXT NOT NULL,
    content_type TEXT NOT NULL,
    language TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'unpublished')),
    published_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS publication_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    published_post_id INTEGER NOT NULL REFERENCES published_posts(id) ON DELETE RESTRICT,
    action TEXT NOT NULL CHECK (action IN ('published', 'unpublished', 'republished')),
    status TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_published_posts_status_date
    ON published_posts(status, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_publication_logs_post_id
    ON publication_logs(published_post_id, id DESC);

CREATE TABLE IF NOT EXISTS news_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    summary TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'monitoring', 'closed')),
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS event_articles (
    event_id INTEGER NOT NULL REFERENCES news_events(id) ON DELETE CASCADE,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE RESTRICT,
    relation_type TEXT NOT NULL DEFAULT 'context'
        CHECK (relation_type IN ('independent', 'syndicated', 'official_statement', 'context')),
    match_reason TEXT,
    added_at TEXT NOT NULL,
    PRIMARY KEY (event_id, article_id)
);

CREATE INDEX IF NOT EXISTS idx_news_events_updated_at ON news_events(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_event_articles_article_id ON event_articles(article_id);

CREATE TABLE IF NOT EXISTS feed_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at TEXT NOT NULL,
    url TEXT NOT NULL,
    final_url TEXT,
    status_code INTEGER,
    content_type TEXT,
    feed_type TEXT,
    title TEXT,
    feed_link TEXT,
    item_count INTEGER NOT NULL DEFAULT 0,
    latest_published_at TEXT,
    ok INTEGER NOT NULL CHECK (ok IN (0, 1)),
    reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_feed_checks_checked_at ON feed_checks(checked_at DESC);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    feeds_checked INTEGER NOT NULL DEFAULT 0,
    articles_added INTEGER NOT NULL DEFAULT 0,
    errors_json TEXT NOT NULL DEFAULT '[]'
);
"""


def connect(database_path: Path | str) -> sqlite3.Connection:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize_database(database_path: Path | str) -> None:
    with connect(database_path) as connection:
        connection.executescript(SCHEMA)
        source_columns = {row["name"] for row in connection.execute("PRAGMA table_info(sources)").fetchall()}
        source_migrations = {
            "reuse_policy": "TEXT NOT NULL DEFAULT 'unknown'",
            "terms_url": "TEXT",
            "permission_note": "TEXT",
            "permission_reference": "TEXT",
            "permission_verified_at": "TEXT",
        }
        for column, definition in source_migrations.items():
            if column not in source_columns:
                connection.execute(f"ALTER TABLE sources ADD COLUMN {column} {definition}")
        article_columns = {row["name"] for row in connection.execute("PRAGMA table_info(articles)").fetchall()}
        if "category_id" not in article_columns:
            connection.execute(
                "ALTER TABLE articles ADD COLUMN category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL"
            )
        connection.execute("CREATE INDEX IF NOT EXISTS idx_articles_category_id ON articles(category_id)")
        now = datetime.now(UTC).isoformat()
        defaults = [
            ("السياسة", "politics", "الأحزاب والانتخابات والسلطات والسياسات العامة"),
            ("الاقتصاد", "economy", "الاقتصاد والمؤسسات والأسواق والمالية"),
            ("المجتمع", "society", "القضايا الاجتماعية والحياة اليومية"),
            ("الأمن والقضاء", "security-justice", "الأمن والعدالة والمحاكم والقضايا القانونية"),
            ("الصحة", "health", "الصحة العامة والمستشفيات والطب"),
            ("التعليم", "education", "التعليم والجامعات والتكوين والبحث"),
            ("البيئة", "environment", "البيئة والمناخ والمياه والطاقة"),
            ("الثقافة", "culture", "الثقافة والفنون والتراث والكتاب"),
            ("الرياضة", "sports", "الرياضة والاتحادات والمنافسات"),
            ("التكنولوجيا", "technology", "التكنولوجيا والاتصالات والابتكار"),
            ("الولايات والمناطق", "regions", "الأخبار المحلية والولايات والتنمية الإقليمية"),
            ("الدولي", "international", "الأحداث والعلاقات الدولية ذات الصلة بالجزائر"),
        ]
        connection.executemany(
            "INSERT OR IGNORE INTO categories(name, slug, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            [(name, slug, description, now, now) for name, slug, description in defaults],
        )
