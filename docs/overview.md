# Deal Appraiser

A tool that tells you whether a second-hand laptop listing on ikman.lk is a great deal, fairly priced, or overpriced -- backed by real market data and an LLM reasoning over comparable ads.

![System overview](diagrams/system-overview.png)

## What it does

1. **Scrapes** laptop ads from ikman.lk and builds a searchable market database
2. **Appraises** any listing (by URL or manual input) against that database
3. **Returns** a verdict with evidence: comparable prices, spec differences, and a recommended fair price

## How to use it

```
# Build the market database (one-time, then incremental)
clasicheck ingest --url "https://ikman.lk/en/ads/..." --cutoff-year 0

# Appraise via the web dashboard
uvicorn clasicheck.interfaces.api.app:app --reload
# open http://localhost:8000
```

## Technology at a glance

| Concern | Technology |
|---|---|
| Language / runtime | Python 3.11, uv |
| API | FastAPI |
| LLM orchestration | LangGraph (state machine) |
| Structured extraction | OpenAI gpt-4o-mini + function calling |
| Embeddings | Ollama nomic-embed-text (local) |
| Vector store | ChromaDB (cosine similarity) |
| Scraping | httpx + custom ikman.lk parser |
| Validation | Pydantic v2 |
| Logging | structlog (JSON + rotating file) |
| Tests | pytest, 89%+ coverage |

## Repository layout

```
src/clasicheck/
  domain/          # Core models, taxonomy, statistics, rendering
  application/     # Use-case services (extraction, ingestion, retrieval)
  adapters/        # Concrete implementations (ChromaDB, OpenAI, Ollama, ikman)
  ports/           # Interfaces (Protocols) the application depends on
  graph/           # LangGraph nodes, edges, state
  guardrails/      # Post-generation faithfulness check
  interfaces/      # API routes, CLI, web dashboard
docs/
  diagrams/        # PlantUML source files
```
