---
name: verify
description: Run the full test suite (pytest against folio_test, plus tests/test_rules.py) and regenerate docs/test-results.txt from the real output.
disable-model-invocation: true
---

# Verify

Run every test and refresh the recorded evidence in `docs/test-results.txt`. The file is graded, so it may only ever contain output from a run that just happened.

## 1. Pick the environment

Check in this order and use the first that works:

1. **Docker** — `docker compose ps --status running` lists `db`:
   `docker compose build web`, then `docker compose run --rm -T web python -m pytest -v`
   (The running `web` container holds the code copied into the image at its last build, so `docker compose exec web …` would record a run of old code. Building and using a one-off container tests the working tree without restarting the app or migrating `folio`. If the build fails, treat it as a failed run. The new image is what the next `docker compose up` starts.)
2. **Local** — `/Applications/Postgres.app` exists:
   `PYTEST_ADDOPTS=-vv sh deploy/start.sh test`
   (`deploy/start.sh` starts PostgreSQL, migrates and passes `-q`; `-vv` nets out to `-v` output.)

If neither is available, stop and tell the user what to start (`sh deploy/setup.sh` or Postgres.app). Do not touch `docs/test-results.txt`.

Never set `TEST_DATABASE_URL` to anything but a database named `folio_test`.

## 2. Run the rules test on its own

`python3 tests/test_rules.py` — it must pass without any packages installed.

## 3. If anything failed

Report the failing tests with their errors and stop. Leave `docs/test-results.txt` as it is. Do not change tests, skip them or retry until green unless the user asks for a fix.

## 4. If everything passed, rewrite docs/test-results.txt

Format, exactly:

```
# pytest -v · <UTC time> · PostgreSQL <major> (folio_test) · Python <x.y.z>
tests/test_api.py::test_register PASSED
...one line per test, in pytest's order, without the trailing [ NN%]...
==================== 50 passed, 8 subtests passed in 7.99s ====================
```

- UTC time: `date -u +%Y-%m-%dT%H:%MZ`
- Versions come from the environment that ran the tests, not from the old file:
  - Docker: `docker compose run --rm -T web python --version` and `docker compose exec -T db psql -U postgres -Atc 'show server_version'`
  - Local: `.folio/bin/python --version` and `/Applications/Postgres.app/Contents/Versions/latest/bin/postgres --version`
- Drop pytest's session header, warnings and blank lines. Keep the final summary line as pytest printed it.

## 5. Check the numbers quoted elsewhere

If the totals or the PostgreSQL / Python versions differ from the previous file, find every place that quotes them (`README.md`, `docs/ATLAS_RU.md` — search for `passed`, `pytest`, `PostgreSQL`) and update them to match, keeping `docs/ATLAS_RU.md` in Russian.

## 6. Report

State which environment ran, the totals, and which files changed. Do not commit.
