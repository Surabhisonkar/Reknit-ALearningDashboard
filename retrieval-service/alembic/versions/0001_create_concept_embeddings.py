"""create concept_embeddings

Revision ID: 0001
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from app.config import get_db_settings

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Needs a role allowed to create extensions. The official pgvector image's default
    # user is a superuser; on managed Postgres, enable the extension once as an admin.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "concept_embeddings",
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("embedding", Vector(get_db_settings().embedding_dim), nullable=False),
        sa.Column("embedding_model", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_concept_embeddings_user_id", "concept_embeddings", ["user_id"])

    # Deliberately NO vector (HNSW / IVFFlat) index:
    #  * pgvector's ANN indexes on the `vector` type are limited to about 2000 dimensions,
    #    and gemini-embedding-001 vectors are larger than that by default;
    #  * every query is scoped to one user, so the btree index above narrows the scan to
    #    that user's rows (hundreds to low thousands), where an exact scan is fast and,
    #    unlike an approximate index, returns exactly what the Java implementation returns;
    #  * approximate indexes combined with a user filter can silently return fewer rows.
    # Benchmark before changing this.


def downgrade() -> None:
    op.drop_index("ix_concept_embeddings_user_id", table_name="concept_embeddings")
    op.drop_table("concept_embeddings")
    # The vector extension is left installed: other objects may depend on it.
