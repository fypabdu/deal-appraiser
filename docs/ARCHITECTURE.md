# ClasiCheck Architecture

## 1. Purpose and shape

ClasiCheck turns messy local classified laptop ads into structured data, builds a local market baseline, and produces a grounded price appraisal for any target ad. It is a Python application with three thin entry points (a web dashboard, a REST API, and a CLI) over one shared core. Reasoning is orchestrated as a small state machine with self correction.

## 2. Layered design

We follow a clean architecture split so that vendors and frameworks stay at the edges.

- Domain: typed models and pure logic (specs, taxonomy, statistics, rendering, verdict rules). No input or output.
- Application services: use cases that coordinate domain logic and ports (extraction, ingestion, retrieval, appraisal). They depend only on interfaces.
- Ports (interfaces): LLMProvider, EmbeddingProvider, ListingRepository, Scraper.
- Adapters: concrete implementations (Ollama, OpenAI, Gemini, ChromaDB, the scraper, FastAPI, Typer).

Dependency direction points inward. Adapters depend on ports. The core never imports a vendor SDK.

```mermaid
flowchart TD
  subgraph Edges[Adapters and interfaces]
    WEB[Web dashboard]
    API[REST API]
    CLI[CLI]
    OLL[Ollama]
    CLOUD[Cloud LLM]
    CHR[ChromaDB]
    SCR[Scraper]
  end
  subgraph Core[Application core]
    APP[Application services]
    PORTS[Ports]
    DOM[Domain logic]
  end
  WEB --> API
  API --> APP
  CLI --> APP
  APP --> DOM
  APP --> PORTS
  PORTS --> OLL
  PORTS --> CLOUD
  PORTS --> CHR
  PORTS --> SCR
```

## 3. Data flow

### Phase 1, ingestion (background)

Scrape raw ads, extract structured specs with an LLM, normalize to a canonical taxonomy, embed the description locally, and upsert into the local vector store with the spec fields stored as metadata. The step is idempotent by content hash.

### Phase 2, appraisal (interactive)

The user pastes an ad link or raw text. A LangGraph state machine parses the target, retrieves comparables, computes robust statistics, produces a structured verdict, and renders a grounded explanation. Conditional edges handle thin markets and guardrail failures.

### Phase 3, guardrails and evaluation

A deterministic check confirms that every figure in the output comes from computed statistics or retrieved comparables. DeepEval provides a secondary faithfulness check. A golden set guards against regressions.

```mermaid
flowchart TD
  A[parse_target] --> B[retrieve and stats]
  B -->|comparables below minimum and retries left| B
  B -->|enough comparables| D[verdict]
  B -->|retries exhausted| H[end]
  D --> E[render]
  E -->|guard passes| G[end]
  E -->|guard fails and retries left| D
  E -->|retries exhausted| H
```

## 4. Retrieval design (key decision)

Price is driven by structured attributes, GPU tier first, then CPU, RAM, and storage. Pure semantic similarity over an embedded JSON blob would pull near matches that differ on exactly those price relevant fields (an RTX 3050 sitting next to an RTX 3060), which would quietly bias the baseline.

Retrieval is therefore hybrid:

1. Filter on hard constraints using vector store metadata (GPU tier exact or adjacent, RAM and storage buckets).
2. Within that filtered set, rank by embedding similarity of the free text description to capture soft signals such as condition, accessories, and warranty.

This keeps the vector store doing work it is actually good at and makes the comparable set defensible.

## 5. Grounding by construction (key decision)

The appraisal model never emits free numbers. The verdict node returns a typed object: a verdict enum, the identifiers of the comparables it used, and a recommended price chosen from computed values. The human readable explanation is rendered from a template using the statistics the system computed. Numeric hallucination is therefore impossible by construction, not merely detected after the fact. A deterministic guardrail still validates any model authored text, and DeepEval adds a softer faithfulness layer.

## 6. The appraisal state machine

Nodes:

- parse_target: raw ad text to LaptopSpec via structured LLM extraction.
- retrieve and stats: hybrid retrieval to a comparable set, followed immediately by computing statistics (median, IQR, min, max, confidence band) over those comparables.
- verdict: a structured verdict object from the model, constrained to computed values. Recommended price is clamped to the observed range.
- render: template the explanation from computed numbers only. No model call.

Conditional edges (in `graph/edges.py`):

- After retrieve: if the comparable count is below the minimum threshold and attempts remain, re-run retrieve. If attempts are exhausted, terminate.
- After render: the deterministic faithfulness guard (`guardrails/faithfulness.py`) validates that every large number in the rendered text is grounded. If it fails and verdict attempts remain, return to verdict. Otherwise terminate.

This adaptivity is the reason the workflow is a graph and not a straight pipeline.

## 7. Provider strategy (local and cloud)

LLM use is hybrid and swappable. The extraction and verdict steps run through LLMProvider, with Ollama and cloud adapters selected by configuration. Embeddings run through EmbeddingProvider.

Storage note, an important correction. The vector store is local and self contained, but its contents are tied to the embedding model that produced them, not to the reasoning LLM. Vectors from different embedding models are not comparable and may differ in dimension. Therefore:

- The reasoning or extraction LLM can be swapped freely (cloud or local) with no effect on stored vectors.
- The embedding model is pinned. The active embedding model name and dimension are stored as collection metadata. If the configured embedding model differs from the one the collection was built with, the system refuses to query and prompts a re index, rather than silently corrupting results.
- The default embedding model is local (Ollama) so that storage and retrieval keep working offline regardless of the reasoning provider.

## 8. Interfaces

A single FastAPI process serves both the REST API and the web dashboard (a server rendered page plus a charting library loaded as a static asset, with no separate Node build). The Typer CLI shares the same application services.

The dashboard accepts an ad link or raw text, shows the textual appraisal, and renders explorable charts fed by JSON from the API: a price distribution with the target marked, a price against spec tier scatter with the target highlighted, and a box plot showing median and inter quartile range. Hover reveals the underlying ad so the market can be explored.

## 9. Scraping and ingestion

Ingestion has two modes:

- Fixture loader: reads a JSON file of pre-collected listings. Used in tests, demos, and offline development.
- ikman.lk scraper (`adapters/scraping/ikman.py`): paginates the laptops category by fetching pages and parsing the `window.initialData` JSON embedded in each page (no separate API needed). For each listing, it fetches the detail page to retrieve the full description and exact price.

Both modes feed the same ingestion pipeline: structured extraction, taxonomy normalization, embedding, and upsert.

Raw data is written to a local cache (SERP pages and ad detail pages as JSON files) before any processing. This means the processing logic can be changed and re-run against the cached data without re-scraping.

A cursor stored in `cursor.json` holds the MongoDB ObjectID of the newest non-featured ad seen in the last run. Subsequent runs stop as soon as they encounter that ID, so only new ads are fetched. ObjectID timestamp encoding (first four bytes are a Unix timestamp) lets the scraper filter by year without fetching detail pages for old ads. The initial scrape is capped to ads from the current year by default.

Long scrape jobs run as background tasks. The API returns a job ID immediately and a status endpoint allows polling for progress.

## 10. Cross cutting concerns

- Configuration and secrets: pydantic-settings, environment driven, fail fast.
- Logging: structlog, structured context, external calls timed and sized.
- Observability (optional): tracing through Langfuse or LangSmith for graph runs.
- Quality gates: ruff, mypy, pytest with markers, a coverage threshold, pre-commit, and GitHub Actions.

## 11. Repository layout

```
.
  src/clasicheck/
    domain/          models, taxonomy, statistics, rendering, verdict rules
    application/     extraction, ingestion, retrieval, appraisal services
    ports/           llm, embeddings, repository, scraper interfaces
    adapters/        llm, embeddings, storage, scraping
    graph/           state, nodes, edges, builder
    guardrails/      deterministic faithfulness checks
    interfaces/      api, web, cli
    config.py        settings
    logging.py       structlog setup
  tests/             unit, integration, llm, golden, fixtures
  docs/              ARCHITECTURE.md, IMPLEMENTATION_PLAN.md
```
