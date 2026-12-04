from __future__ import annotations

import json
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import feedparser
import httpx

from .config import Settings, get_settings
from .database import connect, initialize_database
from .normalization import canonicalize_url, clean_text, content_fingerprint, utc_now


USER_AGENT = "DZ-MEDIA-NewsRadar/0.1 (+local editorial research tool)"


def _published_at(entry: Any) -> str | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            return datetime(*parsed[:6], tzinfo=UTC).isoformat()
        except (TypeError, ValueError):
            return None
    raw = entry.get("published") or entry.get("updated")
    if raw:
        try:
            value = parsedate_to_datetime(raw)
            return value.astimezone(UTC).isoformat()
        except (TypeError, ValueError, OverflowError):
            return None
    return None


def run_ingestion(database_path: Path | str, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    initialize_database(database_path)
    started_at = utc_now()
    errors: list[str] = []
    feeds_checked = 0
    articles_added = 0

    with connect(database_path) as connection:
        run_cursor = connection.execute(
            "INSERT INTO ingestion_runs(started_at, status) VALUES (?, ?)",
            (started_at, "running"),
        )
        run_id = int(run_cursor.lastrowid)
        sources = connection.execute(
            "SELECT * FROM sources WHERE enabled = 1 AND reuse_policy IN ('link_only', 'summary_only', 'licensed') ORDER BY id"
        ).fetchall()

    with httpx.Client(
        timeout=settings.request_timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml, */*"},
    ) as client:
        for source in sources:
            feeds_checked += 1
            source_error: str | None = None
            try:
                response = client.get(source["feed_url"])
                response.raise_for_status()
                parsed = feedparser.parse(response.content)
                if parsed.bozo and not parsed.entries:
                    raise ValueError(f"Feed could not be parsed: {parsed.bozo_exception}")

                with connect(database_path) as connection:
                    for entry in parsed.entries[: settings.max_entries_per_feed]:
                        title = clean_text(entry.get("title"))
                        link = entry.get("link")
                        if not title or not link:
                            continue
                        try:
                            canonical_url = canonicalize_url(link)
                        except ValueError:
                            continue
                        summary = clean_text(entry.get("summary") or entry.get("description")) if source["reuse_policy"] in {"summary_only", "licensed"} else None
                        external_id = str(entry.get("id") or entry.get("guid") or "").strip() or None
                        fingerprint = content_fingerprint(title, summary)
                        cursor = connection.execute(
                            """
                            INSERT OR IGNORE INTO articles
                            (source_id, external_id, canonical_url, title, summary, published_at,
                             discovered_at, language, content_hash, status)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'collected')
                            """,
                            (
                                source["id"], external_id, canonical_url, title, summary,
                                _published_at(entry), utc_now(), source["language"], fingerprint,
                            ),
                        )
                        articles_added += max(cursor.rowcount, 0)
                    connection.execute(
                        "UPDATE sources SET last_fetched_at = ?, last_error = NULL WHERE id = ?",
                        (utc_now(), source["id"]),
                    )
            except (httpx.HTTPError, ValueError, OSError) as exc:
                source_error = f"{source['name']}: {type(exc).__name__}: {exc}"
                errors.append(source_error)
            except Exception as exc:  # Keep one malformed feed from aborting the remaining sources.
                source_error = f"{source['name']}: unexpected {type(exc).__name__}: {exc}"
                errors.append(source_error)

            if source_error:
                with connect(database_path) as connection:
                    connection.execute(
                        "UPDATE sources SET last_fetched_at = ?, last_error = ? WHERE id = ?",
                        (utc_now(), source_error[:1000], source["id"]),
                    )

    status = "completed_with_errors" if errors else "completed"
    with connect(database_path) as connection:
        connection.execute(
            """
            UPDATE ingestion_runs
            SET finished_at = ?, status = ?, feeds_checked = ?, articles_added = ?, errors_json = ?
            WHERE id = ?
            """,
            (utc_now(), status, feeds_checked, articles_added, json.dumps(errors, ensure_ascii=False), run_id),
        )

    return {
        "run_id": run_id,
        "status": status,
        "feeds_checked": feeds_checked,
        "articles_added": articles_added,
        "errors": errors,
    }
