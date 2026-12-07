import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import get_db_settings


class Base(DeclarativeBase):
    pass


class ConceptEmbedding(Base):
    """One embedding per concept. MySQL (the Spring Boot service) owns the concept itself;
    this table holds only what similarity search needs, so there is no title or summary
    here and nothing to keep in sync beyond the vector.
    """

    __tablename__ = "concept_embeddings"

    concept_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    embedding: Mapped[list[float]] = mapped_column(
        Vector(get_db_settings().embedding_dim), nullable=False
    )
    # Two models can share a dimension and still live in incompatible vector spaces, so the
    # model id is stored, not just implied by the column size.
    embedding_model: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
