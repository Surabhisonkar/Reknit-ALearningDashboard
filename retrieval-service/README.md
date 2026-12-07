# Reknit retrieval service

A small FastAPI service that answers one question for Reknit: *which of this user's concepts
are most similar to this one?* It stores concept embeddings in PostgreSQL with
[pgvector](https://github.com/pgvector/pgvector) and runs the cosine-distance search in SQL.

MySQL (the Spring Boot backend) stays the source of truth for users, concepts, titles and
summaries. This service holds only `concept_id, user_id, embedding, embedding_model` and
timestamps, and never calls an AI provider. Spring Boot sends it vectors and gets ids back.

## Try it in a minute

Requires Docker with Compose v2. No AWS account, no MySQL.

```bash
cd retrieval-service
python scripts/init_env.py             # creates .env with generated secrets (never overwrites)
docker compose up --build -d
docker compose ps                      # db and api should both become "healthy"
python scripts/smoke.py                # end-to-end check, cleans up after itself
python scripts/seed.py                 # demo data: prints what is related to what
```

Then open <http://localhost:8000/docs> (Swagger UI; click **Authorize** and paste the
`SERVICE_API_KEY` from `.env`).

Before the first start, set `EMBEDDING_DIM` in `.env` to the length of your real vectors
(`SELECT JSON_LENGTH(embedding) FROM concept_embeddings LIMIT 1;` in MySQL). The default is
3072. The column is created with exactly that size on first start.

On Windows PowerShell the commands are identical; the scripts use only the Python standard
library. Stop with `docker compose down` (add `-v` to delete the data).

## API

All `/v1` routes require the header `X-Service-Key: <SERVICE_API_KEY>`.

| Route | Purpose |
|---|---|
| `PUT /v1/concepts/{id}/embedding` | Idempotent upsert of one concept's vector. 409 if the id belongs to another user; 422 for a wrong length, non-finite values, a zero vector or an unexpected model |
| `POST /v1/related` | `{concept_id, user_id, top_k, max_distance}` returns `{source_indexed, results: [{concept_id, distance}]}`, nearest first. `source_indexed: false` means "not indexed yet", which is different from "nothing related" |
| `DELETE /v1/concepts/{id}?user_id=` | Idempotent, scoped to the owner |
| `DELETE /v1/users/{id}` | Removes all of a user's vectors (account purge) |
| `GET /v1/users/{id}/concepts` | Keyset-paginated ids, for reconciling against MySQL |
| `GET /health` | Liveness: the process is up (never touches the database) |
| `GET /ready` | Readiness: database reachable, `vector` extension present, column size equals `EMBEDDING_DIM` |

Distance is cosine distance (`<=>`, range 0 to 2); `distance <= max_distance` is inclusive,
the source concept is excluded, ties are ordered by concept id.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | required | `postgresql://user:pw@host:5432/db` |
| `SERVICE_API_KEY` | required | 32+ characters; the service refuses to start otherwise |
| `EMBEDDING_DIM` | `3072` | Size of the pgvector column. Changing it later needs a new migration and a reindex |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | Writes tagged with another model are rejected |
| `LOG_LEVEL` | `INFO` | JSON logs with a request id; vectors and keys are never logged |

## Design notes

- **No ANN index, on purpose.** Every query is scoped to one user, so a btree index on
  `user_id` narrows the scan to that user's rows, and an exact scan is fast there. In a quick
  measurement, 2,000 vectors of 3072 dimensions answered in about 42 ms at p50 including the
  HTTP round trip (indicative: sandbox hardware). pgvector's HNSW and IVFFlat indexes on the
  `vector` type are also limited to about 2000 dimensions, and an approximate index combined
  with a user filter can silently return fewer rows. Benchmark before changing this.
- **Exact parity with the Java implementation.** Same metric, same inclusive threshold, and a
  shared fixture (`tests/fixtures/parity.json`) that both test suites must reproduce.
- **Tenant scoping lives in the SQL**, not in the callers: every statement filters by
  `user_id`, and an upsert can never overwrite a concept owned by someone else.
- **Migrations run at container start**, with retries while the database comes up. That suits
  a single instance; with several replicas, run `alembic upgrade head` once as a release step.
- **Never expose this service publicly.** Compose binds it to `127.0.0.1` and publishes no
  database port. The shared key is defence in depth, not the perimeter.

## Development and tests

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
```

The tests need a real PostgreSQL with pgvector and **truncate its table**, so they refuse to
run unless the database name contains `test`:

```bash
createdb retrieval_test        # or any empty database whose name contains "test"
export DATABASE_URL=postgresql://user:pw@localhost:5432/retrieval_test
pytest -q                      # runs the migration itself, with the dimension set to 8
```

Run the service without Docker: set `DATABASE_URL` and `SERVICE_API_KEY`, then
`alembic upgrade head && uvicorn app.main:app --port 8000`.
