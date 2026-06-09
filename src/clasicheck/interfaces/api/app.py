"""FastAPI application factory and request logging middleware."""

import time
from pathlib import Path

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from clasicheck.adapters.factory import build_providers
from clasicheck.adapters.storage.chroma import ChromaListingRepository
from clasicheck.config import Settings
from clasicheck.interfaces.api.routes.appraise import make_appraise_router
from clasicheck.interfaces.api.routes.fetch_ad import make_fetch_ad_router
from clasicheck.interfaces.api.routes.ingest import make_ingest_router
from clasicheck.interfaces.api.routes.stats import make_stats_router
from clasicheck.logging import configure_logging
from clasicheck.observability import configure_tracing
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

_WEB_DIR = Path(__file__).parent.parent / "web"

log = structlog.get_logger(__name__)

_VERSION = "0.1.0"


def create_app(
    settings: Settings | None = None,
    *,
    llm_override: LLMProvider | None = None,
    embed_override: EmbeddingProvider | None = None,
    repo_override: ListingRepository | None = None,
    scrape_cache_dir: Path | None = None,
) -> FastAPI:
    """Return a configured FastAPI application instance.

    The override parameters allow injecting test doubles without touching settings.
    """
    if settings is None:
        settings = Settings()

    configure_logging(
        level=settings.log_level,
        use_json=settings.log_json,
        log_dir=Path(settings.log_dir) if settings.log_dir else None,
    )
    configure_tracing(provider=settings.trace_provider)

    if llm_override is not None and embed_override is not None:
        llm: LLMProvider = llm_override
        embeddings: EmbeddingProvider = embed_override
    else:
        llm, embeddings = build_providers(settings)

    if repo_override is not None:
        repository: ListingRepository = repo_override
    else:
        import chromadb

        chroma_client = chromadb.PersistentClient(path=settings.chroma_path)
        repository = ChromaListingRepository(
            client=chroma_client, embed_model=embeddings.model_name
        )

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

    templates = Jinja2Templates(directory=str(_WEB_DIR / "templates"))

    @app.get("/")  # type: ignore[misc]
    async def dashboard(request: Request) -> Response:
        return templates.TemplateResponse(request, "index.html")

    app.mount("/static", StaticFiles(directory=str(_WEB_DIR / "static")), name="static")

    appraise_router = make_appraise_router(
        llm=llm,
        embeddings=embeddings,
        repository=repository,
        top_k=settings.retrieval_top_k,
        min_comparables=settings.retrieval_min_comparables,
    )
    ingest_router = make_ingest_router(
        llm=llm,
        embeddings=embeddings,
        repository=repository,
        scrape_cache_dir=scrape_cache_dir,
    )
    stats_router = make_stats_router(repository=repository)
    app.include_router(appraise_router)
    app.include_router(ingest_router)
    app.include_router(make_fetch_ad_router())
    app.include_router(stats_router)

    return app


app = create_app()
