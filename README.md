# web-final · atlas. Scholarship Deadline Planner

**Live:** https://atlas-planner-sdu.vercel.app (deployed from `main`)

### Deploying on Vercel

Set these Environment Variables for Production before deploying, then redeploy:

- `DATABASE_URL`: the Neon or other PostgreSQL URL. `postgres://` and `postgresql://` are accepted.
- `JWT_SECRET`: a random string of at least 32 characters.
- `SCOUT_LLM_ENABLED=false` unless Bedrock credentials are configured.

Without `DATABASE_URL` or `JWT_SECRET` the app cannot start and every page returns `500 FUNCTION_INVOCATION_FAILED`.
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (and `PUBLIC_URL` if needed) to turn on Google sign-in and Google Calendar.

Apply the schema once from a machine that can reach the database: `DATABASE_URL=... python -m alembic -c db/alembic.ini upgrade head`. Run it again after every new migration, before the new code is deployed.

CSS225 topic 12. Local demonstration with FastAPI, SQLAlchemy 2, PostgreSQL, Alembic and a vanilla JavaScript client.

## Project layout

| Folder | Contents |
|---|---|
| `main.py` | Builds the FastAPI app and serves `web/` (entry point for Uvicorn, Docker and Vercel) |
| `api/` | HTTP endpoints: `auth.py`, `planner.py`, `google.py`, plus `services.py`, `schemas.py`, `readiness.py` |
| `db/` | `models.py`, Alembic (`alembic.ini`, `migrations/`), `seed.py`, `preview.py`, `init.sql` |
| `scout/` | The Atlas agent |
| `scraper/` | Scholarship page collection and import |
| `web/` | HTML, CSS and vanilla JavaScript client |
| `tests/` | pytest suite (`pytest.ini` in the root), browser test, scraper fixtures |
| `deploy/` | `Dockerfile`, `setup.sh` (Docker), `start.sh` (local); `compose.yaml` stays in the root |
| `docs/` | Defence guide, test results, screenshots, specs |

## Atlas personal agent

Every student gets a persistent agent. Atlas learns the student's goal in a short conversational onboarding, stores a
confirmed profile and research goals in PostgreSQL, and keeps comparing the shared verified catalogue with that profile
in the background. Each run follows an explicit, logged lifecycle (context → goals → gaps → plan → tool selection →
execution → verification → memory → recommendations → brief → schedule). Amazon Bedrock may *propose* a plan; Python
validates every action against a read-only tool registry. Without Bedrock the same run uses labelled local rules, and
all planner features keep working.

- **Defence guide (Russian), architecture, ER diagram, memory, Bedrock setup, scheduling, data quality, costs,
  limitations, demo plan and rubric audit:** [docs/ATLAS_RU.md](docs/ATLAS_RU.md)
- Test results: [docs/test-results.txt](docs/test-results.txt) · Screenshots: [docs/screenshots](docs/screenshots)
- Background runs: `python -m scout.run --all` (or the `scheduler` service in `compose.yaml`); `--dry-run`, `--user`,
  `--mission`, `--no-llm`, `--seed` are also available.

## Calendar and Google

The Calendar tab shows every saved scholarship's deadline and the day to start each unfinished document, in a month
grid and in a list grouped by how soon each item is due. Students can also sign in with Google, and add events to their
Google Calendar one at a time or all at once. Atlas updates or removes those events when dates change, the next time the
student opens Atlas. Google is optional: without credentials the Continue with Google button and the Google Calendar
buttons are hidden, and the calendar itself still works.

- Credentials: `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, else `credentials.json` in the project root (gitignored
  and dockerignored) or the file named by `GOOGLE_CREDENTIALS_FILE`. `PUBLIC_URL` fixes the redirect host if needed.
  Redirect URI to register: `<host>/api/auth/google/callback`.
- Docker: the image never contains `credentials.json`, so add the two variables to `.env` yourself, then
  `docker compose up -d --build` (migration `google01` runs on start).
- Endpoints: `GET /api/config`, `GET /api/auth/google/login`, `GET /api/auth/google/callback`,
  `POST /api/google/connect`, `DELETE /api/google`, `GET /api/calendar`, `POST /api/calendar/google` (up to 25 keys),
  `POST /api/calendar/google/sync`, `DELETE /api/calendar/google/{key}`.
- Refresh tokens are encrypted with a key derived from `JWT_SECRET`; the only scope requested is `calendar.events`.
- Privacy policy for the Google consent screen: `web/privacy.html`, served at `/privacy.html` and linked from the landing page footer.
- Design and decisions: [docs/superpowers/specs/2026-12-16-google-calendar-design.md](docs/superpowers/specs/2026-12-16-google-calendar-design.md)

Deployment checklist (Vercel):

1. Apply the Alembic revision `google01` to the production database (`alembic -c db/alembic.ini upgrade head` with its `DATABASE_URL`).
2. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (and `PUBLIC_URL` if the host differs) in the Vercel project.
3. Merge or redeploy, then repeat the manual Google test on the deployed site.

## Local preview with imported scholarships

With Python 3.12+ run these commands from the project directory. Skip the first command if .folio already contains a virtual environment.

```sh
python3 -m venv .folio
.folio/bin/python -m pip install -r requirements.txt
.folio/bin/python -m db.preview
```

Open http://127.0.0.1:8000. The SQLite preview adds discovery columns to older preview databases and loads scraper/opportunities.json once when no imported records exist. Only records with reliable deadlines enter the planner. To refresh from a newer export, stop the preview and run `.folio/bin/python -m db.preview --import-file .folio/opportunities.json`. Campus images are illustrations. The Upcoming deadlines filter includes unconfirmed and closed listings with future dates. Use the university link to verify current availability.

## Scholarship discovery

The independent Python 3.12 collector reads two public university catalogues. It checks robots.txt, follows detail links, validates each opportunity with Pydantic and exports JSON. PostgreSQL writes require an explicit flag. See the [Russian setup, source audit and defence guide](scraper/README.md) and [validated university sample](scraper/opportunities.json).

### Scraper architecture

The collector runs independently of FastAPI. Each university has its own parser in [sources](scraper/sources). Both parsers use the same two stages and return the same validated records.

```mermaid
flowchart TD
    Start["Cron or manual CLI"] --> Run["run.py · lock and select sources"]
    Run --> Fetch["fetcher.py · robots.txt, HTTPX, retries, BeautifulSoup"]
    Fetch --> List["1. listing() · titles, source IDs and detail URLs"]
    List -->|Next page, up to 3 pages| Fetch
    List -->|Each detail URL| Page["fetcher.py · fetch detail HTML"]
    Page --> Detail["2. detail() · Sydney or Auckland parser"]
    Detail --> Docs["documents.py · requirements and original text"]
    Detail --> Normalize["normalizer.py · URLs, dates and text"]
    Docs --> Validate["schemas.py · Pydantic Award"]
    Normalize --> Validate
    Validate --> Match["repository.py · match source, title and cycle"]
    Match --> Export["JSON export"]
    Match -->|--database| Merge["Compare with previous source snapshot"]
    Merge -->|Confirmed deadline| DB[("PostgreSQL · opportunities and JSONB history")]
    DB --> API["FastAPI · student planner"]
    Validate -.-> Matcher["matcher.py · optional profile evaluation"]
```

**Example.** The [Auckland parser](scraper/sources/auckland.py) discovers a scholarship link in the catalogue, then reads `data-scholarship-closing-date` on the detail page. The [Sydney parser](scraper/sources/sydney.py) checks the detail title against the listing and reads a highlights table or labelled text blocks. A mismatched page is rejected and logged.

**What happens on the next run?** [The repository](scraper/repository.py) compares each import with its last successful snapshot. It records confirmed changes with old and new values, preserves coordinator corrections and creates checklist items only on the first import. A missing date cannot erase a known deadline. New opportunities without a single confirmed date remain available in JSON for review.

From the repository root after installing requirements, run `python -m scraper.run --dry-run --limit 10`. Run `alembic -c db/alembic.ini upgrade head` before using the updated API or database importer. Existing PostgreSQL data stays in place. The optional SQLite preview needs a fresh database if its schema predates migration 002.

## Start

Install Docker Desktop with Compose v2 and start Docker. From this directory run `sh deploy/setup.sh` in a terminal with OpenSSL. The first build needs internet access. Save the random coordinator password printed on first setup. Three fictional scholarships use dates relative to setup. Visit http://localhost:8000 and sign in as coordinator or register a student. API documentation is at /docs.

Setup generates local secrets in .env and applies migrations with `alembic -c db/alembic.ini upgrade head`. Keep .env private and retain it for the existing database volume. Stop with `docker compose down` and restart with `docker compose up -d`. Use `docker compose logs web` for startup errors. This configuration is for local coursework only.

## Verify

Run `docker compose build web && docker compose run --rm -T web python -m pytest -q` (the image holds the code from its last build). API tests migrate the separate folio_test database and create randomized test users there. Run `python3 tests/test_rules.py` independently without packages.

1. Create a scholarship as coordinator. Enter one document per line including two required documents and one optional document.
2. In another browser profile register a student and save it. Check one required item and refresh. Check the other and verify Ready even without the optional item.
3. Register a second student in a separate profile. Verify an empty saved list and independent checkmarks after saving the same opportunity.
4. Add a required item as coordinator. Refresh the first student view and verify In progress. Delete the demo opportunity and verify removal from both profiles after refresh.

## Data model

```mermaid
erDiagram
    USERS ||--o{ OPPORTUNITIES : manages
    USERS ||--o{ APPLICATIONS : saves
    OPPORTUNITIES ||--o{ APPLICATIONS : attracts
    OPPORTUNITIES ||--|{ CHECKLIST_ITEMS : requires
    APPLICATIONS ||--o{ COMPLETED : records
    CHECKLIST_ITEMS ||--o{ COMPLETED : identifies
```

Only owners can edit their opportunities. Application uniqueness uses student and opportunity IDs. The completed table stores one row per checked item per application. The API verifies ownership and document membership. Readiness is calculated on read. A renamed document starts unchecked. Deleting an opportunity cascades to applications. Past dates remain visible for planning. Ready describes documents only. No submissions, uploads, feeds or eligibility predictions.

## Contribution record

| Area | Contributor | Evidence |
|---|---|---|
| API and accounts | Unassigned | Pending |
| Database and migrations | Unassigned | Pending |
| Interface | Unassigned | Pending |
| Tests and documentation | Unassigned | Pending |

AI disclosure — Codex generated the implementation, tests and documentation. Record actual team work and GitLab merge requests before submission.
