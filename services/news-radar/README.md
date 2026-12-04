# DZ News Radar — MVP service

First executable backend slice for DZ MEDIA. It supports registering RSS/Atom feeds, fetching them on demand, normalizing entries, storing source/article metadata in SQLite, and avoiding duplicate canonical URLs.

## Requirements

- Python 3.12+
- Internet access to reach the RSS feeds you explicitly configure

## Local setup (Windows PowerShell)

From this directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn dz_news_radar.main:app --reload
```

Open:
- API health: http://127.0.0.1:8000/api/health
- Interactive API docs: http://127.0.0.1:8000/docs

Run tests:

```powershell
pytest
```

## First use

1. Open `/docs`.
2. Use `POST /api/sources` to register an RSS/Atom feed you are allowed to access.
3. Use `POST /api/ingestion/run` to fetch enabled feeds.
4. Use `GET /api/articles` to inspect stored articles.

Example source body:

```json
{
  "name": "Example News Feed",
  "feed_url": "https://example.com/feed.xml",
  "language": "ar",
  "category": "general"
}
```

## Article listing, filters, and pagination

`GET /api/articles` supports:
- `q`: search in title and summary.
- `source_id`: filter by source.
- `category`: exact source category, e.g. `politics` or `economy`.
- `language`: exact article language code, e.g. `ar` or `fr`.
- `date_from` and `date_to`: inclusive ISO dates (`YYYY-MM-DD`), based on published date or discovery date when publication date is missing.
- `sort`: `newest` (default), `oldest`, or `title`.
- `limit`: page size, 1–200 (default 50).
- `offset`: number of matching rows to skip (default 0).

The response remains a JSON array for backward compatibility. Pagination metadata is returned in headers:
- `X-Total-Count`: total rows matching the filters before pagination.
- `X-Page-Limit`: requested page size.
- `X-Page-Offset`: requested offset.

Example:
`GET /api/articles?category=politics&language=ar&date_from=2026-12-01&sort=newest&limit=20&offset=0`

Invalid sort values, invalid date ranges, and out-of-range pagination values return HTTP 422.

## Current limitations and safety

- This is a local-development MVP, not a public production service.
- There is no authentication yet. Keep it bound to localhost; do not expose it to the public internet.
- Ingestion is manually triggered; automatic scheduling and cloud workers are not implemented yet.
- Only add feeds whose terms and access rules permit automated retrieval. The service does not bypass logins, paywalls, bot controls, or rate limits.
- Feed content is untrusted input. It is stored as source metadata and is not automatically published.
- No AI-generated summaries, event clustering, website publishing, social publishing, or desktop packaging exist yet.
