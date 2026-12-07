import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session

router = APIRouter(tags=["health"])
log = logging.getLogger(__name__)

SessionDep = Annotated[Session, Depends(get_session)]

# For pgvector columns, pg_attribute.atttypmod holds the declared dimension.
_COLUMN_DIM = text(
    """
    SELECT atttypmod FROM pg_attribute
    WHERE attrelid = to_regclass('concept_embeddings') AND attname = 'embedding'
    """
)


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. Deliberately does not touch the database."""
    return {"status": "ok"}


@router.get("/ready")
def ready(session: SessionDep) -> JSONResponse:
    """Readiness: can this instance actually serve requests?

    Beyond "the database answers", it checks that the vector extension is installed and
    that the migrated column has the dimension this process is configured for. A mismatch
    would otherwise only show up as a 500 on the first upsert.
    """
    try:
        session.execute(text("SELECT 1"))
        has_ext = session.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        ).first()
        if has_ext is None:
            return _not_ready("pgvector extension is not installed")
        column = session.execute(_COLUMN_DIM).first()
        if column is None:
            return _not_ready("concept_embeddings.embedding not found (run migrations)")
        expected = get_settings().embedding_dim
        if column.atttypmod != expected:
            return _not_ready(f"column dimension {column.atttypmod} != EMBEDDING_DIM {expected}")
    except SQLAlchemyError:
        log.exception("readiness check failed")
        return _not_ready("database unreachable")
    return JSONResponse({"status": "ready"})


def _not_ready(reason: str) -> JSONResponse:
    return JSONResponse({"status": "not_ready", "reason": reason}, status_code=503)
