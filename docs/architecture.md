# Architecture

## Layers

The codebase follows **Hexagonal Architecture** (Ports & Adapters). The dependency rule is strict: inner layers never import outer ones.

```
┌─────────────────────────────────────────┐
│  Interfaces  (API, CLI, Web dashboard)  │
├─────────────────────────────────────────┤
│  Adapters    (OpenAI, ChromaDB, ikman)  │
├─────────────────────────────────────────┤
│  Application (ingestion, retrieval,     │
│               extraction)              │
├─────────────────────────────────────────┤
│  Domain      (models, taxonomy,         │
│               statistics, rendering)   │
└─────────────────────────────────────────┘
         Ports (Protocols) live here,
         bridging Application <-> Adapters
```

See `docs/diagrams/layers.puml` for the full component diagram.

---

## Domain layer

**No dependencies on any framework or external library.**

| Module | Responsibility |
|---|---|
| `models.py` | All data types: `RawListing`, `LaptopSpec`, `Comparable`, `MarketStats`, `Verdict` |
| `taxonomy.py` | Maps raw CPU/GPU strings to tier tokens and numeric ranks via regex rules |
| `statistics.py` | Computes median, IQR, and fair-price band from a list of comparable prices |
| `rendering.py` | Builds the human-readable verdict text from computed values only -- no LLM |

**Key design choice:** `rendering.py` is pure Python with no LLM involvement. This makes the output deterministic and testable, and lets the faithfulness guardrail verify every number in it.

---

## Ports layer

Three `Protocol` classes define the contracts the application depends on:

- `LLMProvider` -- `complete(prompt, schema)` returns a structured dict
- `EmbeddingProvider` -- `embed(text)` returns a float vector
- `ListingRepository` -- `upsert`, `query`, `count`

**Why Protocols instead of ABCs?** Python `Protocol` enables structural subtyping -- test fakes satisfy the interface without inheriting from it, which keeps test code decoupled from production code.

---

## Application layer

Three services, each owning one use case:

### ExtractionService
Takes raw listing text, calls the LLM with a structured Pydantic schema, validates the output, and normalizes it through the taxonomy. Retries once on parse failure with the error appended to the prompt.

### IngestionPipeline
Runs the full ingest loop: scrape -> extract -> embed -> upsert. Scraping is serial (respects ikman rate limits). Extract + embed + upsert run in a `ThreadPoolExecutor` (default 4 workers) so multiple ads are processed concurrently while the scraper fetches the next one.

### RetrievalService
Given a target `LaptopSpec`, queries ChromaDB with a metadata pre-filter (GPU tier or CPU tier fallback + condition), then ranks results by cosine similarity. Excludes the target listing itself (same `source_url`) to prevent self-comparison. On retry (`relaxed=True`) drops all filters and lets embedding similarity decide.

---

## Graph layer (LangGraph)

The appraisal workflow is a **state machine** compiled by LangGraph. See `docs/diagrams/appraisal-graph.puml`.

```
parse_target --> retrieve --> [verdict] --> render --> END
                    ^             |
                    |             v
                 (retry)      (retry on guard fail)
```

**Nodes:**

| Node | What it does |
|---|---|
| `parse_target` | Extracts a `LaptopSpec` from the raw input text |
| `retrieve` | Finds comparable listings and computes market statistics |
| `verdict` | Calls the LLM to produce a verdict + reasoning |
| `render` | Builds the final human-readable text |

**Edges (conditional):**

- After `retrieve`: if fewer than `min_comparables` found, retry with `relaxed=True`. After `max_retrieval_attempts`, route to `end` with `insufficient_data`.
- After `render`: run the faithfulness guardrail. If a number in the text is not grounded in the computed data, retry the `verdict` node. After `max_verdict_attempts`, accept as-is.

**Why LangGraph?** A simple chain `extract -> retrieve -> verdict` cannot express retry loops with state. LangGraph's `StateGraph` lets each node read and write a typed `AppraisalState` dict, and conditional edges handle all branching and retry logic cleanly.

---

## Adapters layer

| Adapter | Notes |
|---|---|
| `OpenAILLMAdapter` | Uses OpenAI function/tool calling to get structured JSON. Falls back to JSON-mode if tool call fails. |
| `OllamaLLMAdapter` | Local inference. Passes `format=json` to Ollama when a schema is requested. |
| `GeminiLLMAdapter` | Google Gemini via REST. Same interface. |
| `OllamaEmbeddingAdapter` | Always used for embeddings regardless of which LLM is configured (keeps the ChromaDB collection stable). |
| `ChromaListingRepository` | Persists vectors + metadata. Uses cosine distance space. Metadata fields: `gpu_tier`, `cpu_tier`, `condition`, `ram_gb`, `storage_gb`, `listed_year`. |
| `IkmanScraper` | Paginates the SERP, fetches ad detail pages, caches both to disk, uses a MongoDB ObjectID cursor for incremental runs. |

---

## Interfaces layer

| Interface | Notes |
|---|---|
| `FastAPI app` | Three routers: `/appraise`, `/ingest`, `/fetch-ad`. Dependency injection via factory functions -- the same `LLMProvider`, `EmbeddingProvider`, `ListingRepository` instances are shared across all routes. |
| `Web dashboard` | Single-page Jinja2 + vanilla JS. URL-first flow: paste an ikman link, click Lookup, fields auto-fill. Comparable ads shown in a sortable table with condition, RAM, storage, and listing date. |
| `CLI` | Typer-based. `clasicheck ingest --url ... --cutoff-year 0 --workers 6`. |

---

## Configuration

All settings are loaded from environment variables (or a `.env` file) via `pydantic-settings`. Nothing is hardcoded. Selecting a different LLM provider is a single env var change:

```
LLM_PROVIDER=openai   OPENAI_API_KEY=sk-...
LLM_PROVIDER=gemini   GEMINI_API_KEY=...
LLM_PROVIDER=ollama   OLLAMA_LLM_MODEL=llama3.1
```

Embeddings always use Ollama (`nomic-embed-text`) regardless of LLM provider. This is intentional -- changing the embedding model would invalidate the entire ChromaDB collection.

---

## Observability

- **Structured logging** via `structlog`. Every meaningful event carries typed key-value context (e.g. `gpu_tier`, `similarity_score`, `attempt`). JSON output mode available for log aggregators.
- **Rotating file sinks** for long scrape runs. Each concern (scraping, ingestion, retrieval) logs to its own file.
- **Optional tracing**: LangSmith or Langfuse can be enabled via `TRACE_PROVIDER=langsmith|langfuse` to inspect individual graph runs.
