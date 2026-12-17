<p align="center">
  <img src="docs/screenshots/hero.jpg" alt="atlas. on desktop and mobile: the landing page and a student's Today screen" width="100%">
</p>

<h1 align="center">atlas.</h1>

<p align="center">
  <b>Scholarships, organised.</b><br>
  Tell Atlas where you want to go. It keeps looking for ways to get you there.
</p>

<p align="center">
  <a href="https://atlas-planner-sdu.vercel.app"><b>Open the live app →</b></a>
  &nbsp;·&nbsp; CSS225 Web Programming, topic 12: Scholarship Deadline Planner &nbsp;·&nbsp; Team T11, SDU University
</p>

---

## What is atlas.?

Students who want to study or do research abroad lose weeks to the same three problems:

1. **Scholarships are scattered** over dozens of university websites, each with its own format.
2. **Dates go stale.** Blog posts and aggregators repeat last year's deadlines, so a "great match" may already be closed.
3. **Documents pile up.** Transcript, CV, letters, test scores: it is hard to know what is still missing and whether you are ready to apply.

**atlas.** is a scholarship planner with a personal agent. Students describe what they want in plain words. Atlas
searches official university pages, checks every match against the student's profile, keeps every fact tied to a quote
from the official page, and walks each application to **Ready** with a document checklist and a Kanban board.

It is built for two roles:

- **Students** looking for scholarships, summer research programmes and internships abroad.
- **Coordinators** (an international office or career centre) who publish opportunities and their required documents.

## A quick tour

### 1. Say what you want, like you would to a friend

<img src="docs/screenshots/understood.jpg" alt="Atlas shows how it understood the goal: research programmes in computer vision in Japan or Switzerland, summer 2027, funded" width="100%">

The student writes one sentence in their own words. Atlas shows exactly what it understood, asks two optional
questions for eligibility, and only starts searching after the student confirms.

### 2. Today: a plan, not a feed

<img src="docs/screenshots/today.jpg" alt="Today screen with a greeting, the agent status and a three-step plan with Save buttons" width="100%">

Each morning Atlas suggests up to three concrete next steps: the document to start, the deadline that is closing, the
profile fact that would unlock an eligibility check, or the best match to save. Every step has its own button.

### 3. Live check against the official page

<img src="docs/screenshots/live-check.jpg" alt="An opened match: conditions to check and a green live check saying 11 of 11 saved facts are still on the official page" width="100%">

When a match is opened, Atlas re-reads the official page on the spot and confirms that the saved facts are still there
word for word. If the page now says applications are closed, the match is marked **Closed** and leaves the
recommendations.

### 4. Ask Atlas

<img src="docs/screenshots/ask.jpg" alt="Ask Atlas answering 'What should I do this week?' with a short reply and three action steps" width="100%">

Ask in your own language. With the AI turned on, Atlas answers briefly using only the student's own profile, matches and
deadlines, and puts the clickable next steps underneath. Without AI the same steps come from local rules.

### 5. Find professors who work on your topic

<img src="docs/screenshots/professors.jpg" alt="Professors at ETH Zurich publishing on computer vision, with recent papers and a draft first email" width="100%">

Pick a university and a topic. Atlas lists senior researchers who published on it there in the last three years, from
the open scholarly index [OpenAlex](https://openalex.org), with their recent papers. *Write a first email* drafts a
message that cites a real paper and leaves a gap for the student's own sentence. Atlas never sends anything.

### 6. Every application, all the way to Ready

<img src="docs/screenshots/ready.jpg" alt="My plan as a Kanban board with Not started, In progress and Ready columns" width="100%">

Saved programmes get a document checklist. An application is **Ready** only when every required document is checked.
The board works with drag and drop, and with a keyboard-friendly status menu. The **Calendar** tab shows deadlines and
the day to start each document, and can add them to Google Calendar.

### Mobile and dark mode

<p>
  <img src="docs/screenshots/today-mobile.jpg" alt="Today on a phone" width="28%">
  &nbsp;
  <img src="docs/screenshots/today-dark.jpg" alt="Today in dark mode" width="68%">
</p>

## Why you can trust it

- **The official page is the source of truth.** Every deadline and requirement is stored with an exact quote from the
  university page. If a page changes and the quote is gone, the record is not created or is flagged for checking.
- **AI is optional.** Sign-in, the catalogue, checklists, the board and readiness all work without a language model. The
  interface says when an answer came from the AI and when it came from local rules.
- **The agent can only read.** Atlas cannot send email, submit an application, upload documents or delete data: it has
  no such tools. Anything that changes the profile is a proposal the student confirms.
- **Private by default.** Each student's data is reachable only by that student; another user's records answer 404.

---

# Technical documentation

## Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, vanilla JavaScript (ES modules), Fetch API, no framework |
| Backend | Python, FastAPI, Pydantic v2 |
| Database | PostgreSQL, SQLAlchemy 2, Alembic |
| Security | Argon2 password hashes, JWT (HS256) bearer tokens, role and ownership checks |
| Data collection | HTTPX, BeautifulSoup, robots.txt |
| AI (optional) | Amazon Bedrock or Vercel AI Gateway, off unless `SCOUT_LLM_ENABLED`, with a daily budget |
| Research data | OpenAlex API for the Professors search |
| Tests | pytest on a separate `folio_test` database, a Playwright browser scenario |
| Deployment | Docker Compose locally, Vercel with Supabase PostgreSQL in production |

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

## Start

Install Docker Desktop with Compose v2 and start Docker. From this directory run `sh deploy/setup.sh` in a terminal with OpenSSL. The first build needs internet access. Save the random coordinator password printed on first setup. Three fictional scholarships use dates relative to setup. Visit http://localhost:8000 and sign in as coordinator or register a student. API documentation is at /docs.

Setup generates local secrets in .env and applies migrations with `alembic -c db/alembic.ini upgrade head`. Keep .env private and retain it for the existing database volume. Stop with `docker compose down` and restart with `docker compose up -d`. Use `docker compose logs web` for startup errors. This configuration is for local coursework only.

On Vercel the app reads `DATABASE_URL`, or `POSTGRES_URL` from the Supabase integration when `DATABASE_URL` is unset
(the `supa=` parameter is dropped and prepared statements are off on the transaction pooler, port 6543). It also needs
`JWT_SECRET`, and `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` for Google. Apply migrations before deploying new code,
from a machine that can reach the database, with the direct URL (`POSTGRES_URL_NON_POOLING`, port 5432):
`DATABASE_URL=... python -m alembic -c db/alembic.ini upgrade head`.

## Verify

Run `docker compose build web && docker compose run --rm -T web python -m pytest -q` (the image holds the code from its last build). API tests migrate the separate folio_test database and create randomized test users there. Run `python3 tests/test_rules.py` independently without packages. Recorded results: [docs/test-results.txt](docs/test-results.txt).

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

## Account security and withdrawal

Migration `auth01` adds `users.token_version`, the `login_attempts` table and `applications.withdrawn_at`.

- **Change password** `PUT /api/account/password` with `{"current": "...", "new": "..."}`. Argon2 verifies the current password and hashes the new one. The token version increases, so every older JWT returns 401. The response carries a new token for the current tab. A wrong current password returns 400 and counts toward the lockout.
- **Login lockout** Five consecutive failures lock the username for 15 minutes with 429. A successful login resets the counter. Attempts are keyed by username, so unknown usernames lock the same way and reveal nothing. The attempt row is read `FOR UPDATE`, so concurrent requests cannot lose a failure.
- **Withdraw application** `DELETE /api/applications/{aid}` sets `withdrawn_at` instead of deleting. Checklist rows stay. Withdrawn applications leave the planner, Atlas and the calendar, and checklist or board changes return 409. A second withdrawal returns 409, and another student gets 404. Saving the program again restores the application with its checklist.

## Atlas personal agent

Every student gets a persistent agent. Atlas learns the student's goal in a short conversational onboarding, stores a
confirmed profile and research goals in PostgreSQL, and keeps comparing the shared verified catalogue with that profile
in the background. Each run follows an explicit, logged lifecycle (context → goals → gaps → plan → tool selection →
execution → verification → memory → recommendations → brief → schedule). A language model may *propose* a plan; Python
validates every action against a read-only tool registry. Without a model the same run uses labelled local rules, and
all planner features keep working.

- **Today** builds up to three next steps deterministically (urgent deadlines, preparation tasks, missing profile facts,
  best unsaved matches). **Ask Atlas** adds a short model reply grounded only in the student's own data when the model is on.
- **Live check:** `POST /api/opportunities/{id}/verify` re-reads the approved official URL (robots.txt respected),
  confirms each stored quote is still on the page and detects closed or open wording. Closed matches leave Today.
- **Professors:** `GET /api/scout/professors?institution=&topic=` searches OpenAlex for recent papers on the topic at that
  university and keeps senior researchers (h-index 15 or more) whose last known affiliation is still there.
- **Defence guide (Russian), architecture, ER diagram, memory, Bedrock setup, scheduling, data quality, costs,
  limitations, demo plan and rubric audit:** [docs/ATLAS_RU.md](docs/ATLAS_RU.md)
- Screenshots: [docs/screenshots](docs/screenshots)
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

## Local preview with imported scholarships

With Python 3.12+ run these commands from the project directory. Skip the first command if .folio already contains a virtual environment.

```sh
python3 -m venv .folio
.folio/bin/python -m pip install -r requirements.txt
.folio/bin/python -m db.preview
```

Open http://127.0.0.1:8000. The SQLite preview adds discovery columns to older preview databases and loads scraper/opportunities.json once when no imported records exist. Only records with reliable deadlines enter the planner. To refresh from a newer export, stop the preview and run `.folio/bin/python -m db.preview --import-file .folio/opportunities.json`. Campus images are illustrations. The Upcoming deadlines filter includes unconfirmed and closed listings with future dates. Use the university link to verify current availability.

## Deploying on Vercel

**Live:** https://atlas-planner-sdu.vercel.app (deployed automatically from `main`).

Set these Environment Variables for Production before deploying, then redeploy:

- `DATABASE_URL`: the Neon or other PostgreSQL URL. `postgres://` and `postgresql://` are accepted.
- `JWT_SECRET`: a random string of at least 32 characters.
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (and `PUBLIC_URL` if needed) to turn on Google sign-in and Google Calendar.
- AI through the Vercel AI Gateway (optional): `SCOUT_LLM_ENABLED=true`, `SCOUT_LLM_PROVIDER=gateway`,
  `SCOUT_GATEWAY_MODEL` (for example `openai/gpt-4.1-mini`), `SCOUT_INPUT_USD_PER_M`, `SCOUT_OUTPUT_USD_PER_M`,
  `SCOUT_DAILY_BUDGET_USD` and `SCOUT_DAILY_CALL_LIMIT`. On Vercel the request's OIDC token authenticates the gateway, so no
  key is stored. Leave `SCOUT_LLM_ENABLED=false` to run on local rules only.
- `OPENALEX_API_KEY` (optional): a free OpenAlex key for a larger daily budget in the Professors search.

Without `DATABASE_URL` or `JWT_SECRET` the app cannot start and every page returns `500 FUNCTION_INVOCATION_FAILED`.

Apply the schema once from a machine that can reach the database: `DATABASE_URL=... python -m alembic -c db/alembic.ini upgrade head`. Run it again after every new migration, before the new code is deployed (for example `google01`, otherwise sign-up fails with a missing `users.email` column).

## Contribution record

| Area | Contributor | Evidence |
|---|---|---|
| API and accounts | Unassigned | Pending |
| Database and migrations | Unassigned | Pending |
| Interface | Unassigned | Pending |
| Tests and documentation | Unassigned | Pending |

AI disclosure — Codex generated the implementation, tests and documentation. Record actual team work and GitLab merge requests before submission.
