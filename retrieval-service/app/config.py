"""Configuration, read from environment variables (and an optional local .env file).

Two layers on purpose:

* ``DbSettings`` is everything Alembic and the ORM models need (database URL and
  vector dimension). Running migrations must not require the service key.
* ``Settings`` adds what the running service needs. It refuses to start without a
  strong ``SERVICE_API_KEY``.
"""

from functools import lru_cache

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Verify this against your stored vectors before the first migration:
#   SELECT JSON_LENGTH(embedding) FROM concept_embeddings LIMIT 1;   -- in MySQL
# The pgvector column is created with this exact size, so changing it later means a new
# Alembic migration plus a reindex, not just a new environment variable.
DEFAULT_EMBEDDING_DIM = 3072
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
MIN_SERVICE_KEY_LENGTH = 32


def normalize_database_url(url: str) -> str:
    """Accept plain postgres URLs and force the psycopg 3 driver."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


class DbSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    embedding_dim: int = DEFAULT_EMBEDDING_DIM

    @field_validator("database_url")
    @classmethod
    def _normalize_url(cls, value: str) -> str:
        return normalize_database_url(value)

    @field_validator("embedding_dim")
    @classmethod
    def _check_dim(cls, value: int) -> int:
        # pgvector stores up to 16000 dimensions in a `vector` column.
        if not 1 <= value <= 16000:
            raise ValueError("EMBEDDING_DIM must be between 1 and 16000")
        return value


class Settings(DbSettings):
    service_api_key: str
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    log_level: str = "INFO"

    @field_validator("service_api_key")
    @classmethod
    def _check_key(cls, value: str) -> str:
        if len(value) < MIN_SERVICE_KEY_LENGTH:
            raise ValueError(
                f"SERVICE_API_KEY must be at least {MIN_SERVICE_KEY_LENGTH} characters"
            )
        return value


def _load[T: DbSettings](settings_cls: type[T]) -> T:
    try:
        return settings_cls()  # type: ignore[call-arg]
    except ValidationError as exc:
        # Pydantic's own message echoes the offending value. For a secret that would put
        # (part of) the key in the startup log, so report field names only.
        fields = ", ".join(sorted({str(err["loc"][0]).upper() for err in exc.errors()}))
        raise RuntimeError(f"Invalid or missing configuration: {fields}") from None


@lru_cache
def get_settings() -> Settings:
    return _load(Settings)


@lru_cache
def get_db_settings() -> DbSettings:
    return _load(DbSettings)
