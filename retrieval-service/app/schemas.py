import math
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.config import get_settings

# JSON from Python's parser may contain NaN/Infinity; reject them at the boundary.
FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class UpsertEmbeddingRequest(BaseModel):
    user_id: uuid.UUID
    embedding: list[FiniteFloat]
    embedding_model: str

    @field_validator("embedding")
    @classmethod
    def _check_embedding(cls, value: list[float]) -> list[float]:
        expected = get_settings().embedding_dim
        if len(value) != expected:
            raise ValueError(f"embedding must have exactly {expected} values, got {len(value)}")
        if not any(value):
            # Cosine distance is undefined for a zero vector.
            raise ValueError("embedding must not be all zeros")
        if not all(math.isfinite(x) for x in value):
            raise ValueError("embedding values must be finite")
        return value

    @field_validator("embedding_model")
    @classmethod
    def _check_model(cls, value: str) -> str:
        expected = get_settings().embedding_model
        if value != expected:
            raise ValueError(f"embedding_model must be '{expected}'")
        return value


class UpsertEmbeddingResponse(BaseModel):
    concept_id: uuid.UUID
    status: Literal["created", "updated"]


class RelatedRequest(BaseModel):
    concept_id: uuid.UUID
    user_id: uuid.UUID
    top_k: int = Field(ge=1, le=20)
    max_distance: float = Field(ge=0, le=2, allow_inf_nan=False)


class RelatedItem(BaseModel):
    concept_id: uuid.UUID
    distance: float


class RelatedResponse(BaseModel):
    source_indexed: bool
    results: list[RelatedItem]


class DeleteUserResponse(BaseModel):
    deleted: int


class ConceptIdsResponse(BaseModel):
    concept_ids: list[uuid.UUID]
    next_cursor: uuid.UUID | None
