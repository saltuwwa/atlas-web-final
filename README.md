# web-final · Folio Scholarship Deadline Planner

CSS225 topic 12. Local demonstration with FastAPI, SQLAlchemy 2, PostgreSQL, Alembic and a vanilla JavaScript client.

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
