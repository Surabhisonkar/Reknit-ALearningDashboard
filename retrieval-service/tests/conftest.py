"""Test setup.

The tests run against a REAL PostgreSQL with the pgvector extension (no SQLite, no mocked
database), because the behaviour under test is the SQL itself: the distance operator,
the upsert's conflict handling, tenant scoping.

Because they TRUNCATE the table, they refuse to run unless DATABASE_URL points at a
database whose name contains "test". The vector dimension is forced to 8 so fixtures stay
readable; production uses the real model dimension.
"""

import os
from pathlib import Path

import pytest

# Must happen before anything imports `app` (settings are cached on first use).
os.environ["EMBEDDING_DIM"] = "8"
os.environ["EMBEDDING_MODEL"] = "gemini-embedding-001"
os.environ["SERVICE_API_KEY"] = "test-service-key-0123456789-abcdefghij"
os.environ["LOG_LEVEL"] = "WARNING"

if "DATABASE_URL" not in os.environ:
    raise pytest.UsageError(
        "Set DATABASE_URL to a dedicated PostgreSQL *test* database with pgvector available, "
        "e.g. postgresql://user:pw@localhost:5432/retrieval_test"
    )

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.config import get_db_settings  # noqa: E402
from app.db import get_session, get_sessionmaker  # noqa: E402
from app.main import app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SERVICE_KEY = os.environ["SERVICE_API_KEY"]
DIM = 8


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    db_name = make_url(get_db_settings().database_url).database or ""
    if "test" not in db_name.lower():
        pytest.exit(
            f"Refusing to run: database '{db_name}' does not look like a test database "
            "(these tests TRUNCATE concept_embeddings).",
            returncode=2,
        )
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")

    with get_sessionmaker()() as session:
        dim = session.execute(
            text(
                "SELECT atttypmod FROM pg_attribute "
                "WHERE attrelid = to_regclass('concept_embeddings') AND attname = 'embedding'"
            )
        ).scalar_one()
    if dim != DIM:
        pytest.exit(
            f"Test database has vector({dim}) but tests need vector({DIM}). "
            "Drop and recreate the test database, then rerun.",
            returncode=2,
        )


@pytest.fixture(autouse=True)
def clean_table(migrated_database: None) -> None:
    with get_sessionmaker()() as session:
        session.execute(text("TRUNCATE concept_embeddings"))
        session.commit()


@pytest.fixture
def db() -> Session:
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, headers={"X-Service-Key": SERVICE_KEY})


@pytest.fixture
def anonymous_client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def unreachable_database():
    """Make every request's database session point at a port nobody listens on."""
    engine = create_engine(
        "postgresql+psycopg://nobody:nopass@127.0.0.1:1/none", connect_args={"connect_timeout": 1}
    )
    maker = sessionmaker(engine)

    def broken_session():
        with maker() as session:
            yield session

    app.dependency_overrides[get_session] = broken_session
    yield
    app.dependency_overrides.clear()
    engine.dispose()
