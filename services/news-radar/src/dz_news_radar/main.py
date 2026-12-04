from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse

from .config import get_settings
from .database import connect, initialize_database
from .ingestion import run_ingestion
from .normalization import utc_now
from .schemas import ArticleRead, IngestionResult, SourceCreate, SourceRead, SourceUpdate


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
    q: str | None = Query(default=None, max_length=200),
    source_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
):
    sql = """
        SELECT articles.*, sources.name AS source_name
        FROM articles JOIN sources ON sources.id = articles.source_id
        WHERE 1 = 1
    """
    params: list[object] = []
    if q:
        sql += " AND (articles.title LIKE ? OR articles.summary LIKE ?)"
        term = f"%{q}%"
        params.extend([term, term])
    if source_id is not None:
        sql += " AND articles.source_id = ?"
        params.append(source_id)
    sql += " ORDER BY COALESCE(articles.published_at, articles.discovered_at) DESC LIMIT ?"
    params.append(limit)
    with connect(settings.database_path) as connection:
        rows = connection.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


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
