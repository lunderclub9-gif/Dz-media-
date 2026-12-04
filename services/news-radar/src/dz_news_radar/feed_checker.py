from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

import feedparser
import httpx


USER_AGENT = "DZ-MEDIA-FeedChecker/0.1 (+local editorial research; contact: admin)"
MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
ALLOWED_HOSTS = {
    "tsa-algerie.com",
    "www.tsa-algerie.com",
    "ennaharonline.com",
    "www.ennaharonline.com",
    "feeds.feedburner.com",
}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


def _validate_candidate_url(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme not in {"http", "https"}:
        raise ValueError("Only HTTP(S) candidate URLs are allowed")
    if not host or host not in ALLOWED_HOSTS:
        raise ValueError("Host is not in the DZ MEDIA candidate-feed allowlist")
    if parts.username or parts.password:
        raise ValueError("URLs containing credentials are not allowed")
    if parts.port not in (None, 80, 443):
        raise ValueError("Non-standard ports are not allowed")
    if parts.fragment:
        url = url.split("#", 1)[0]
    return url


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


def check_feed(url: str, *, timeout: float = 8.0, client_factory=None) -> dict[str, Any]:
    """Inspect feed metadata only. Never stores or returns individual article text."""
    checked_at = datetime.now(UTC).isoformat()
    result: dict[str, Any] = {
        "checked_at": checked_at,
        "url": url,
        "final_url": None,
        "status_code": None,
        "content_type": None,
        "feed_type": None,
        "title": None,
        "feed_link": None,
        "item_count": 0,
        "latest_published_at": None,
        "ok": False,
        "reason": None,
    }
    try:
        current_url = _validate_candidate_url(url)
    except ValueError as exc:
        result["reason"] = str(exc)
        return result

    factory = client_factory or httpx.Client
    try:
        with factory(
            timeout=timeout,
            follow_redirects=False,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml;q=0.9",
            },
        ) as client:
            response = None
            for redirect_count in range(MAX_REDIRECTS + 1):
                with client.stream("GET", current_url) as response:
                    result["status_code"] = response.status_code
                    result["final_url"] = str(response.url)
                    if response.status_code in REDIRECT_STATUSES:
                        location = response.headers.get("location")
                        if not location:
                            result["reason"] = "Redirect response has no Location header"
                            return result
                        if redirect_count >= MAX_REDIRECTS:
                            result["reason"] = f"Redirect limit exceeded ({MAX_REDIRECTS})"
                            return result
                        current_url = _validate_candidate_url(urljoin(current_url, location))
                        continue

                    result["content_type"] = response.headers.get("content-type", "").split(";", 1)[0].strip().lower() or None
                    if response.status_code != 200:
                        result["reason"] = f"HTTP {response.status_code}"
                        return result
                    content_length = response.headers.get("content-length")
                    if content_length and content_length.isdigit() and int(content_length) > MAX_RESPONSE_BYTES:
                        result["reason"] = f"Response exceeds {MAX_RESPONSE_BYTES} bytes"
                        return result
                    body_buffer = bytearray()
                    for chunk in response.iter_bytes():
                        body_buffer.extend(chunk)
                        if len(body_buffer) > MAX_RESPONSE_BYTES:
                            result["reason"] = f"Response exceeds {MAX_RESPONSE_BYTES} bytes"
                            return result
                    body = bytes(body_buffer)
                    break
            else:
                result["reason"] = f"Redirect limit exceeded ({MAX_REDIRECTS})"
                return result

            try:
                root = ET.fromstring(body)
            except ET.ParseError as exc:
                result["reason"] = f"Invalid XML: {exc}"
                return result

            root_name = root.tag.rsplit("}", 1)[-1].lower()
            if root_name not in {"rss", "feed", "rdf"}:
                result["reason"] = "Response is XML but not a recognized RSS/Atom feed"
                return result

            parsed = feedparser.parse(body)
            if parsed.bozo and not parsed.entries and not getattr(parsed, "feed", {}).get("title"):
                result["reason"] = f"Feed parser rejected XML: {parsed.bozo_exception}"
                return result

            result["feed_type"] = "atom" if root_name == "feed" else ("rss" if root_name == "rss" else "rdf")
            result["title"] = parsed.feed.get("title")
            result["feed_link"] = parsed.feed.get("link")
            result["item_count"] = len(parsed.entries)
            dates = [value for entry in parsed.entries if (value := _published_at(entry))]
            result["latest_published_at"] = max(dates) if dates else None
            result["ok"] = True
            if result["content_type"] not in {
                "application/rss+xml",
                "application/atom+xml",
                "application/xml",
                "text/xml",
            }:
                result["reason"] = "Valid feed XML; publisher returned a non-standard Content-Type"
            return result
    except httpx.TimeoutException:
        result["reason"] = "Request timed out"
    except httpx.HTTPError as exc:
        result["reason"] = f"Network error: {type(exc).__name__}"
    except ValueError as exc:
        result["reason"] = str(exc)
    except Exception as exc:
        result["reason"] = f"Unexpected checker error: {type(exc).__name__}"
    return result
