---
name: new-migration
description: Add an Alembic revision for a schema change, chained from the current head, with the model, the SQLite preview and the tests kept in step.
disable-model-invocation: true
argument-hint: <what changes in the schema>
---

# New migration

Schema change requested: $ARGUMENTS

Committed revisions in `migrations/versions/` are frozen; a hook blocks edits to them. Every schema change is a new revision.

## 1. Find the head

Read `revision` and `down_revision` in every file under `migrations/versions/`. The head is the revision no other file names as its `down_revision` (at the time of writing: `scout01`, after `001 → 002 → 003`). There must be exactly one.

## 2. Change the model first

- Core tables live in `models.py` (compact style: `a=b`, no type hints).
- `scout_*` tables live in `scout/db.py` (black style). Use its `payload` and `stamp` helpers for JSON and timestamps.

## 3. Write the revision

- ID: a short lowercase slug of area plus number, like the latest one (`scout01` → `scout02`, or `board01` for a planner change). File name `<id>_<slug>.py`.
- With a database at head available: `alembic revision --autogenerate --rev-id <id> -m "<slug>"`, then read the result and remove anything unrelated. Without one, write the file by hand in the same shape as `migrations/versions/board.py`.
- `down_revision` is the head from step 1.
- Always write a working `downgrade()` that undoes `upgrade()` in reverse order.
- A NOT NULL column added to an existing table needs a `server_default`.
- JSON columns: `sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")`.
- Name constraints and indexes explicitly so `downgrade()` can drop them.

## 4. Mirror it in the SQLite preview

`preview.py` uses `Base.metadata.create_all`, which creates new tables but never alters existing ones. For a new column or index on an existing table, add a guarded patch to `prepare_preview()` in SQLite syntax, following the three already there:

```python
if "<column>" not in columns:
    conn.exec_driver_sql("ALTER TABLE <table> ADD COLUMN <column> <TYPE>")
```

A brand-new table needs nothing here.

## 5. Apply and test

- `sh start.sh test` (or `docker compose exec web python -m pytest -q`) runs `alembic upgrade head` and the suite against `folio_test`.
- Check the round trip on `folio_test` only: `alembic downgrade -1` then `alembic upgrade head`. Never run a downgrade against `folio` or any database with real data without the user saying so.
- If no PostgreSQL is available, say that the revision is unverified instead of claiming it works.

## 6. Finish

- Add or extend a test that uses the new column or table.
- If `README.md` or `docs/ATLAS_RU.md` describe the affected tables (ER diagram, memory, data model), update them; `docs/ATLAS_RU.md` stays in Russian.
- Report the new revision id, its parent, and whether upgrade and downgrade were actually run. Do not commit.
