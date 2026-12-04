from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import RedirectResponse

from .config import get_settings
from .database import connect, initialize_database
from .ingestion import run_ingestion
from .normalization import utc_now
from .feed_checker import check_feed
from .schemas import ArticleRead, FeedCheckRequest, IngestionResult, SourceCreate, SourceRead, SourceUpdate


settings = get_settings()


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


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


@app.get("/api/health")
def health():
    with connect(settings.database_path) as connection:
        source_count = connection.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        article_count = connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    return {"status": "ok", "service": "dz-news-radar", "sources": source_count, "articles": article_count}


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
        conditions.append("sources.category = ?")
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
            WHERE {where_sql}
            """,
            params,
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT articles.*, sources.name AS source_name
            FROM articles JOIN sources ON sources.id = articles.source_id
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
