from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio
import json
import re
import xml.etree.ElementTree as ET
from email.utils import format_datetime
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .ai_assistant import AIProviderError, generate_json
from .auth import SESSION_COOKIE, clear_session_cookie, current_admin, hash_password, issue_session, revoke_current_session, token_digest, verify_password
from .backups import backup_directory, create_database_backup, restore_database_backup
from .scheduler import ingestion_scheduler
from .event_suggestions import suggest_event_clusters
from .database import connect, initialize_database
from .ingestion import run_ingestion
from .normalization import utc_now
from .feed_checker import check_feed
from .schemas import AIDraftRequest, AISummarizeRequest, ArticleCategoryUpdate, ArticleRead, AuthChangePasswordRequest, AuthLoginRequest, AuthSetupRequest, CategoryCreate, CategoryUpdate, DraftCreate, DraftReviewCreate, DraftSourceCreate, DraftUpdate, EventArticleCreate, EventCreate, EventSuggestionAcceptRequest, EventUpdate, FeedCheckRequest, IngestionResult, BackupRestoreRequest, PublishDraftRequest, SourceCreate, SourceRead, SourceUpdate


settings = get_settings()
STATIC_DIR = Path(__file__).parent / "static"
PUBLIC_DIR = Path(__file__).parent / "public"


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database(settings.database_path)
    scheduler_task = None
    if settings.auto_ingest_enabled:
        scheduler_task = asyncio.create_task(ingestion_scheduler(settings.database_path, settings))
    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="DZ MEDIA — News Radar",
    description="Local MVP for collecting and organizing permitted RSS/Atom news feeds.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def admin_authentication_middleware(request: Request, call_next):
    path = request.url.path
    public_api_paths = {
        "/api/health",
        "/api/auth/status",
        "/api/auth/setup",
        "/api/auth/login",
        "/api/auth/logout",
    }
    is_public_api = path in public_api_paths or path.startswith("/api/public/")
    protected_path = path.startswith("/api/") or path in {"/docs", "/redoc", "/openapi.json"}
    if settings.auth_required and protected_path and not is_public_api and current_admin(request, settings.database_path) is None:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await call_next(request)


app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")
app.mount("/site-assets", StaticFiles(directory=PUBLIC_DIR), name="site-assets")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/site")


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/site", include_in_schema=False)
def public_home():
    return FileResponse(PUBLIC_DIR / "index.html")


@app.get("/editorial-policy", include_in_schema=False)
def public_editorial_policy():
    return FileResponse(PUBLIC_DIR / "editorial-policy.html")


@app.get("/news/{slug}", include_in_schema=False)
def public_article_page(slug: str):
    with connect(settings.database_path) as connection:
        exists = connection.execute(
            "SELECT id FROM published_posts WHERE slug = ? AND status = 'published'",
            (slug,),
        ).fetchone()
    if exists is None:
        raise HTTPException(status_code=404, detail="Published article not found")
    return FileResponse(PUBLIC_DIR / "article.html")


@app.get("/api/auth/status")
def auth_status(request: Request):
    with connect(settings.database_path) as connection:
        user = connection.execute("SELECT username FROM admin_users WHERE id = 1").fetchone()
    session = current_admin(request, settings.database_path)
    return {
        "setup_required": user is None,
        "authenticated": session is not None,
        "username": session["username"] if session else None,
        "session_ttl_hours": settings.session_ttl_hours,
    }


@app.post("/api/auth/setup", status_code=201)
def auth_setup(payload: AuthSetupRequest, request: Request, response: Response):
    username = payload.username.strip().lower()
    salt, password_hash = hash_password(payload.password)
    now = utc_now()
    with connect(settings.database_path) as connection:
        if connection.execute("SELECT id FROM admin_users LIMIT 1").fetchone() is not None:
            raise HTTPException(status_code=409, detail="Initial administrator is already configured")
        connection.execute(
            """
            INSERT INTO admin_users(id, username, password_salt, password_hash, created_at, password_changed_at)
            VALUES (1, ?, ?, ?, ?, ?)
            """,
            (username, salt, password_hash, now, now),
        )
    issue_session(1, settings, request, response, settings.database_path)
    return {"authenticated": True, "username": username}


@app.post("/api/auth/login")
def auth_login(payload: AuthLoginRequest, request: Request, response: Response):
    username = payload.username.strip().lower()
    now = datetime.now(UTC)
    cutoff = (now - timedelta(minutes=15)).isoformat()
    with connect(settings.database_path) as connection:
        failures = connection.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE username = ? AND succeeded = 0 AND created_at >= ?",
            (username, cutoff),
        ).fetchone()[0]
        if failures >= 5:
            raise HTTPException(status_code=429, detail="Too many failed login attempts; try again later")
        user = connection.execute(
            "SELECT id, username, password_salt, password_hash FROM admin_users WHERE username = ?",
            (username,),
        ).fetchone()
        valid = user is not None and verify_password(payload.password, user["password_salt"], user["password_hash"])
        connection.execute(
            "INSERT INTO login_attempts(username, succeeded, created_at) VALUES (?, ?, ?)",
            (username, 1 if valid else 0, now.isoformat()),
        )
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    issue_session(user["id"], settings, request, response, settings.database_path)
    return {"authenticated": True, "username": user["username"]}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    revoke_current_session(request, settings.database_path)
    clear_session_cookie(response, secure=request.url.scheme == "https")
    return {"authenticated": False}


@app.get("/api/auth/me")
def auth_me(request: Request):
    user = current_admin(request, settings.database_path)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return {"id": user["id"], "username": user["username"]}


@app.post("/api/auth/change-password")
def auth_change_password(payload: AuthChangePasswordRequest, request: Request, response: Response):
    user = current_admin(request, settings.database_path)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    with connect(settings.database_path) as connection:
        record = connection.execute(
            "SELECT password_salt, password_hash FROM admin_users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        if record is None or not verify_password(payload.current_password, record["password_salt"], record["password_hash"]):
            raise HTTPException(status_code=403, detail="Current password is incorrect")
        salt, password_hash = hash_password(payload.new_password)
        now = utc_now()
        connection.execute(
            "UPDATE admin_users SET password_salt = ?, password_hash = ?, password_changed_at = ? WHERE id = ?",
            (salt, password_hash, now, user["id"]),
        )
        connection.execute(
            "UPDATE admin_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (now, user["id"]),
        )
    issue_session(user["id"], settings, request, response, settings.database_path)
    return {"authenticated": True, "username": user["username"]}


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


def _draft_detail(connection, draft_id: int):
    draft = connection.execute(
        """
        SELECT editorial_drafts.*,
               (SELECT COUNT(*) FROM draft_sources WHERE draft_sources.draft_id = editorial_drafts.id) AS source_count
        FROM editorial_drafts WHERE id = ?
        """,
        (draft_id,),
    ).fetchone()
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    sources = connection.execute(
        """
        SELECT articles.id AS article_id, articles.title, articles.canonical_url,
               articles.published_at, sources.name AS source_name,
               draft_sources.usage_note, draft_sources.added_at
        FROM draft_sources
        JOIN articles ON articles.id = draft_sources.article_id
        JOIN sources ON sources.id = articles.source_id
        WHERE draft_sources.draft_id = ?
        ORDER BY COALESCE(articles.published_at, articles.discovered_at) DESC
        """,
        (draft_id,),
    ).fetchall()
    reviews = connection.execute(
        "SELECT * FROM editorial_reviews WHERE draft_id = ? ORDER BY id DESC",
        (draft_id,),
    ).fetchall()
    revisions = connection.execute(
        "SELECT * FROM editorial_draft_revisions WHERE draft_id = ? ORDER BY id DESC",
        (draft_id,),
    ).fetchall()
    return dict(draft) | {
        "sources": [dict(row) for row in sources],
        "reviews": [dict(row) for row in reviews],
        "revisions": [dict(row) for row in revisions],
    }


def _ai_status_payload():
    configured = bool(settings.gemini_api_key)
    consent = bool(settings.ai_free_tier_data_consent)
    enabled = bool(settings.ai_enabled and configured and consent)
    return {
        "provider": "Gemini Developer API",
        "model": settings.gemini_model,
        "enabled": enabled,
        "configured": configured,
        "feature_switch": settings.ai_enabled,
        "free_tier_data_consent": consent,
        "daily_limit": settings.ai_daily_limit,
        "privacy_notice": (
            "Free-tier prompts may be used by Google to improve products. "
            "Only public feed titles and summaries are sent; unpublished draft text is never sent."
        ),
    }


def _ai_articles(article_ids: list[int]):
    if len(set(article_ids)) != len(article_ids):
        raise HTTPException(status_code=422, detail="Duplicate article IDs are not allowed")
    placeholders = ",".join("?" for _ in article_ids)
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT articles.id, articles.title, articles.summary, articles.published_at,
                   articles.discovered_at, articles.canonical_url, sources.name AS source_name,
                   sources.reuse_policy
            FROM articles JOIN sources ON sources.id = articles.source_id
            WHERE articles.id IN ({placeholders})
            """,
            article_ids,
        ).fetchall()
    by_id = {row["id"]: dict(row) for row in rows}
    missing = [article_id for article_id in article_ids if article_id not in by_id]
    if missing:
        raise HTTPException(status_code=404, detail="Article not found: " + ", ".join(map(str, missing)))
    selected = [by_id[article_id] for article_id in article_ids]
    if any(article["reuse_policy"] not in {"summary_only", "licensed"} for article in selected):
        raise HTTPException(status_code=403, detail="AI summaries are not permitted for one or more selected sources")
    return selected


def _ai_prompt_sources(articles: list[dict]) -> tuple[str, list[dict], int]:
    sources = []
    chunks = []
    for article in articles:
        summary = (article["summary"] or "")[:2000]
        source = {
            "id": article["id"],
            "source_name": article["source_name"],
            "title": article["title"][:500],
            "summary": summary,
            "published_at": article["published_at"] or article["discovered_at"],
            "url": article["canonical_url"],
        }
        sources.append(source)
        chunks.append(
            "SOURCE_ID: {id}\nSOURCE: {source_name}\nTITLE: {title}\nDATE: {published_at}\n"
            "SUMMARY_EXCERPT: {summary}\nURL: {url}".format(**source)
        )
    text = "\n\n---\n\n".join(chunks)
    if len(text) > 12000:
        raise HTTPException(status_code=413, detail="Selected source metadata exceeds the 12,000 character limit")
    return text, sources, len(text)


def _check_ai_daily_limit():
    today = datetime.now(UTC).date().isoformat()
    with connect(settings.database_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM ai_runs WHERE created_at >= ?",
            (today + "T00:00:00",),
        ).fetchone()[0]
    if count >= settings.ai_daily_limit:
        raise HTTPException(status_code=429, detail="Local daily AI request limit reached")


def _record_ai_run(task: str, status: str, http_status: int | None, article_count: int,
                   input_chars: int, output_chars: int, error_code: str | None = None):
    with connect(settings.database_path) as connection:
        connection.execute(
            """
            INSERT INTO ai_runs(task, model, status, http_status, article_count, input_chars,
                                output_chars, error_code, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (task, settings.gemini_model, status, http_status, article_count,
             input_chars, output_chars, error_code, utc_now()),
        )


def _validate_ai_citations(result: dict, field: str, allowed_ids: set[int]):
    values = result.get(field)
    if not isinstance(values, list) or len(values) > 12:
        raise AIProviderError(502, "invalid_citation_list")
    for item in values:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise AIProviderError(502, "invalid_citation_item")
        source_ids = item.get("source_ids")
        if not isinstance(source_ids, list) or not source_ids:
            raise AIProviderError(502, "missing_source_citations")
        if any(not isinstance(value, int) or value not in allowed_ids for value in source_ids):
            raise AIProviderError(502, "unknown_source_citation")


@app.get("/api/backups")
def list_backups():
    directory = backup_directory(settings.database_path)
    if not directory.exists():
        return []
    items = []
    for path in sorted(directory.glob("dz-media-*.sqlite3"), key=lambda item: item.stat().st_mtime, reverse=True):
        stat = path.stat()
        items.append({
            "filename": path.name,
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        })
    return items


@app.post("/api/backups", status_code=201)
def create_backup():
    try:
        path = create_database_backup(settings.database_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Database file not found") from exc
    except (OSError, sqlite3.DatabaseError) as exc:
        raise HTTPException(status_code=500, detail="Backup creation failed") from exc
    return {"filename": path.name, "size_bytes": path.stat().st_size}


@app.post("/api/backups/{backup_name}/restore")
def restore_backup(backup_name: str, payload: BackupRestoreRequest):
    if not re.fullmatch(r"dz-media-\d{8}-\d{6}-[0-9a-f]{8}\.sqlite3", backup_name):
        raise HTTPException(status_code=404, detail="Backup not found")
    source_path = backup_directory(settings.database_path) / backup_name
    if not source_path.is_file():
        raise HTTPException(status_code=404, detail="Backup not found")
    try:
        pre_restore = create_database_backup(settings.database_path)
        restore_database_backup(settings.database_path, source_path)
        initialize_database(settings.database_path)
        with connect(settings.database_path) as connection:
            connection.execute("UPDATE admin_sessions SET revoked_at = ? WHERE revoked_at IS NULL", (utc_now(),))
    except (OSError, sqlite3.DatabaseError) as exc:
        try:
            if "pre_restore" in locals():
                restore_database_backup(settings.database_path, pre_restore)
                initialize_database(settings.database_path)
        except Exception:
            raise HTTPException(status_code=500, detail="Restore failed and automatic rollback also failed") from exc
        raise HTTPException(status_code=422, detail="Backup restore failed; current database was rolled back") from exc
    return {
        "restored": backup_name,
        "safety_backup": pre_restore.name,
        "message": "Database restored. Sign in again if the restored session is no longer valid.",
    }


@app.get("/api/ai/status")
def ai_status():
    return _ai_status_payload()


@app.get("/api/ai/runs")
def list_ai_runs(limit: int = Query(default=20, ge=1, le=100)):
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            "SELECT id, task, model, status, http_status, article_count, input_chars, output_chars, error_code, created_at "
            "FROM ai_runs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/ai/summarize")
def ai_summarize(payload: AISummarizeRequest):
    if not _ai_status_payload()["enabled"]:
        if not settings.ai_enabled:
            raise HTTPException(status_code=503, detail="AI assistance is disabled in configuration")
        if not settings.gemini_api_key:
            raise HTTPException(status_code=503, detail="Gemini API key is not configured")
        raise HTTPException(status_code=403, detail="Explicit free-tier data-use consent is required")
    _check_ai_daily_limit()
    articles = _ai_articles(payload.article_ids)
    source_text, sources, input_chars = _ai_prompt_sources(articles)
    prompt = (
        "Write a concise, careful summary in language code " + payload.language + ".\n"
        "Return JSON with exactly these keys: summary (string), "
        "key_points (array of {text, source_ids}), uncertainties (array of strings). "
        "Each key point must cite one or more SOURCE_ID values exactly as supplied. "
        "Do not add facts that are absent from the supplied summaries.\n\n"
        + source_text
    )
    try:
        result = generate_json(prompt, settings)
        if not isinstance(result.get("summary"), str) or not result["summary"].strip():
            raise AIProviderError(502, "missing_summary")
        if not isinstance(result.get("uncertainties"), list) or len(result["uncertainties"]) > 12:
            raise AIProviderError(502, "invalid_uncertainties")
        _validate_ai_citations(result, "key_points", set(payload.article_ids))
        output_chars = len(json.dumps(result, ensure_ascii=False))
        _record_ai_run("summarize", "success", 200, len(articles), input_chars, output_chars)
    except AIProviderError as exc:
        _record_ai_run("summarize", "error", exc.http_status, len(articles), input_chars, 0, exc.code)
        raise HTTPException(status_code=exc.http_status, detail=exc.code) from exc
    return {"suggestion": result, "sources": sources, "saved": False}


@app.post("/api/ai/draft")
def ai_draft(payload: AIDraftRequest):
    if not _ai_status_payload()["enabled"]:
        if not settings.ai_enabled:
            raise HTTPException(status_code=503, detail="AI assistance is disabled in configuration")
        if not settings.gemini_api_key:
            raise HTTPException(status_code=503, detail="Gemini API key is not configured")
        raise HTTPException(status_code=403, detail="Explicit free-tier data-use consent is required")
    _check_ai_daily_limit()
    articles = _ai_articles(payload.article_ids)
    source_text, sources, input_chars = _ai_prompt_sources(articles)
    prompt = (
        "Prepare a draft suggestion in language code " + payload.language + ". "
        "Content type: " + payload.content_type + ". "
        "Editor instruction: " + (payload.instruction.strip() or "Write a neutral, concise, source-grounded draft.") + ".\n"
        "Return JSON with exactly these keys: title (string), excerpt (string), body (string), "
        "claims (array of {text, source_ids}), uncertainties (array of strings). "
        "Every factual claim must cite supplied SOURCE_ID values. Do not invent missing details. "
        "Do not copy the source summaries verbatim. This is a suggestion only, not a publishable or approved article.\n\n"
        + source_text
    )
    try:
        result = generate_json(prompt, settings)
        for field in ("title", "excerpt", "body"):
            if not isinstance(result.get(field), str) or not result[field].strip():
                raise AIProviderError(502, "missing_" + field)
        if len(result["body"]) > 12000:
            raise AIProviderError(502, "draft_output_too_long")
        if not isinstance(result.get("uncertainties"), list) or len(result["uncertainties"]) > 12:
            raise AIProviderError(502, "invalid_uncertainties")
        _validate_ai_citations(result, "claims", set(payload.article_ids))
        output_chars = len(json.dumps(result, ensure_ascii=False))
        _record_ai_run("draft", "success", 200, len(articles), input_chars, output_chars)
    except AIProviderError as exc:
        _record_ai_run("draft", "error", exc.http_status, len(articles), input_chars, 0, exc.code)
        raise HTTPException(status_code=exc.http_status, detail=exc.code) from exc
    return {
        "suggestion": result,
        "sources": sources,
        "content_type": payload.content_type,
        "language": payload.language,
        "saved": False,
    }


@app.get("/api/public/articles")
def list_public_articles(
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    q: str | None = Query(default=None, max_length=100),
    content_type: Literal["news", "analysis", "opinion", "statement", "correction"] | None = Query(default=None),
):
    filters = ["status = 'published'"]
    params: list[object] = []
    search = (q or "").strip()
    if search:
        filters.append("(title LIKE ? OR excerpt LIKE ?)")
        pattern = f"%{search}%"
        params.extend((pattern, pattern))
    if content_type:
        filters.append("content_type = ?")
        params.append(content_type)
    where = " AND ".join(filters)
    with connect(settings.database_path) as connection:
        total = connection.execute(
            f"SELECT COUNT(*) FROM published_posts WHERE {where}", params
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT id, slug, title, excerpt, content_type, language, published_at
            FROM published_posts
            WHERE {where}
            ORDER BY published_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page-Limit"] = str(limit)
    response.headers["X-Page-Offset"] = str(offset)
    return [dict(row) for row in rows]


@app.get("/feed.xml", include_in_schema=False)
def public_rss_feed(request: Request):
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            """
            SELECT slug, title, excerpt, content_type, published_at
            FROM published_posts
            WHERE status = 'published'
            ORDER BY published_at DESC, id DESC
            LIMIT 50
            """
        ).fetchall()
    base = str(request.base_url).rstrip("/")
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "DZ MEDIA — آخر المنشورات"
    ET.SubElement(channel, "link").text = f"{base}/site"
    ET.SubElement(channel, "description").text = "المنشورات التحريرية المنشورة من DZ MEDIA"
    ET.SubElement(channel, "language").text = "ar-DZ"
    for row in rows:
        item = ET.SubElement(channel, "item")
        article_url = f"{base}/news/{row['slug']}"
        ET.SubElement(item, "title").text = row["title"]
        ET.SubElement(item, "link").text = article_url
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = article_url
        ET.SubElement(item, "description").text = row["excerpt"] or row["title"]
        ET.SubElement(item, "category").text = row["content_type"]
        if row["published_at"]:
            try:
                published = datetime.fromisoformat(row["published_at"].replace("Z", "+00:00"))
                if published.tzinfo is None:
                    published = published.replace(tzinfo=UTC)
                ET.SubElement(item, "pubDate").text = format_datetime(published)
            except (TypeError, ValueError, OverflowError):
                pass
    payload = ET.tostring(rss, encoding="utf-8", xml_declaration=True)
    return Response(content=payload, media_type="application/rss+xml", headers={"Cache-Control": "public, max-age=300"})


@app.get("/sitemap.xml", include_in_schema=False)
def public_sitemap(request: Request):
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            """
            SELECT slug, published_at
            FROM published_posts
            WHERE status = 'published'
            ORDER BY published_at DESC, id DESC
            """
        ).fetchall()
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", namespace)
    urlset = ET.Element(f"{{{namespace}}}urlset")
    base = str(request.base_url).rstrip("/")
    locations = [(f"{base}/site", None), (f"{base}/editorial-policy", None)]
    locations.extend((f"{base}/news/{row['slug']}", row["published_at"]) for row in rows)
    for location, lastmod in locations:
        url = ET.SubElement(urlset, f"{{{namespace}}}url")
        ET.SubElement(url, f"{{{namespace}}}loc").text = location
        if lastmod:
            ET.SubElement(url, f"{{{namespace}}}lastmod").text = lastmod
    payload = ET.tostring(urlset, encoding="utf-8", xml_declaration=True)
    return Response(content=payload, media_type="application/xml", headers={"Cache-Control": "public, max-age=300"})


@app.get("/robots.txt", include_in_schema=False)
def public_robots(request: Request):
    base = str(request.base_url).rstrip("/")
    body = "User-agent: *\nAllow: /\nDisallow: /dashboard\nDisallow: /api/\nDisallow: /docs\nDisallow: /openapi.json\nSitemap: " + base + "/sitemap.xml\n"
    return Response(content=body, media_type="text/plain; charset=utf-8")


@app.get("/api/public/articles/{slug}")
def get_public_article(slug: str):
    with connect(settings.database_path) as connection:
        post = connection.execute(
            "SELECT * FROM published_posts WHERE slug = ? AND status = 'published'",
            (slug,),
        ).fetchone()
        if post is None:
            raise HTTPException(status_code=404, detail="Published article not found")
        sources = connection.execute(
            """
            SELECT articles.title, articles.canonical_url, sources.name AS source_name,
                   draft_sources.usage_note
            FROM draft_sources
            JOIN articles ON articles.id = draft_sources.article_id
            JOIN sources ON sources.id = articles.source_id
            WHERE draft_sources.draft_id = ?
            ORDER BY sources.name COLLATE NOCASE
            """,
            (post["draft_id"],),
        ).fetchall()
    return dict(post) | {"sources": [dict(row) for row in sources]}


@app.get("/api/publications")
def list_publications(status: Literal["published", "unpublished"] | None = Query(default=None)):
    where = "WHERE published_posts.status = ?" if status else ""
    params = [status] if status else []
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT published_posts.*,
                   (SELECT COUNT(*) FROM draft_sources WHERE draft_sources.draft_id = published_posts.draft_id) AS source_count
            FROM published_posts
            {where}
            ORDER BY published_posts.updated_at DESC, published_posts.id DESC
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/publications", status_code=201)
def publish_approved_draft(payload: PublishDraftRequest):
    now = utc_now()
    with connect(settings.database_path) as connection:
        draft = connection.execute(
            "SELECT * FROM editorial_drafts WHERE id = ?", (payload.draft_id,)
        ).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        if draft["status"] != "approved":
            raise HTTPException(status_code=409, detail="Only an approved draft can be published")
        source_count = connection.execute(
            "SELECT COUNT(*) FROM draft_sources WHERE draft_id = ?", (payload.draft_id,)
        ).fetchone()[0]
        if source_count == 0:
            raise HTTPException(status_code=422, detail="A published article must retain at least one source")
        unverified_sources = connection.execute(
            """
            SELECT COUNT(*)
            FROM draft_sources
            JOIN articles ON articles.id = draft_sources.article_id
            JOIN sources ON sources.id = articles.source_id
            WHERE draft_sources.draft_id = ? AND sources.reuse_policy = 'unknown'
            """,
            (payload.draft_id,),
        ).fetchone()[0]
        if unverified_sources:
            raise HTTPException(status_code=409, detail="One or more linked sources no longer have a verified reuse policy")
        try:
            cursor = connection.execute(
                """
                INSERT INTO published_posts
                (draft_id, slug, title, excerpt, body, content_type, language, status, published_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'published', ?, ?, ?)
                """,
                (
                    payload.draft_id, payload.slug, draft["title"], payload.excerpt,
                    draft["body"], draft["content_type"], draft["language"], now, now, now,
                ),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="This draft or slug has already been published") from exc
            raise
        post = connection.execute(
            "SELECT * FROM published_posts WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        connection.execute(
            """
            INSERT INTO publication_logs(published_post_id, action, status, details_json, created_at)
            VALUES (?, 'published', 'success', ?, ?)
            """,
            (cursor.lastrowid, json.dumps({"draft_id": payload.draft_id, "slug": payload.slug}, ensure_ascii=False), now),
        )
    return dict(post)


@app.post("/api/publications/{post_id}/unpublish")
def unpublish_post(post_id: int):
    now = utc_now()
    with connect(settings.database_path) as connection:
        post = connection.execute("SELECT status FROM published_posts WHERE id = ?", (post_id,)).fetchone()
        if post is None:
            raise HTTPException(status_code=404, detail="Publication not found")
        if post["status"] != "published":
            raise HTTPException(status_code=409, detail="Publication is already unpublished")
        connection.execute(
            "UPDATE published_posts SET status = 'unpublished', updated_at = ? WHERE id = ?",
            (now, post_id),
        )
        connection.execute(
            """
            INSERT INTO publication_logs(published_post_id, action, status, details_json, created_at)
            VALUES (?, 'unpublished', 'success', '{}', ?)
            """,
            (post_id, now),
        )
        return dict(connection.execute("SELECT * FROM published_posts WHERE id = ?", (post_id,)).fetchone())


@app.post("/api/publications/{post_id}/republish")
def republish_post(post_id: int):
    now = utc_now()
    with connect(settings.database_path) as connection:
        post = connection.execute("SELECT status FROM published_posts WHERE id = ?", (post_id,)).fetchone()
        if post is None:
            raise HTTPException(status_code=404, detail="Publication not found")
        if post["status"] != "unpublished":
            raise HTTPException(status_code=409, detail="Publication is already published")
        connection.execute(
            "UPDATE published_posts SET status = 'published', published_at = ?, updated_at = ? WHERE id = ?",
            (now, now, post_id),
        )
        connection.execute(
            """
            INSERT INTO publication_logs(published_post_id, action, status, details_json, created_at)
            VALUES (?, 'republished', 'success', '{}', ?)
            """,
            (post_id, now),
        )
        return dict(connection.execute("SELECT * FROM published_posts WHERE id = ?", (post_id,)).fetchone())


@app.get("/api/publications/{post_id}/logs")
def publication_logs(post_id: int):
    with connect(settings.database_path) as connection:
        if connection.execute("SELECT id FROM published_posts WHERE id = ?", (post_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Publication not found")
        rows = connection.execute(
            "SELECT * FROM publication_logs WHERE published_post_id = ? ORDER BY id DESC",
            (post_id,),
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/drafts")
def list_drafts(
    response: Response,
    status: Literal["draft", "needs_review", "needs_changes", "approved", "rejected"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
):
    conditions = ["1 = 1"]
    params: list[object] = []
    if status:
        conditions.append("editorial_drafts.status = ?")
        params.append(status)
    where_sql = " AND ".join(conditions)
    with connect(settings.database_path) as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM editorial_drafts WHERE " + where_sql,
            params,
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT editorial_drafts.*,
                   COUNT(draft_sources.article_id) AS source_count
            FROM editorial_drafts
            LEFT JOIN draft_sources ON draft_sources.draft_id = editorial_drafts.id
            WHERE {where_sql}
            GROUP BY editorial_drafts.id
            ORDER BY editorial_drafts.updated_at DESC, editorial_drafts.id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    response.headers["X-Total-Count"] = str(total)
    return [dict(row) for row in rows]


@app.post("/api/drafts", status_code=201)
def create_draft(payload: DraftCreate):
    now = utc_now()
    with connect(settings.database_path) as connection:
        if payload.event_id is not None and connection.execute(
            "SELECT id FROM news_events WHERE id = ?", (payload.event_id,)
        ).fetchone() is None:
            raise HTTPException(status_code=404, detail="Event not found")
        cursor = connection.execute(
            """
            INSERT INTO editorial_drafts(event_id, title, body, content_type, language, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'draft', ?, ?)
            """,
            (payload.event_id, payload.title.strip(), payload.body.strip(), payload.content_type, payload.language, now, now),
        )
        return _draft_detail(connection, cursor.lastrowid)


@app.get("/api/drafts/{draft_id}")
def get_draft(draft_id: int):
    with connect(settings.database_path) as connection:
        return _draft_detail(connection, draft_id)


@app.patch("/api/drafts/{draft_id}")
def update_draft(draft_id: int, payload: DraftUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one draft field is required")
    for field in ("title", "body", "content_type", "language"):
        if field in changes and changes[field] is None:
            raise HTTPException(status_code=422, detail=field + " cannot be null")
    if "title" in changes:
        changes["title"] = changes["title"].strip()
    if "body" in changes:
        changes["body"] = changes["body"].strip()
    if changes.get("event_id") is not None:
        with connect(settings.database_path) as connection:
            if connection.execute(
                "SELECT id FROM news_events WHERE id = ?", (changes["event_id"],)
            ).fetchone() is None:
                raise HTTPException(status_code=404, detail="Event not found")
    changes["updated_at"] = utc_now()
    assignments = ", ".join(field + " = ?" for field in changes)
    with connect(settings.database_path) as connection:
        draft = connection.execute("SELECT * FROM editorial_drafts WHERE id = ?", (draft_id,)).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        if draft["status"] not in {"draft", "needs_changes"}:
            raise HTTPException(status_code=409, detail="Only editable drafts can be changed")
        connection.execute(
            """
            INSERT INTO editorial_draft_revisions
            (draft_id, title, body, content_type, language, status, saved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (draft_id, draft["title"], draft["body"], draft["content_type"], draft["language"], draft["status"], utc_now()),
        )
        connection.execute(
            "UPDATE editorial_drafts SET " + assignments + " WHERE id = ?",
            [*changes.values(), draft_id],
        )
        return _draft_detail(connection, draft_id)


@app.post("/api/drafts/{draft_id}/sources", status_code=201)
def add_draft_source(draft_id: int, payload: DraftSourceCreate):
    now = utc_now()
    with connect(settings.database_path) as connection:
        draft = connection.execute("SELECT status FROM editorial_drafts WHERE id = ?", (draft_id,)).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        if draft["status"] not in {"draft", "needs_changes"}:
            raise HTTPException(status_code=409, detail="Sources can only be changed on editable drafts")
        article_source = connection.execute(
            "SELECT sources.reuse_policy FROM articles JOIN sources ON sources.id = articles.source_id WHERE articles.id = ?",
            (payload.article_id,),
        ).fetchone()
        if article_source is None:
            raise HTTPException(status_code=404, detail="Article not found")
        if article_source["reuse_policy"] == "unknown":
            raise HTTPException(status_code=403, detail="Source reuse policy must be verified before linking this article")
        try:
            connection.execute(
                "INSERT INTO draft_sources(draft_id, article_id, usage_note, added_at) VALUES (?, ?, ?, ?)",
                (draft_id, payload.article_id, payload.usage_note, now),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="Article is already linked to this draft") from exc
            raise
        connection.execute("UPDATE editorial_drafts SET updated_at = ? WHERE id = ?", (now, draft_id))
        return _draft_detail(connection, draft_id)


@app.delete("/api/drafts/{draft_id}/sources/{article_id}", status_code=204)
def remove_draft_source(draft_id: int, article_id: int):
    with connect(settings.database_path) as connection:
        draft = connection.execute("SELECT status FROM editorial_drafts WHERE id = ?", (draft_id,)).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        if draft["status"] not in {"draft", "needs_changes"}:
            raise HTTPException(status_code=409, detail="Sources can only be changed on editable drafts")
        cursor = connection.execute(
            "DELETE FROM draft_sources WHERE draft_id = ? AND article_id = ?",
            (draft_id, article_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Draft source link not found")
        connection.execute("UPDATE editorial_drafts SET updated_at = ? WHERE id = ?", (utc_now(), draft_id))
    return Response(status_code=204)


@app.post("/api/drafts/{draft_id}/submit")
def submit_draft(draft_id: int):
    with connect(settings.database_path) as connection:
        draft = connection.execute("SELECT status FROM editorial_drafts WHERE id = ?", (draft_id,)).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        if draft["status"] not in {"draft", "needs_changes"}:
            raise HTTPException(status_code=409, detail="Draft is not ready for submission")
        source_count = connection.execute(
            "SELECT COUNT(*) FROM draft_sources WHERE draft_id = ?", (draft_id,)
        ).fetchone()[0]
        if source_count == 0:
            raise HTTPException(status_code=422, detail="Add at least one source before submitting for review")
        connection.execute(
            "UPDATE editorial_drafts SET status = 'needs_review', updated_at = ? WHERE id = ?",
            (utc_now(), draft_id),
        )
        return _draft_detail(connection, draft_id)


@app.post("/api/drafts/{draft_id}/review")
def review_draft(draft_id: int, payload: DraftReviewCreate):
    now = utc_now()
    next_status = {
        "approved": "approved",
        "rejected": "rejected",
        "changes_requested": "needs_changes",
    }[payload.decision]
    with connect(settings.database_path) as connection:
        draft = connection.execute("SELECT status FROM editorial_drafts WHERE id = ?", (draft_id,)).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        if draft["status"] != "needs_review":
            raise HTTPException(status_code=409, detail="Only submitted drafts can be reviewed")
        connection.execute(
            """
            INSERT INTO editorial_reviews(draft_id, reviewer_name, decision, notes, reviewed_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (draft_id, payload.reviewer_name.strip(), payload.decision, payload.notes, now),
        )
        connection.execute(
            "UPDATE editorial_drafts SET status = ?, updated_at = ? WHERE id = ?",
            (next_status, now, draft_id),
        )
        return _draft_detail(connection, draft_id)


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


@app.get("/api/events/suggestions")
def list_event_suggestions(
    window_hours: int = Query(default=72, ge=1, le=168),
    threshold: float = Query(default=0.35, ge=0.2, le=0.9),
    limit: int = Query(default=20, ge=1, le=50),
):
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            """
            SELECT articles.id, articles.title, articles.published_at, articles.discovered_at,
                   articles.canonical_url, articles.source_id, sources.name AS source_name
            FROM articles
            JOIN sources ON sources.id = articles.source_id
            WHERE sources.reuse_policy IN ('link_only', 'summary_only', 'licensed')
              AND NOT EXISTS (
                  SELECT 1 FROM event_articles WHERE event_articles.article_id = articles.id
              )
            ORDER BY COALESCE(articles.published_at, articles.discovered_at) DESC
            LIMIT 200
            """
        ).fetchall()
    return suggest_event_clusters(
        [dict(row) for row in rows],
        window_hours=window_hours,
        threshold=threshold,
        limit=limit,
    )


@app.post("/api/events/accept-suggestion", status_code=201)
def accept_event_suggestion(payload: EventSuggestionAcceptRequest):
    now = utc_now()
    placeholders = ",".join("?" for _ in payload.article_ids)
    with connect(settings.database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT articles.id, articles.published_at, articles.discovered_at, sources.reuse_policy
            FROM articles JOIN sources ON sources.id = articles.source_id
            WHERE articles.id IN ({placeholders})
            """,
            payload.article_ids,
        ).fetchall()
        if len(rows) != len(payload.article_ids):
            raise HTTPException(status_code=404, detail="One or more articles were not found")
        if any(row["reuse_policy"] == "unknown" for row in rows):
            raise HTTPException(status_code=403, detail="All event sources must have a verified reuse policy")
        assigned = connection.execute(
            f"SELECT COUNT(*) FROM event_articles WHERE article_id IN ({placeholders})",
            payload.article_ids,
        ).fetchone()[0]
        if assigned:
            raise HTTPException(status_code=409, detail="One or more articles are already assigned to an event")
        dates = [row["published_at"] or row["discovered_at"] for row in rows]
        first_seen = min(dates)
        last_seen = max(dates)
        cursor = connection.execute(
            """
            INSERT INTO news_events(title, summary, status, first_seen_at, last_seen_at, created_at, updated_at)
            VALUES (?, ?, 'open', ?, ?, ?, ?)
            """,
            (payload.title.strip(), payload.summary, first_seen, last_seen, now, now),
        )
        event_id = cursor.lastrowid
        for article_id in payload.article_ids:
            connection.execute(
                """
                INSERT INTO event_articles(event_id, article_id, relation_type, match_reason, added_at)
                VALUES (?, ?, 'context', ?, ?)
                """,
                (event_id, article_id, "اقتراح تشابه عناوين؛ يلزم تحقق المحرر وتصنيف العلاقة.", now),
            )
    return get_event(event_id)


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
    now = utc_now()
    verified_at = now if payload.reuse_policy != "unknown" else None
    with connect(settings.database_path) as connection:
        try:
            cursor = connection.execute(
                """
                INSERT INTO sources
                (name, feed_url, language, category, enabled, created_at, reuse_policy,
                 terms_url, permission_note, permission_reference, permission_verified_at)
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.name.strip(), str(payload.feed_url), payload.language, payload.category, now,
                    payload.reuse_policy, str(payload.terms_url) if payload.terms_url else None,
                    payload.permission_note.strip() if payload.permission_note else None,
                    payload.permission_reference.strip() if payload.permission_reference else None,
                    verified_at,
                ),
            )
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="This feed URL is already registered") from exc
            raise
        source_id = cursor.lastrowid
        connection.execute(
            """
            INSERT INTO source_permission_history
            (source_id, previous_policy, new_policy, terms_url, permission_note, permission_reference, changed_at)
            VALUES (?, NULL, ?, ?, ?, ?, ?)
            """,
            (
                source_id, payload.reuse_policy, str(payload.terms_url) if payload.terms_url else None,
                payload.permission_note, payload.permission_reference, now,
            ),
        )
        row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row) | {"enabled": bool(row["enabled"])}


@app.patch("/api/sources/{source_id}", response_model=SourceRead)
def update_source(source_id: int, payload: SourceUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one source field is required")
    if "reuse_policy" in changes and changes["reuse_policy"] is None:
        raise HTTPException(status_code=422, detail="reuse_policy cannot be null")
    with connect(settings.database_path) as connection:
        existing = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Source not found")
        new_policy = changes.get("reuse_policy", existing["reuse_policy"])
        terms_url_value = changes.get("terms_url", existing["terms_url"])
        terms_url_value = str(terms_url_value) if terms_url_value is not None else None
        permission_note = changes.get("permission_note", existing["permission_note"])
        permission_reference = changes.get("permission_reference", existing["permission_reference"])
        if new_policy != "unknown":
            if not permission_note or len(permission_note.strip()) < 10:
                raise HTTPException(status_code=422, detail="A permission note of at least 10 characters is required")
            if not terms_url_value and not permission_reference:
                raise HTTPException(status_code=422, detail="A terms URL or permission reference is required")
        if "enabled" in changes and changes["enabled"] is None:
            raise HTTPException(status_code=422, detail="enabled cannot be null")
        permission_changed = any(
            key in changes for key in ("reuse_policy", "terms_url", "permission_note", "permission_reference")
        )
        if "terms_url" in changes:
            changes["terms_url"] = terms_url_value
        if new_policy != "unknown" and permission_changed:
            changes["permission_verified_at"] = utc_now()
        elif new_policy == "unknown" and "reuse_policy" in changes:
            changes["permission_verified_at"] = None
        assignments = ", ".join(field + " = ?" for field in changes)
        if assignments:
            connection.execute(
                "UPDATE sources SET " + assignments + " WHERE id = ?",
                [*changes.values(), source_id],
            )
        if permission_changed and new_policy in {"unknown", "link_only"}:
            connection.execute(
                "UPDATE articles SET summary = NULL WHERE source_id = ?",
                (source_id,),
            )
        if permission_changed:
            connection.execute(
                """
                INSERT INTO source_permission_history
                (source_id, previous_policy, new_policy, terms_url, permission_note, permission_reference, changed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id, existing["reuse_policy"], new_policy, terms_url_value,
                    permission_note, permission_reference, utc_now(),
                ),
            )
        row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row) | {"enabled": bool(row["enabled"])}


@app.get("/api/sources/{source_id}/permission-history")
def source_permission_history(source_id: int):
    with connect(settings.database_path) as connection:
        if connection.execute("SELECT id FROM sources WHERE id = ?", (source_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Source not found")
        rows = connection.execute(
            "SELECT * FROM source_permission_history WHERE source_id = ? ORDER BY id DESC",
            (source_id,),
        ).fetchall()
    return [dict(row) for row in rows]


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


@app.get("/api/scheduler/status")
def scheduler_status():
    with connect(settings.database_path) as connection:
        eligible_sources = connection.execute(
            "SELECT COUNT(*) FROM sources WHERE enabled = 1 AND reuse_policy IN ('link_only', 'summary_only', 'licensed')"
        ).fetchone()[0]
        last_run = connection.execute(
            "SELECT id, started_at, finished_at, status, feeds_checked, articles_added FROM ingestion_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return {
        "enabled": settings.auto_ingest_enabled,
        "interval_minutes": settings.auto_ingest_interval_minutes,
        "eligible_sources": eligible_sources,
        "last_run": dict(last_run) if last_run else None,
        "note": "Only sources with a verified reuse policy are collected.",
    }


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
