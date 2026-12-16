#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
export PATH="$PWD/.folio/bin:/Applications/Postgres.app/Contents/Versions/latest/bin:$PATH"
if [ ! -x .folio/bin/uvicorn ]; then
  python3 -m venv .folio
  .folio/bin/python -m pip install -r requirements.txt
fi
if [ ! -e .env ]; then
  echo "JWT_SECRET=$(openssl rand -hex 40)" > .env
fi
export PGDATA="$PWD/.localdb" PGUSER=folio PGPORT=55439
export PGHOST="$PGDATA"
if [ ! -f "$PGDATA/PG_VERSION" ]; then
  initdb -U folio --locale=C -E UTF8 --auth-local=trust --auth-host=reject
fi
if ! pg_ctl status >/dev/null; then
  pg_ctl -l "$PGDATA/server.log" -o "-h '' -k '$PGDATA' -p $PGPORT" -w start
  trap 'pg_ctl -m fast stop' EXIT
fi
for name in folio folio_test; do
  if [ "$(psql -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname='$name'")" != 1 ]; then
    createdb "$name"
  fi
done
export DATABASE_URL=postgresql+psycopg:///folio
export TEST_DATABASE_URL=postgresql+psycopg:///folio_test
alembic -c db/alembic.ini upgrade head
if [ "${1:-}" = test ]; then
  python -m pytest -q
else
  python -m db.seed
  uvicorn main:app --host 127.0.0.1 --port 8000
fi
