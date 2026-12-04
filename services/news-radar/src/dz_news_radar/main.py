from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .database import connect, initialize_database
from .ingestion import run_ingestion
from .normalization import utc_now
from .feed_checker import check_feed
from .schemas import ArticleCategoryUpdate, ArticleRead, CategoryCreate, CategoryUpdate, EventArticleCreate, EventCreate, EventUpdate, FeedCheckRequest, IngestionResult, SourceCreate, SourceRead, SourceUpdate


settings = get_settings()
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database(settings.database_path)
    yield


app = FastAPI(
    title="DZ MEDIA — News Radar",
    description="Local MVP for collecting and organizing permitted RSS/Atom news feeds.",
    version="0.1.0",
    lifespan=lifespan,
)


app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    with connect(settings.database_path) as connection:
        source_count = connection.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        article_count = connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    return {"status": "ok", "service": "dz-news-radar", "sources": source_count, "articles": article_count}


@app.get("/api/categories")
def list_categories(include_inactive: bool = False):
    with connect(settings.database_path) as connection:
        where = "" if include_inactive else "WHERE categories.is_active = 1"
        rows = connection.execute(
            f"""
            SELECT categories.*, COUNT(articles.id) AS article_count
            FROM categories
            LEFT JOIN articles ON articles.category_id = categories.id
            {where}
            GROUP BY categories.id
            ORDER BY categories.name COLLATE NOCASE
            """
        ).fetchall()
    return [dict(row) | {"is_active": bool(row["is_active"])} for row in rows]


@app.post("/api/categories", status_code=201)
def create_category(payload: CategoryCreate):
    now = utc_now()
    with connect(settings.database_path) as connection:
        try:
            cursor = connection.execute(
                "INSERT INTO categories(name, slug, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (payload.name.strip(), payload.slug, payload.description, now, now),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="Category slug already exists") from exc
            raise
        row = connection.execute(
            "SELECT *, 0 AS article_count FROM categories WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return dict(row) | {"is_active": bool(row["is_active"])}


@app.patch("/api/categories/{category_id}")
def update_category(category_id: int, payload: CategoryUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one category field is required")
    if any(field in changes and changes[field] is None for field in ("name", "slug", "is_active")):
        raise HTTPException(status_code=422, detail="name, slug, and is_active cannot be null")
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    changes["updated_at"] = utc_now()
    assignments = ", ".join(f"{field} = ?" for field in changes)
    values = [
        int(value) if field == "is_active" else value
        for field, value in changes.items()
    ]
    with connect(settings.database_path) as connection:
        try:
            cursor = connection.execute(
                f"UPDATE categories SET {assignments} WHERE id = ?",
                [*values, category_id],
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="Category slug already exists") from exc
            raise
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Category not found")
        row = connection.execute(
            """
            SELECT categories.*,
                   (SELECT COUNT(*) FROM articles WHERE articles.category_id = categories.id) AS article_count
            FROM categories WHERE id = ?
            """,
            (category_id,),
        ).fetchone()
    return dict(row) | {"is_active": bool(row["is_active"])}


@app.get("/api/events")
def list_events(
    response: Response,
    q: str | None = Query(default=None, max_length=200),
    status: Literal["open", "monitoring", "closed"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
):
    conditions = ["1 = 1"]
    params: list[object] = []
    if q and q.strip():
        term = "%" + q.strip() + "%"
        conditions.append("(news_events.title LIKE ? OR news_events.summary LIKE ?)")
        params.extend([term, term])
    if status:
        conditions.append("news_events.status = ?")
        params.append(status)
    where_sql = " AND ".join(conditions)
    with connect(settings.database_path) as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM news_events WHERE " + where_sql,
            params,
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT news_events.*,
                   COUNT(event_articles.article_id) AS article_count,
                   COUNT(DISTINCT CASE
                       WHEN event_articles.relation_type = 'independent' THEN articles.source_id
                   END) AS independent_source_count
            FROM news_events
            LEFT JOIN event_articles ON event_articles.event_id = news_events.id
            LEFT JOIN articles ON articles.id = event_articles.article_id
            WHERE {where_sql}
            GROUP BY news_events.id
            ORDER BY news_events.updated_at DESC, news_events.id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    response.headers["X-Total-Count"] = str(total)
    return [dict(row) for row in rows]


@app.post("/api/events", status_code=201)
def create_event(payload: EventCreate):
    now = utc_now()
    with connect(settings.database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO news_events(title, summary, status, first_seen_at, last_seen_at, created_at, updated_at)
            VALUES (?, ?, 'open', ?, ?, ?, ?)
            """,
            (payload.title.strip(), payload.summary, now, now, now, now),
        )
        row = connection.execute(
            """
            SELECT news_events.*, 0 AS article_count, 0 AS independent_source_count
            FROM news_events WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
    return dict(row)


@app.get("/api/events/{event_id}")
def get_event(event_id: int):
    with connect(settings.database_path) as connection:
        event = connection.execute(
            """
            SELECT news_events.*,
                   COUNT(event_articles.article_id) AS article_count,
                   COUNT(DISTINCT CASE
                       WHEN event_articles.relation_type = 'independent' THEN articles.source_id
                   END) AS independent_source_count
            FROM news_events
            LEFT JOIN event_articles ON event_articles.event_id = news_events.id
            LEFT JOIN articles ON articles.id = event_articles.article_id
            WHERE news_events.id = ?
            GROUP BY news_events.id
            """,
            (event_id,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        articles = connection.execute(
            """
            SELECT articles.*, sources.name AS source_name,
                   categories.name AS category_name, categories.slug AS category_slug,
                   event_articles.relation_type, event_articles.match_reason, event_articles.added_at
            FROM event_articles
            JOIN articles ON articles.id = event_articles.article_id
            JOIN sources ON sources.id = articles.source_id
            LEFT JOIN categories ON categories.id = articles.category_id
            WHERE event_articles.event_id = ?
            ORDER BY COALESCE(articles.published_at, articles.discovered_at) DESC, articles.id DESC
            """,
            (event_id,),
        ).fetchall()
    return dict(event) | {"articles": [dict(row) for row in articles]}


@app.patch("/api/events/{event_id}")
def update_event(event_id: int, payload: EventUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one event field is required")
    if "title" in changes:
        if changes["title"] is None:
            raise HTTPException(status_code=422, detail="title cannot be null")
        changes["title"] = changes["title"].strip()
    if "status" in changes and changes["status"] is None:
        raise HTTPException(status_code=422, detail="status cannot be null")
    changes["updated_at"] = utc_now()
    assignments = ", ".join(field + " = ?" for field in changes)
    with connect(settings.database_path) as connection:
        cursor = connection.execute(
            "UPDATE news_events SET " + assignments + " WHERE id = ?",
            [*changes.values(), event_id],
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Event not found")
    return get_event(event_id)


@app.post("/api/events/{event_id}/articles", status_code=201)
def attach_article_to_event(event_id: int, payload: EventArticleCreate):
    now = utc_now()
    with connect(settings.database_path) as connection:
        if connection.execute("SELECT id FROM news_events WHERE id = ?", (event_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Event not found")
        if connection.execute("SELECT id FROM articles WHERE id = ?", (payload.article_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Article not found")
        try:
            connection.execute(
                """
                INSERT INTO event_articles(event_id, article_id, relation_type, match_reason, added_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (event_id, payload.article_id, payload.relation_type, payload.match_reason, now),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="Article is already linked to this event") from exc
            raise
        connection.execute(
            "UPDATE news_events SET last_seen_at = ?, updated_at = ? WHERE id = ?",
            (now, now, event_id),
        )
    return get_event(event_id)


@app.delete("/api/events/{event_id}/articles/{article_id}", status_code=204)
def detach_article_from_event(event_id: int, article_id: int):
    with connect(settings.database_path) as connection:
        cursor = connection.execute(
            "DELETE FROM event_articles WHERE event_id = ? AND article_id = ?",
            (event_id, article_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Event article link not found")
        now = utc_now()
        connection.execute(
            "UPDATE news_events SET updated_at = ? WHERE id = ?",
            (now, event_id),
        )
    return Response(status_code=204)


@app.get("/api/sources", response_model=list[SourceRead])
def list_sources():
    with connect(settings.database_path) as connection:
        rows = connection.execute("SELECT * FROM sources ORDER BY name COLLATE NOCASE").fetchall()
    return [dict(row) | {"enabled": bool(row["enabled"])} for row in rows]


@app.post("/api/sources", response_model=SourceRead, status_code=201)
def create_source(payload: SourceCreate):
    with connect(settings.database_path) as connection:
        try:
            cursor = connection.execute(
                """
                INSERT INTO sources(name, feed_url, language, category, enabled, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (payload.name.strip(), str(payload.feed_url), payload.language, payload.category, utc_now()),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="This feed URL is already registered") from exc
            raise
        row = connection.execute("SELECT * FROM sources WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row) | {"enabled": bool(row["enabled"])}


@app.patch("/api/sources/{source_id}", response_model=SourceRead)
def update_source(source_id: int, payload: SourceUpdate):
    with connect(settings.database_path) as connection:
        cursor = connection.execute(
            "UPDATE sources SET enabled = ? WHERE id = ?",
            (int(payload.enabled), source_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Source not found")
        row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row) | {"enabled": bool(row["enabled"])}


@app.get("/api/articles", response_model=list[ArticleRead])
def list_articles(
    response: Response,
    q: str | None = Query(default=None, max_length=200),
    source_id: int | None = Query(default=None, ge=1),
    category: str | None = Query(default=None, min_length=2, max_length=80),
    language: str | None = Query(default=None, min_length=2, max_length=12),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    sort: Literal["newest", "oldest", "title"] = Query(default="newest"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=1000000),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to")

    conditions = ["1 = 1"]
    params: list[object] = []
    if q and q.strip():
        conditions.append("(articles.title LIKE ? OR articles.summary LIKE ?)")
        term = f"%{q.strip()}%"
        params.extend([term, term])
    if source_id is not None:
        conditions.append("articles.source_id = ?")
        params.append(source_id)
    if category:
        conditions.append("COALESCE(categories.slug, sources.category) = ?")
        params.append(category.strip().casefold())
    if language:
        conditions.append("articles.language = ?")
        params.append(language.strip().casefold())
    if date_from:
        conditions.append("date(COALESCE(articles.published_at, articles.discovered_at)) >= date(?)")
        params.append(date_from.isoformat())
    if date_to:
        conditions.append("date(COALESCE(articles.published_at, articles.discovered_at)) <= date(?)")
        params.append(date_to.isoformat())

    where_sql = " AND ".join(conditions)
    order_sql = {
        "newest": "COALESCE(articles.published_at, articles.discovered_at) DESC, articles.id DESC",
        "oldest": "COALESCE(articles.published_at, articles.discovered_at) ASC, articles.id ASC",
        "title": "articles.title COLLATE NOCASE ASC, articles.id ASC",
    }[sort]
    with connect(settings.database_path) as connection:
        total = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM articles JOIN sources ON sources.id = articles.source_id
            LEFT JOIN categories ON categories.id = articles.category_id
            WHERE {where_sql}
            """,
            params,
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT articles.*, sources.name AS source_name,
                   categories.name AS category_name, categories.slug AS category_slug
            FROM articles JOIN sources ON sources.id = articles.source_id
            LEFT JOIN categories ON categories.id = articles.category_id
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page-Limit"] = str(limit)
    response.headers["X-Page-Offset"] = str(offset)
    return [dict(row) for row in rows]


@app.patch("/api/articles/{article_id}/category")
def assign_article_category(article_id: int, payload: ArticleCategoryUpdate):
    with connect(settings.database_path) as connection:
        article = connection.execute("SELECT id FROM articles WHERE id = ?", (article_id,)).fetchone()
        if article is None:
            raise HTTPException(status_code=404, detail="Article not found")
        if payload.category_id is not None:
            category = connection.execute(
                "SELECT id FROM categories WHERE id = ? AND is_active = 1",
                (payload.category_id,),
            ).fetchone()
            if category is None:
                raise HTTPException(status_code=404, detail="Active category not found")
        connection.execute(
            "UPDATE articles SET category_id = ? WHERE id = ?",
            (payload.category_id, article_id),
        )
        row = connection.execute(
            """
            SELECT articles.id, articles.category_id,
                   categories.name AS category_name, categories.slug AS category_slug
            FROM articles LEFT JOIN categories ON categories.id = articles.category_id
            WHERE articles.id = ?
            """,
            (article_id,),
        ).fetchone()
    return dict(row)


@app.post("/api/sources/check")
def inspect_feed(payload: FeedCheckRequest):
    result = check_feed(str(payload.url), timeout=settings.request_timeout)
    with connect(settings.database_path) as connection:
        connection.execute(
            """
            INSERT INTO feed_checks
            (checked_at, url, final_url, status_code, content_type, feed_type, title,
             feed_link, item_count, latest_published_at, ok, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result["checked_at"], result["url"], result["final_url"], result["status_code"],
                result["content_type"], result["feed_type"], result["title"], result["feed_link"],
                result["item_count"], result["latest_published_at"], int(result["ok"]), result["reason"],
            ),
        )
    return result


@app.get("/api/feed-checks")
def list_feed_checks(limit: int = Query(default=20, ge=1, le=100)):
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            "SELECT * FROM feed_checks ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) | {"ok": bool(row["ok"])} for row in rows]


@app.post("/api/ingestion/run", response_model=IngestionResult)
def trigger_ingestion():
    return run_ingestion(settings.database_path, settings)


@app.get("/api/ingestion/runs")
def list_ingestion_runs(limit: int = Query(default=20, ge=1, le=100)):
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            "SELECT * FROM ingestion_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]
