import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.logging import configure_logging, request_id_var, resolve_request_id
from app.routes import concepts, health

log = logging.getLogger("app.request")


def create_app() -> FastAPI:
    settings = get_settings()  # raises if the service key or database URL is missing/weak
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Reknit Retrieval Service",
        version="1.0.0",
        description="Tenant-scoped vector retrieval (PostgreSQL + pgvector) for Reknit.",
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = resolve_request_id(request.headers.get("X-Request-Id"))
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"fields": {"method": request.method}})
            response = JSONResponse({"detail": "internal error"}, status_code=500)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-Id"] = request_id
        log.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,  # no query string, no body
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                    "request_id": request_id,
                }
            },
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default body echoes the rejected input. For an embedding that means
        # thousands of floats in the response; report location and message only.
        detail = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return JSONResponse({"detail": detail}, status_code=422)

    @app.exception_handler(OperationalError)
    async def database_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
        # Connection-level failures: tell the caller the dependency is down (503) rather than
        # reporting a bug in this service (500). The Spring client treats both as a failure.
        log.error("database unavailable: %s", type(exc.orig).__name__)
        return JSONResponse({"detail": "database unavailable"}, status_code=503)

    app.include_router(health.router)
    app.include_router(concepts.router)
    return app


app = create_app()
