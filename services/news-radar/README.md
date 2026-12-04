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

On first run, open the dashboard and create the single local administrator account (username + password of at least 12 characters). Later visits require login. The session lasts 12 hours by default.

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

The interface is plain HTML/CSS/JavaScript with no frontend package installation or external JavaScript framework. Static assets are included in the Python package. The dashboard is intended for localhost use. Admin APIs require the single administrator session by default; public article pages remain accessible.

## Automatic ingestion scheduler

Automatic collection is optional and disabled by default. Configure the local `.env`:

```dotenv
DZ_NEWS_RADAR_AUTO_INGEST_ENABLED=true
DZ_NEWS_RADAR_AUTO_INGEST_INTERVAL_MINUTES=60
```

The interval is clamped to 15–1440 minutes. The scheduler runs in the FastAPI process, records every run in `ingestion_runs`, and only fetches enabled sources whose reuse policy is `link_only`, `summary_only`, or `licensed`. Unknown sources are always skipped. The dashboard shows the scheduler status and number of eligible sources.

- `GET /api/scheduler/status` reports enabled state, interval, eligible source count, and last run.
- Manual collection remains available through `POST /api/ingest`.
- Use a single Uvicorn worker when the scheduler is enabled; multiple worker processes would each start a scheduler loop.
- With no approved sources, scheduled runs check zero feeds and make no outbound requests.

## Source reuse permissions

New sources default to `reuse_policy=unknown`; the ingestion engine skips them until an operator records a permission basis.

- `unknown`: no feed retrieval.
- `link_only`: store basic metadata (title, URL, date); do not store RSS description/summary.
- `summary_only`: store the RSS summary excerpt and allow the optional AI assistant to use that excerpt.
- `licensed`: allow RSS metadata and summary use within the recorded permission scope.
- Promoting a source from unknown requires a permission note (at least 10 characters) and either a terms URL or permission reference.
- `GET /api/sources/{id}/permission-history` returns the audit trail.
- The dashboard lets an operator record or change a policy.
- A technical feed check is not legal permission. The TSA, Ennahar, and El Watan candidates remain unapproved until their terms or written permission are verified.

The system never downloads full article bodies.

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

## Editorial workspace and human review

The dashboard includes a manual editorial workflow. AI assistance is optional and disabled by default; all generated text remains a suggestion until a human editor saves and reviews it.

- `POST /api/drafts`: create a draft, optionally linked to an event.
- `GET /api/drafts` and `GET /api/drafts/{id}`: list and inspect drafts, source links, and review history.
- `PATCH /api/drafts/{id}`: edit drafts in `draft` or `needs_changes` state.
- `POST /api/drafts/{id}/sources`: link an ingested article as a source with an optional usage note.
- `DELETE /api/drafts/{id}/sources/{article_id}`: remove a source while the draft is editable.
- `POST /api/drafts/{id}/submit`: submit for review; at least one source link is required.
- `POST /api/drafts/{id}/review`: record `approved`, `rejected`, or `changes_requested`.

State flow: `draft → needs_review → approved/rejected`; a change request moves it to `needs_changes`, which can be edited and resubmitted. Review decisions are append-only in `editorial_reviews`. Before each edit, the previous title/body/type/language/status snapshot is saved in `editorial_draft_revisions` and returned by the draft detail API.

Approval is not publication. Publishing requires a separate explicit action in the Website Manager. Reviewer names are labels supplied by the local client; they are not a separate authenticated reviewer identity because this MVP has one administrator account and no role-based multi-user access.

## Local administrator account

- First-run setup creates exactly one local administrator account.
- Passwords are stored using scrypt; the browser receives an opaque random session cookie stored only as a hash in SQLite.
- Cookie flags: HttpOnly, SameSite=Strict, and Secure on HTTPS. Default session lifetime: 12 hours.
- Admin APIs and API docs require a valid session; public website APIs remain public.
- Five failed logins for a username within 15 minutes trigger a temporary 15-minute lockout.
- Change the password from the dashboard. If it is lost, run this command from the active virtual environment and service directory:
  `dz-news-radar-reset-password --username admin`
- The reset command prompts for a new password and revokes all existing sessions without deleting news or editorial data.
- No email recovery or multi-user roles exist. Keep the service local until the rest of the deployment security work is complete.

## Optional AI editorial assistant

Gemini assistance is disabled by default. To enable it, add a Gemini API key to the local `.env` and explicitly opt in:

```dotenv
DZ_NEWS_RADAR_AI_ENABLED=true
GEMINI_API_KEY=your_key_here
DZ_NEWS_RADAR_GEMINI_MODEL=gemini-3.8-flash
DZ_NEWS_RADAR_AI_FREE_TIER_DATA_CONSENT=true
DZ_NEWS_RADAR_AI_DAILY_LIMIT=20
```

Restart the service after changing the environment. The UI reads `GET /api/ai/status`; the key is never returned by that endpoint.

- `POST /api/ai/summarize`: proposes a summary and source-linked key points.
- `POST /api/ai/draft`: proposes a draft with claim-level source IDs and uncertainties.
- `GET /api/ai/runs`: shows usage metadata, not prompts or model outputs.

Safety and privacy boundaries:
- The free-tier data-use consent flag must be explicitly enabled; Google may use free-tier prompts to improve its products. Review the current Google terms before opting in.
- Only up to five selected articles' public feed metadata is sent: title, RSS summary excerpt, publisher name, date, and source URL.
- Full article bodies and unpublished editorial drafts are never sent.
- The assistant does not browse the web, retrieve paywalled text, or auto-publish.
- Suggestions are returned with `saved: false`; the editor must explicitly convert a draft suggestion into a draft, inspect citations, verify facts, and submit it for human review.
- A local daily request cap defaults to 20; provider quotas may be lower or change. No automatic retries are performed.
- The audit log stores model, task, counts, status, and lengths only; it does not store prompts or responses.

If AI is not configured, endpoints return a clear disabled/missing-key/consent error. Do not put the API key in source code or commit it to Git.

## Backups and restore

The dashboard has a local backup manager.

- `GET /api/backups`: list local backup files.
- `POST /api/backups`: create a consistent SQLite online backup using SQLite's backup API (works with WAL).
- `POST /api/backups/{filename}/restore`: restore a selected backup. The request must contain the exact confirmation string `RESTORE`.
- Before restore, the service creates a safety backup of the current database.
- The restored database is integrity-checked, schema initialization runs, and all administrator sessions are revoked so the operator must sign in again.
- Backup files are stored in a `backups` folder beside the SQLite database.

Backups are not encrypted and contain the full local database, including admin password hashes and unpublished editorial content. Keep the folder private and copy backups to secure offline storage. Do not commit backup files to Git. Automatic scheduling, retention, cloud backup, and encrypted backups are not implemented.

## Public website and manual publishing

- Public homepage: `/` redirects to `/site`.
- Public article page: `/news/{slug}`.
- `GET /api/public/articles` lists published articles only.
- `GET /api/public/articles/{slug}` returns a published article snapshot and its original source links.
- `GET /api/publications` lists admin publication records.
- `POST /api/publications` publishes a draft only when its editorial status is `approved`; a source link is mandatory.
- `POST /api/publications/{id}/unpublish` removes a post from public listings without deleting it.
- `POST /api/publications/{id}/republish` restores a withdrawn post.
- `GET /api/publications/{id}/logs` shows the publication audit trail.

Publication copies the approved draft into an immutable public snapshot. The public site never displays drafts, submitted reviews, rejected drafts, or unpublished posts. Publishing is an explicit editor action; there is no scheduler or automatic publication. Social publishing, SEO sitemap/RSS, author profiles, image management, and production hosting are not implemented yet.

## Event workspace (human-curated)

Events separate one developing story from the individual articles that cover it. Assignment and confirmation remain manual, but the dashboard can now suggest possible groups using title similarity.

- `GET /api/events`: list events with article counts and editor-marked independent-source counts.
- `GET /api/events/suggestions`: heuristic suggestions from unassigned article titles, distinct sources, and a configurable date window.
- `POST /api/events/accept-suggestion`: create an event from an editor-accepted group; every linked article starts as `context` until the editor classifies it.
- `POST /api/events`: create an event.
- `GET /api/events/{id}`: show the event and its linked articles in chronological order.
- `PATCH /api/events/{id}`: edit the title, summary, or status (`open`, `monitoring`, `closed`).
- `POST /api/events/{id}/articles`: attach an article and classify its relation as `independent`, `syndicated`, `official_statement`, or `context`.
- `DELETE /api/events/{id}/articles/{article_id}`: detach an article without deleting the article or event.

The suggestion algorithm compares title tokens only (Arabic/French/English stopword filtering, shared-token threshold, and a 72-hour default window); it does not use article bodies or AI. It is a discovery aid and can produce false positives or miss paraphrases. The editor must inspect every item and confirm the event. The independent-source count is editorial metadata, not an automated truth or credibility score. A source counts only when the editor marks one of its linked articles as an independent report; repeated articles from that same source count once. The dashboard includes an event workspace for creating events, linking articles, reviewing the evidence list, and updating event status.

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
- A single local admin account protects the dashboard and write APIs. Keep the admin service bound to localhost; do not expose it to the public internet until role management and deployment hardening are complete. Public pages expose published posts only.
- Feed inspection is manual and restricted to an explicit hostname allowlist. It does not add or ingest a source.
- The response is read in streaming mode and capped at 2 MiB before XML parsing; Content-Length is checked early when supplied.
- Ingestion is manually triggered; automatic scheduling and cloud workers are not implemented yet.
- Only add feeds whose terms and access rules permit automated retrieval. The service does not bypass logins, paywalls, bot controls, or rate limits.
- Feed content is untrusted input and is never automatically published.
- AI assistance is optional and source-bounded; automatic event clustering, social publishing, sitemap/RSS, and desktop packaging are not implemented.
