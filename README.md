# web-final · atlas. Scholarship Deadline Planner

CSS 225 · Team T11 · Handbook topic 12.

For the assessed demo, use [PostgreSQL setup](#start) and [verification](#verify). The [team rehearsal](docs/defence.md) includes the timed demo and individual questions. Local demonstration with FastAPI, SQLAlchemy 2, PostgreSQL, Alembic and a vanilla JavaScript client.

## Local preview with imported scholarships

With Python 3.12+ run these commands from the project directory. Skip the first command if .folio already contains a virtual environment.

```sh
python3 -m venv .folio
.folio/bin/python -m pip install -r requirements.txt
.folio/bin/python preview.py
```

Open http://127.0.0.1:8000. The SQLite preview adds discovery columns to older preview databases and loads scraper/opportunities.json once when no imported records exist. Only records with reliable deadlines enter the planner. To refresh from a newer export, stop the preview and run `.folio/bin/python preview.py --import-file .folio/opportunities.json`. Campus images are illustrations. The Upcoming deadlines filter includes unconfirmed and closed listings with future dates. Use the university link to verify current availability.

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

From the repository root after installing requirements, run `python -m scraper.run --dry-run --limit 10`. Run `alembic upgrade head` before using the updated API or database importer. Existing PostgreSQL data stays in place. The optional SQLite preview needs a fresh database if its schema predates migration 002.

## Start

Install Docker Desktop with Compose v2 and start Docker. From this directory run `sh setup.sh` in a terminal with OpenSSL. The first build needs internet access. Save the random coordinator password printed on first setup. Three fictional scholarships use dates relative to setup. Visit http://localhost:8000 and sign in as coordinator or register a student. API documentation is at /docs.

Setup generates local secrets in .env and applies migrations with `alembic upgrade head`. Keep .env private and retain it for the existing database volume. Stop with `docker compose down` and restart with `docker compose up -d`. Use `docker compose logs web` for startup errors. This configuration is for local coursework only.

## Verify

Run `docker compose exec web python -m pytest -q`. API tests migrate the separate folio_test database and create randomized test users there. Run `python3 test_rules.py` independently without packages.

1. Create a scholarship as coordinator. Enter one document per line including two required documents and one optional document.
2. In another browser profile register a student and save it. Check one required item and refresh. Check the other and verify Ready even without the optional item.
3. Register a second student in a separate profile. Verify an empty saved list and independent checkmarks after saving the same opportunity.
4. Add a required item as coordinator. Refresh the first student view and verify In progress. Delete the demo opportunity and verify removal from both profiles after refresh.

## Data model

```mermaid
erDiagram
    USERS {
        int id PK
        string username UK
        string digest
        string role
    }
    OPPORTUNITIES {
        int id PK
        int owner FK
        string title
        string description
        date deadline
        string import_key UK
        jsonb discovery
    }
    APPLICATIONS {
        int id PK
        int student FK
        int opportunity FK
        boolean started
    }
    CHECKLIST_ITEMS {
        int id PK
        int opportunity FK
        string label
        boolean mandatory
    }
    COMPLETED {
        int application PK,FK
        int item PK,FK
    }
    USERS ||--o{ OPPORTUNITIES : manages
    USERS ||--o{ APPLICATIONS : saves
    OPPORTUNITIES ||--o{ APPLICATIONS : attracts
    OPPORTUNITIES ||--o{ CHECKLIST_ITEMS : requires
    APPLICATIONS ||--o{ COMPLETED : records
    CHECKLIST_ITEMS ||--o{ COMPLETED : identifies
```

Only owners can edit their opportunities. Application uniqueness uses student and opportunity IDs. The completed table stores one row per checked item per application. The API verifies ownership and document membership. Readiness is calculated on read. A renamed document starts unchecked. Deleting an opportunity cascades to applications. Past dates remain visible for planning. Ready describes documents only. A board move to Ready opens the missing requirements. The server rejects incomplete moves with HTTP 409. A program with no confirmed mandatory items stays locked. Imported dates and document lists need verification against their university source.

### Reproducible checks

The GitLab CI job runs pytest on a disposable PostgreSQL service. Locally, use the Compose test command above. The test database must be named folio_test. To verify persistence, keep a second browser signed in, run `docker compose restart web`, wait for /docs to respond and reload My plan. The checkmarks should survive.

To import the bundled snapshot in Docker after setup, first identify the coordinator with `docker compose exec db psql -U postgres -d folio -c "SELECT id, username FROM users WHERE role='coordinator'"`. Set OWNER_ID to that numeric ID in your shell and run the following from the project root.

```sh
docker compose exec -T -e SCRAPER_OWNER_ID="$OWNER_ID" web python - <<'PY'
import json, os
from collections import Counter
from pathlib import Path
from scraper.repository import persist
from scraper.schemas import Award

awards = [Award.model_validate(row) for row in json.loads(Path("scraper/opportunities.json").read_text())]
stats = Counter()
persist(awards, int(os.environ["SCRAPER_OWNER_ID"]), stats)
print(stats)
PY
```

Use Edit preferences and All deadlines to see older imports. To refresh from the university websites, run `docker compose exec -T -e SCRAPER_OWNER_ID="$OWNER_ID" web python -m scraper.run --database`. The live collector requires network access.

## Contribution record

The evidence column reflects the available GitHub history. Confirm individual authorship and add each student's own GitLab merge request and peer review before submission.

| Member | Area for defence | Evidence available |
|---|---|---|
| Aizhamal Bozanbay | Frontend, board and integration | 3091947 and 1c7b4e8 |
| Saltanat Tugayeva | Scholarship collection and import | 59ad9fe and PR #1 |
| Olzhas Bekosken | Database, migrations and coordinator CRUD | Assigned area, individual contribution to verify |
| Sayat Yertay | Authentication and student applications | Assigned area, individual contribution to verify |

AI disclosure — Codex assisted with implementation, tests, debugging, documentation and defence preparation. The team should review generated changes, reproduce the tests and describe individual work accurately.
