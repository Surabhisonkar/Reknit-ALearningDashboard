"""Engine and session handling.

Sessions are plain synchronous SQLAlchemy sessions, one per request. Routes commit
explicitly; a session that is closed without a commit rolls back, so an error path
can never leave a half-written transaction behind.
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_db_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_db_settings().database_url,
        pool_pre_ping=True,
        # Fail fast instead of hanging a request (and /ready) on an unreachable database.
        connect_args={"connect_timeout": 3},
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session
