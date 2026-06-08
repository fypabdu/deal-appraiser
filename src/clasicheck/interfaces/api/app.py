"""FastAPI application factory and request logging middleware."""

import time

import structlog
from fastapi import FastAPI, Request, Response

from clasicheck.config import Settings

log = structlog.get_logger(__name__)

_VERSION = "0.1.0"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Return a configured FastAPI application instance."""
    if settings is None:
        settings = Settings()

    app = FastAPI(title="ClasiCheck", version=_VERSION)

    @app.middleware("http")  # type: ignore[misc]
    async def _log_requests(request: Request, call_next: object) -> Response:
        start = time.monotonic()
        assert callable(call_next)
        response: Response = await call_next(request)
        elapsed = time.monotonic() - start
        log.info(
            "http.request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            elapsed_ms=round(elapsed * 1000, 1),
        )
        return response

    @app.get("/health")  # type: ignore[misc]
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": _VERSION}

    return app
