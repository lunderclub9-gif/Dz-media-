# DZ News Radar — MVP service

First executable backend slice for DZ MEDIA. It supports RSS/Atom source management, manual ingestion, metadata-only feed inspection, article search, and SQLite audit history.

## Requirements

- Python 3.12+
- Internet access for explicitly configured feeds

## Local setup (Windows PowerShell)

From this directory:

```powershell
py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn dz_news_radar.main:app --reload
```

Open:
- Arabic RTL control center: http://127.0.0.1:8000/dashboard
- API health: http://127.0.0.1:8000/api/health
- Interactive API docs: http://127.0.0.1:8000/docs

Run tests:

```powershell
pytest
```

## Arabic RTL control center

Open `/dashboard` for the lightweight browser interface. It includes:
- Overview cards and recent ingestion runs.
- Article list with search, category/language filters, pagination, and manual category assignment.
- Source registration and enable/disable controls.
- Arabic category creation, rename, and archive/reactivate controls.
- Manual feed inspection and check history.

The interface is plain HTML/CSS/JavaScript with no frontend package installation or external JavaScript framework. Static assets are included in the Python package. The dashboard is intended for localhost use only; there is no authentication yet.

## Safe feed inspection (metadata only)

Use `POST /api/sources/check` with a candidate URL:

```json
{
  "url": "https://www.tsa-algerie.com/feed/"
}
```

The checker:
- Sends HTTP GET only, with a descriptive User-Agent and a bounded timeout.
- Follows redirects manually, with a maximum of 3; every redirect target is revalidated.
- Only permits the current candidate publisher hosts: TSA Algérie, Ennahar Online, and FeedBurner. This allowlist is intentionally restrictive.
- Rejects credentials, unusual ports, unapproved hosts, non-200 responses, HTML, malformed XML, and unrecognized XML roots.
- Accepts a valid RSS/Atom XML document even if its Content-Type is missing or non-standard, and reports that mismatch.
- Returns channel metadata, item count, and latest publication timestamp. It does not return or store article titles, summaries, or full article text.
- Stores only the inspection metadata, result, timestamp, and failure reason in `feed_checks`; it does not create a source or article.

Inspect audit history with `GET /api/feed-checks?limit=20`.

This endpoint is a manual candidate-inspection tool, not an authorization decision. A successful XML check does not mean the publisher permits automated retrieval or republication. Review publisher terms, robots/access policy, copyright, and request limits separately. Do not bypass login, paywalls, bot restrictions, or rate limits.

## Registering and collecting a permitted source

1. Inspect a candidate with `POST /api/sources/check`.
2. Review publisher terms and obtain permission where required.
3. Only then register it with `POST /api/sources`.
4. Trigger collection manually with `POST /api/ingestion/run`.
5. Inspect stored metadata with `GET /api/articles`.

Example source body:

```json
{
  "name": "Example News Feed",
  "feed_url": "https://example.com/feed.xml",
  "language": "ar",
  "category": "general"
}
```

## Event workspace (human-curated)

Events separate one developing story from the individual articles that cover it. The first version is deliberately manual; it never groups similar headlines automatically.

- `GET /api/events`: list events with article counts and editor-marked independent-source counts.
- `POST /api/events`: create an event.
- `GET /api/events/{id}`: show the event and its linked articles in chronological order.
- `PATCH /api/events/{id}`: edit the title, summary, or status (`open`, `monitoring`, `closed`).
- `POST /api/events/{id}/articles`: attach an article and classify its relation as `independent`, `syndicated`, `official_statement`, or `context`.
- `DELETE /api/events/{id}/articles/{article_id}`: detach an article without deleting the article or event.

The independent-source count is editorial metadata, not an automated truth or credibility score. A source counts only when the editor marks one of its linked articles as an independent report; repeated articles from that same source count once. The dashboard includes an event workspace for creating events, linking articles, reviewing the evidence list, and updating event status.

## Editorial categories (manual and editable)

The database seeds 12 Arabic categories on first initialization: politics, economy, society, security/justice, health, education, environment, culture, sports, technology, regions, and international.

- `GET /api/categories`: list active categories and article counts.
- `GET /api/categories?include_inactive=true`: include archived categories.
- `POST /api/categories`: add a category with a unique lowercase slug.
- `PATCH /api/categories/{id}`: edit its name, slug, description, or active state.
- `PATCH /api/articles/{id}/category`: assign a category using `{"category_id": 1}`; send `null` to clear it.

Classification is manual in this MVP. The system does not guess a category or silently label political news. A source's legacy category remains a fallback for filtering until an article receives an editorial category.

## Article listing, filters, and pagination

`GET /api/articles` supports:
- `q`: search in title and summary.
- `source_id`: filter by source.
- `category`: editorial category slug (e.g. `politics`, `economy`); falls back to the source category for unclassified articles.
- `language`: exact article language code, e.g. `ar` or `fr`.
- `date_from` and `date_to`: inclusive ISO dates (`YYYY-MM-DD`), based on published date or discovery date when publication date is missing.
- `sort`: `newest` (default), `oldest`, or `title`.
- `limit`: page size, 1–200 (default 50).
- `offset`: number of matching rows to skip (default 0).

The response remains a JSON array for backward compatibility and includes `category_name` and `category_slug` when an article has an editorial category. Pagination metadata is returned in headers:
- `X-Total-Count`: total rows matching the filters before pagination.
- `X-Page-Limit`: requested page size.
- `X-Page-Offset`: requested offset.

Invalid sort values, invalid date ranges, and out-of-range pagination values return HTTP 422.

## Current limitations and safety

- This is a local-development MVP, not a public production service.
- There is no authentication yet. Keep it bound to localhost; do not expose it to the public internet.
- Feed inspection is manual and restricted to an explicit hostname allowlist. It does not add or ingest a source.
- The response is read in streaming mode and capped at 2 MiB before XML parsing; Content-Length is checked early when supplied.
- Ingestion is manually triggered; automatic scheduling and cloud workers are not implemented yet.
- Only add feeds whose terms and access rules permit automated retrieval. The service does not bypass logins, paywalls, bot controls, or rate limits.
- Feed content is untrusted input and is never automatically published.
- No AI-generated summaries, event clustering, website publishing, social publishing, or desktop packaging exist yet.
