import hmac

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.config import get_settings

_api_key_header = APIKeyHeader(name="X-Service-Key", auto_error=False)


def require_service_key(provided: str | None = Security(_api_key_header)) -> None:
    """Shared-secret check between Spring Boot and this service.

    Compared in constant time and on bytes (``compare_digest`` rejects non-ASCII str).
    The service is internal-only; this is defence in depth, not the perimeter.
    """
    expected = get_settings().service_api_key.encode()
    if provided is None or not hmac.compare_digest(provided.encode(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing service key")
