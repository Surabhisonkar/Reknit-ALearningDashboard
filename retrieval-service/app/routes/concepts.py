import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app import repository
from app.db import get_session
from app.schemas import (
    ConceptIdsResponse,
    DeleteUserResponse,
    RelatedRequest,
    RelatedResponse,
    UpsertEmbeddingRequest,
    UpsertEmbeddingResponse,
)
from app.security import require_service_key

router = APIRouter(prefix="/v1", dependencies=[Depends(require_service_key)], tags=["retrieval"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.put("/concepts/{concept_id}/embedding", response_model=UpsertEmbeddingResponse)
def upsert_embedding(
    concept_id: uuid.UUID, body: UpsertEmbeddingRequest, session: SessionDep
) -> UpsertEmbeddingResponse:
    try:
        outcome = repository.upsert_embedding(
            session, concept_id, body.user_id, body.embedding, body.embedding_model
        )
    except repository.OwnershipConflictError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "concept belongs to a different user"
        ) from None
    return UpsertEmbeddingResponse(concept_id=concept_id, status=outcome)


@router.post("/related", response_model=RelatedResponse)
def related(body: RelatedRequest, session: SessionDep) -> RelatedResponse:
    source_indexed, neighbours = repository.find_related(
        session, body.concept_id, body.user_id, body.top_k, body.max_distance
    )
    return RelatedResponse(
        source_indexed=source_indexed,
        results=[{"concept_id": n.concept_id, "distance": n.distance} for n in neighbours],
    )


@router.delete(
    "/concepts/{concept_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_concept(concept_id: uuid.UUID, user_id: uuid.UUID, session: SessionDep) -> None:
    """Idempotent: deleting something that is not there (or not yours) is still a 204."""
    repository.delete_concept(session, concept_id, user_id)


@router.delete("/users/{user_id}", response_model=DeleteUserResponse)
def delete_user(user_id: uuid.UUID, session: SessionDep) -> DeleteUserResponse:
    return DeleteUserResponse(deleted=repository.delete_user(session, user_id))


@router.get("/users/{user_id}/concepts", response_model=ConceptIdsResponse)
def list_user_concepts(
    user_id: uuid.UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    cursor: uuid.UUID | None = None,
) -> ConceptIdsResponse:
    ids, next_cursor = repository.list_concept_ids(session, user_id, limit, cursor)
    return ConceptIdsResponse(concept_ids=ids, next_cursor=next_cursor)
