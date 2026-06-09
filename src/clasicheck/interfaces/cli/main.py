"""Typer CLI: ingest and appraise commands mirroring the API."""

from pathlib import Path

import structlog
import typer
from rich.console import Console
from rich.panel import Panel

from clasicheck.adapters.factory import build_providers
from clasicheck.adapters.storage.chroma import ChromaListingRepository
from clasicheck.application.ingestion import IngestionPipeline
from clasicheck.config import Settings
from clasicheck.graph.builder import run_appraisal
from clasicheck.logging import configure_logging
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)
console = Console()

_VERDICT_COLORS = {
    "great_deal": "green",
    "fair": "blue",
    "overpriced": "red",
    "insufficient_data": "yellow",
}


def create_cli(
    *,
    llm_override: LLMProvider | None = None,
    embed_override: EmbeddingProvider | None = None,
    repo_override: ListingRepository | None = None,
) -> typer.Typer:
    """Return a Typer app bound to the provided service dependencies."""
    settings = Settings()

    configure_logging(
        level=settings.log_level,
        use_json=settings.log_json,
        log_dir=Path(settings.log_dir) if settings.log_dir else None,
    )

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

    cli = typer.Typer(name="clasicheck", help="Laptop deal appraiser for classified listings.")

    @cli.command()  # type: ignore[misc]
    def ingest(
        fixture_path: Path | None = typer.Argument(default=None, help="JSON fixture file path"),  # noqa: B008
        url: str | None = typer.Option(None, "--url", help="ikman.lk category URL to scrape"),
        cache_dir: Path = typer.Option(  # noqa: B008
            Path("scrape_cache"), "--cache-dir", help="Raw scrape cache directory"
        ),
        cutoff_year: int = typer.Option(
            2020, "--cutoff-year", help="Ignore ads posted before this year (0 = no cutoff)"
        ),
        workers: int = typer.Option(
            4, "--workers", help="Parallel workers for extract+embed (default 4)"
        ),
    ) -> None:
        """Ingest listings from a JSON fixture file or a live ikman.lk category URL."""
        pipeline = IngestionPipeline(
            llm=llm, embeddings=embeddings, repository=repository, workers=workers
        )
        if url:
            from clasicheck.adapters.scraping.ikman import IkmanScraper

            scraper = IkmanScraper(url, cache_dir=cache_dir, cutoff_year=cutoff_year or 1)
            result = pipeline.ingest(scraper)
        elif fixture_path is not None:
            if not fixture_path.exists():
                console.print(f"[red]File not found: {fixture_path}[/red]")
                raise typer.Exit(code=1)
            result = pipeline.ingest_file(fixture_path)
        else:
            console.print("[red]Provide a fixture file path or --url[/red]")
            raise typer.Exit(code=1)
        console.print(
            f"[green]Ingested:[/green] {result.ingested}  [yellow]Skipped:[/yellow] {result.skipped}"
        )

    @cli.command()  # type: ignore[misc]
    def appraise(
        title: str = typer.Option(..., help="Listing title"),
        description: str = typer.Option(..., help="Listing description"),
        price: float = typer.Option(..., help="Price in LKR"),
        url: str = typer.Option(..., help="Source URL"),
    ) -> None:
        """Appraise a laptop listing and print the verdict."""
        state = run_appraisal(
            title=title,
            description=description,
            price_lkr=price,
            source_url=url,
            llm=llm,
            embeddings=embeddings,
            repository=repository,
            top_k=settings.retrieval_top_k,
            min_comparables=settings.retrieval_min_comparables,
        )
        verdict = state.get("verdict", "unknown")
        rendered = state.get("rendered_text", "(no output)")
        color = _VERDICT_COLORS.get(str(verdict), "white")
        console.print(Panel(rendered, title=f"[{color}]{verdict}[/{color}]", expand=False))

    return cli


app = create_cli()
