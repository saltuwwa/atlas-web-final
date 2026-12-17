---
name: new-migration
description: Add an Alembic revision for a schema change, chained from the current head, with the model, the SQLite preview and the tests kept in step.
disable-model-invocation: true
argument-hint: <what changes in the schema>
---

# New migration

Schema change requested: $ARGUMENTS

Committed revisions in `db/migrations/versions/` are frozen; a hook blocks edits to them. Every schema change is a new revision.

## 1. Find the head

Read `revision` and `down_revision` in every file under `db/migrations/versions/`. The head is the revision no other file names as its `down_revision` (at the time of writing: `auth01`, after `001 → 002 → 003 → scout01 → google01 → name01`). There must be exactly one.

## 2. Change the model first

- Core tables live in `db/models.py`. Unlike the compact files it is spaced: `name = Column(String, nullable=False)`. Match the lines around your change.
- `scout_*` tables live in `scout/db.py` (black style). Use its `payload` and `stamp` helpers for JSON and timestamps.

## 3. Write the revision

- ID: a short lowercase slug of area plus number, like the latest one (`scout01` → `scout02`, or `board01` for a planner change). File name `<id>_<slug>.py`.
- With a database at head available: `alembic -c db/alembic.ini revision --autogenerate --rev-id <id> -m "<slug>"`, then read the result and remove anything unrelated. Without one, write the file by hand in the same shape as `db/migrations/versions/board.py`.
- `down_revision` is the head from step 1.
- Always write a working `downgrade()` that undoes `upgrade()` in reverse order.
- A NOT NULL column added to an existing table needs a `server_default`.
- JSON columns: `sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")`.
- Name constraints and indexes explicitly so `downgrade()` can drop them.

## 4. Mirror it in the SQLite preview

`db/preview.py` uses `Base.metadata.create_all`, which creates new tables but never alters existing ones. For a new column or index on an existing table, add a guarded patch to `prepare_preview()` in SQLite syntax, following the three already there:

```python
if "<column>" not in columns:
    conn.exec_driver_sql("ALTER TABLE <table> ADD COLUMN <column> <TYPE>")
```

A brand-new table needs nothing here.

## 5. Apply and test

A new revision is tried on `folio_test` only. Alembic follows `DATABASE_URL` (`db/migrations/env.py` uses `db.models.engine`), and in both setups that is `folio`, the real data. The usual start-up paths all run `alembic upgrade head` there first: `sh deploy/start.sh`, `sh deploy/start.sh test`, and the `web` container every time it starts (`sh deploy/setup.sh`, `docker compose up`). Do not use any of them to try a revision that has not passed yet. The pytest suite itself is safe: `tests/test_api.py` points `DATABASE_URL` at `folio_test` and upgrades that database to head.

**Docker** (stack is up). The containers run the code copied into the image at its last build, not the working tree, so build first. `docker compose run` starts a one-off container without the start-up command, so `folio` is not migrated:

```sh
docker compose build web
docker compose run --rm -T web python -m pytest -q
docker compose run --rm -T web sh -c 'export DATABASE_URL="$TEST_DATABASE_URL"
  [ "$(python -c "from db.models import engine; print(engine.url.database)")" = folio_test ] || exit 1
  alembic -c db/alembic.ini downgrade -1 && alembic -c db/alembic.ini upgrade head'
```

The rebuilt image is what the next `docker compose up` or `sh deploy/setup.sh` starts, and that start applies the revision to `folio`. Leave that step to the user.

**Local** (Postgres.app, with `.localdb` already created by an earlier `sh deploy/start.sh`). Same server settings as `deploy/start.sh`, but both URLs point at `folio_test`:

```sh
sh <<'EOF'
set -eu
export PATH="$PWD/.folio/bin:/Applications/Postgres.app/Contents/Versions/latest/bin:$PATH"
export PGDATA="$PWD/.localdb" PGUSER=folio PGPORT=55439
export PGHOST="$PGDATA"
export DATABASE_URL=postgresql+psycopg:///folio_test TEST_DATABASE_URL=postgresql+psycopg:///folio_test
if ! pg_ctl status >/dev/null; then
  pg_ctl -l "$PGDATA/server.log" -o "-h '' -k '$PGDATA' -p $PGPORT" -w start
  trap 'pg_ctl -m fast stop' EXIT
fi
python -m pytest -q
alembic -c db/alembic.ini downgrade -1
alembic -c db/alembic.ini upgrade head
EOF
```

- The round trip (`downgrade -1`, then `upgrade head`) is part of the check, on `folio_test` only. Never run a downgrade against `folio` or any database with real data without the user saying so.
- If no PostgreSQL is available, say that the revision is unverified instead of claiming it works.

## 6. Finish

- Add or extend a test that uses the new column or table.
- If `README.md` or `docs/ATLAS_RU.md` describe the affected tables (ER diagram, memory, data model), update them; `docs/ATLAS_RU.md` stays in Russian.
- Report the new revision id, its parent, and whether upgrade and downgrade were actually run. Do not commit.
