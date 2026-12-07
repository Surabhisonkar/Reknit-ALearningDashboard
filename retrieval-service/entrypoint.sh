#!/bin/sh
# Container entrypoint: apply database migrations, then serve.
#
# Running migrations on startup is a deliberate simplification for a single instance. With
# several replicas, run `alembic upgrade head` once as a separate release step instead.
set -eu

echo "applying database migrations"
attempts=0
max_attempts="${MIGRATION_ATTEMPTS:-15}"
until alembic upgrade head; do
  attempts=$((attempts + 1))
  if [ "$attempts" -ge "$max_attempts" ]; then
    echo "migrations still failing after $attempts attempts; giving up" >&2
    exit 1
  fi
  echo "database not ready or migration failed (attempt $attempts/$max_attempts); retrying in 2s" >&2
  sleep 2
done

echo "migrations applied; starting server"

# One worker: the service is a thin layer over PostgreSQL, which does the heavy lifting.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
