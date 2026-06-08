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
  A[parse_target] --> B[retrieve]
  B -->|comparables below minimum| R[relax one constraint]
  R --> B
  B -->|enough comparables| C[compute_stats]
  C --> D[verdict]
  D --> E[render]
  E --> F[guard]
  F -->|fail, retries left| D
  F -->|pass| G[done]
  F -->|retries exhausted| H[fail clearly]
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

- parse_target: raw ad to LaptopSpec via structured extraction.
- retrieve: hybrid retrieval to a comparable set.
- compute_stats: median, inter quartile range, minimum, maximum, sample size, and a confidence band.
- verdict: a structured verdict object from the model, constrained to computed values.
- render: template the explanation from computed numbers.
- guard: deterministic faithfulness check.

Conditional edges:

- After retrieve, if the comparable count is below the minimum, an adaptive step relaxes one constraint (for example GPU tier only) and retries, up to a limit.
- After guard, if validation fails, control returns to verdict for a bounded number of regeneration attempts, then fails clearly.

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

## 9. Cross cutting concerns

- Configuration and secrets: pydantic-settings, environment driven, fail fast.
- Logging: structlog, structured context, external calls timed and sized.
- Observability (optional): tracing through Langfuse or LangSmith for graph runs.
- Quality gates: ruff, mypy, pytest with markers, a coverage threshold, pre-commit, and GitHub Actions.

## 10. Repository layout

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
