"""All SQL lives here. Every function is scoped by user_id; callers cannot forget to be."""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import delete, func, literal_column, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import ConceptEmbedding


class OwnershipConflictError(Exception):
    """The concept id already exists and belongs to a different user."""


@dataclass(frozen=True)
class Neighbour:
    concept_id: uuid.UUID
    distance: float


def upsert_embedding(
    session: Session,
    concept_id: uuid.UUID,
    user_id: uuid.UUID,
    embedding: list[float],
    embedding_model: str,
) -> Literal["created", "updated"]:
    """Idempotent upsert in a single statement.

    The ``WHERE`` on the conflict branch means a row owned by another user is never
    overwritten; in that case no row is returned and we raise. ``xmax = 0`` is the usual
    PostgreSQL idiom for "this row was inserted, not updated" in ``ON CONFLICT`` upserts.
    """
    stmt = pg_insert(ConceptEmbedding).values(
        concept_id=concept_id,
        user_id=user_id,
        embedding=embedding,
        embedding_model=embedding_model,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[ConceptEmbedding.concept_id],
        set_={
            "embedding": stmt.excluded.embedding,
            "embedding_model": stmt.excluded.embedding_model,
            "updated_at": func.now(),
        },
        where=ConceptEmbedding.user_id == stmt.excluded.user_id,
    ).returning(literal_column("(concept_embeddings.xmax = 0)").label("inserted"))

    row = session.execute(stmt).first()
    if row is None:
        raise OwnershipConflictError(str(concept_id))
    session.commit()
    return "created" if row.inserted else "updated"


_SOURCE_EXISTS = text("SELECT 1 FROM concept_embeddings WHERE concept_id = :cid AND user_id = :uid")

# Cosine distance (<=>), same metric as the Java implementation. The stored vector of the
# source concept is the query, so no vector travels in the request. The threshold is
# inclusive (<=) to match Java; ties are broken by concept_id so the order is stable.
_RELATED = text(
    """
    WITH q AS (
        SELECT embedding FROM concept_embeddings
        WHERE concept_id = :cid AND user_id = :uid
    )
    SELECT concept_id, distance FROM (
        SELECT c.concept_id, c.embedding <=> q.embedding AS distance
        FROM concept_embeddings c CROSS JOIN q
        WHERE c.user_id = :uid AND c.concept_id <> :cid
    ) s
    WHERE distance <= :max_distance
    ORDER BY distance, concept_id
    LIMIT :top_k
    """
)


def find_related(
    session: Session,
    concept_id: uuid.UUID,
    user_id: uuid.UUID,
    top_k: int,
    max_distance: float,
) -> tuple[bool, list[Neighbour]]:
    """Returns (source_indexed, neighbours). An unindexed source is reported as such so the
    caller can tell "nothing related" apart from "not indexed yet"."""
    params = {"cid": concept_id, "uid": user_id}
    if session.execute(_SOURCE_EXISTS, params).first() is None:
        return False, []
    rows = session.execute(_RELATED, {**params, "max_distance": max_distance, "top_k": top_k})
    return True, [Neighbour(r.concept_id, float(r.distance)) for r in rows]


def delete_concept(session: Session, concept_id: uuid.UUID, user_id: uuid.UUID) -> int:
    result = session.execute(
        delete(ConceptEmbedding).where(
            ConceptEmbedding.concept_id == concept_id, ConceptEmbedding.user_id == user_id
        )
    )
    session.commit()
    return result.rowcount


def delete_user(session: Session, user_id: uuid.UUID) -> int:
    result = session.execute(delete(ConceptEmbedding).where(ConceptEmbedding.user_id == user_id))
    session.commit()
    return result.rowcount


def list_concept_ids(
    session: Session, user_id: uuid.UUID, limit: int, cursor: uuid.UUID | None
) -> tuple[list[uuid.UUID], uuid.UUID | None]:
    """Keyset pagination on concept_id (stable while rows are added or deleted)."""
    stmt = select(ConceptEmbedding.concept_id).where(ConceptEmbedding.user_id == user_id)
    if cursor is not None:
        stmt = stmt.where(ConceptEmbedding.concept_id > cursor)
    ids = list(session.scalars(stmt.order_by(ConceptEmbedding.concept_id).limit(limit + 1)))
    if len(ids) > limit:
        return ids[:limit], ids[limit - 1]
    return ids, None
