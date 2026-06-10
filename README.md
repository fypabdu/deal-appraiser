

# Deal Appraiser

An automated market-appraisal system for second-hand laptop listings on [ikman.lk](https://ikman.lk). Paste a listing title, description, and price; get back a grounded verdict -- great deal, fair price, or overpriced -- with a recommended price, comparable listings, and a plain-language explanation. Every number in the output is sourced from real market data. The model is not allowed to invent figures.

Built as an end-to-end AI engineering project covering scraping, structured extraction, vector retrieval, LLM reasoning, deterministic guardrails, and a live quality evaluation over 20 fresh listings.


https://github.com/user-attachments/assets/30e3b12a-85cf-4f64-9a1c-6126b7031b9c


---

## The problem

Buyers on Sri Lankan classified sites face listings with inconsistent specs, buried hardware details, typos in model names, and arbitrary prices. There is no structured data layer. Deciding whether a price is fair requires manually comparing a dozen ads -- slow and error-prone.

## What it does

1. **Scrapes** laptop ads from ikman.lk and builds a searchable market database (2,000+ listings indexed)
2. **Extracts** structured specs from free text using an LLM with function calling: brand, model, CPU tier, GPU tier, RAM, storage, condition, price
3. **Normalizes** hardware strings through a taxonomy layer so "RTX 3060", "GeForce RTX 3060", and "rtx3060" all map to the same tier token
4. **Embeds** each spec locally with `nomic-embed-text` and stores vectors + metadata in ChromaDB
5. **Appraises** any listing in ~7s: retrieve comparables (metadata filter then cosine re-rank), compute IQR-based price band, generate a verdict, render a grounded explanation, validate every number deterministically

---

## Sample output

```
Verdict: FAIR PRICE

Listing:  ASUS VivoBook 15
Specs:    Intel Core i5-13500H, Intel Iris Xe, 16 GB RAM, 512 GB SSD
Condition: new
Price:    LKR 187,999

Market data (10 comparable listings, listed 2025-11-01 to 2026-03-14):
  Median:      LKR 187,999
  Fair band:   LKR 163,836 - LKR 219,500
  Full range:  LKR 149,000 - LKR 235,000

Listed price is 0.0% above the median. This falls within the fair-value band.
Analysis: The price is well within the fair-value band for a new 13th-gen i5
          with 512GB SSD. Comparable listings confirm market-rate asking price.

Recommended: LKR 187,999
```

---

## Quick start

**Requirements:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.ai/) running locally.

```bash
git clone <repo-url> && cd deal-appraiser
make setup                        # creates .venv, installs deps, copies .env.example

ollama pull nomic-embed-text
ollama pull llama3.1              # or set LLM_PROVIDER=openai in .env

# Seed the market baseline (fixture file for quick start)
make run-cli ARGS="ingest tests/fixtures/sample_listings.json"

# Start the API + dashboard
make run-api                      # open http://localhost:8000
```

To build a real market baseline from live data:

```bash
make run-cli ARGS="ingest \
  --url 'https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&enum.item_type=laptop' \
  --cache-dir scrape_cache"
```

---

## System overview

![System overview](docs/diagrams/system-overview.png)

The scraping and ingestion pipeline runs offline; appraisals are served on-demand through the API, dashboard, or CLI.

---

## Appraisal graph

![Appraisal graph](docs/diagrams/appraisal-graph.png)

The LangGraph state machine has explicit retry paths for two failure modes: thin markets (relax metadata filters and retry) and faithfulness failures (regenerate the verdict). Both loops are bounded and log their trigger conditions.

---

## Documentation

| Document | What it covers |
|---|---|
| [Architecture](docs/architecture.md) | Hexagonal layer diagram, domain model, ports pattern, LangGraph state design, ChromaDB schema |
| [AI Engineering](docs/ai-engineering.md) | Structured extraction with function calling, hybrid retrieval strategy, IQR band computation, faithfulness guardrail design |
| [Architecture Decisions](docs/decisions.md) | Eight ADRs: why LangGraph, why local embeddings, why metadata pre-filter, why deterministic rendering, and more |
| [Quality Evaluation](docs/evaluation.md) | Live evaluation over 20 fresh listings: faithfulness, verdict-band concordance, retrieval quality, bugs found and fixed |
| [Retrospective](docs/retrospective.md) | What went well, what didn't, what would change -- honest post-mortem |

---

### Architecture

[docs/architecture.md](docs/architecture.md)

The codebase follows Hexagonal Architecture. The dependency rule is enforced: inner layers (domain, application) never import outer ones (adapters, interfaces). All external vendors are behind `Protocol` interfaces. The full unit suite runs in under 10 seconds with zero network calls, zero database writes, and zero LLM calls; every dependency is replaced by a deterministic in-memory fake.

```
Interfaces  (FastAPI, Jinja2 dashboard, Typer CLI)
    |
Adapters    (OpenAI, Ollama, ChromaDB, ikman.lk scraper)
    |
Application (ExtractionService, RetrievalService, IngestionService, StatsService)
    |
Domain      (models, taxonomy, statistics, rendering)
             ^ Ports (Protocols) bridge Application <-> Adapters
```

![Layer diagram](docs/diagrams/layers.png)

---

### AI engineering

[docs/ai-engineering.md](docs/ai-engineering.md)

**Structured extraction.** Function calling is used instead of parsing prose output. The LLM must respond by calling a tool whose signature is the Pydantic schema. On parse failure the error is appended to the prompt and the LLM is asked to correct it.

**Hybrid retrieval.** ChromaDB first filters by metadata (`gpu_tier`, `condition`) to select hardware-comparable listings, then ranks by cosine similarity for soft signals like accessory bundles and listing age. When the strict filter yields fewer than `min_comparables`, the system relaxes metadata constraints and logs the fallback -- this affected 60% of appraisals in live evaluation, primarily because 50% of indexed listings have an unknown GPU tier.

**Faithfulness guardrail.** The rendered verdict text is built from a deterministic template using only computed values. A post-generation check extracts every number and asserts it appears in the allowed set: `{price, median, IQR, low_band, high_band, min, max, recommended_price, all comparable prices}`. Any figure outside this set triggers verdict regeneration (up to two retries). This guardrail caught a real template bug during evaluation.

---

### Architecture decisions

[docs/decisions.md](docs/decisions.md)

Eight documented ADRs with explicit rationale and tradeoffs:

- **LangGraph over a function chain** -- retry loops as explicit graph edges, not nested conditionals
- **Local embeddings (Ollama) over cloud** -- embedding model must stay stable; changing it invalidates the entire ChromaDB collection
- **Metadata pre-filter before vector similarity** -- tier + condition filters eliminate hardware-incomparable listings before cosine ranking
- **Deterministic rendering** -- the verdict template is pure Python, not LLM-generated, making it testable and guardrail-verifiable
- **IQR-based bands over fixed percentages** -- resistant to outliers in a thin, noisy classified market

---

### Quality evaluation

[docs/evaluation.md](docs/evaluation.md)

`scripts/evaluate.py` fetches fresh listings live from the ikman.lk SERP, runs the full pipeline end-to-end, and measures quality metrics. The evaluation discovered a real production bug.

| Metric | Result |
|---|---|
| Total appraised | 20 / 20 (0 errors, 0 insufficient data) |
| Faithfulness failures | 2 / 20 (10%) |
| Self-exclusion failures | 0 / 20 (0%) |
| Avg comparable similarity | 0.955 |
| Condition match rate | 89% |
| Verdict-band concordance | 11 / 20 (55%) |
| Relaxed retrieval used | 12 / 20 (60%) |
| Mean price deviation from median | 17.8% |

**Bug found:** `rendering.py` emitted a hardcoded `"approx. LKR 15,000 retail value"` string for Windows-included listings. The faithfulness guardrail correctly flagged it but exhausted its retry budget -- 13 of 15 original failures were a template bug, not LLM hallucination. Fixed before committing results.

The 55% verdict-band concordance is analysed case-by-case in the evaluation doc. Most disagreements are the LLM making a correct spec-aware judgment that a simple price-band rule cannot capture (e.g., calling a listing overpriced because its condition is worse than the comparable pool, even though the raw price sits inside the band).

---

### Retrospective

[docs/retrospective.md](docs/retrospective.md)

What went well: architecture paid off immediately (whole test suite runs offline), LangGraph retry logic, function calling for extraction, the taxonomy layer, the faithfulness guardrail catching real bugs.

What didn't: an "everything is overpriced" bug caused by integrated-GPU listings mapping to `unknown` tier, self-inclusion of the target listing in its own comparables (subtle, caught late), and ikman.lk rate-limiting during bulk scrapes requiring jitter + exponential backoff.

---

## Tech stack

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.11 | type-safe with modern union syntax |
| LLM orchestration | LangGraph | explicit state + retry loops as graph edges |
| Structured extraction | OpenAI function calling | guaranteed-valid JSON output |
| Embeddings | Ollama `nomic-embed-text` | local, stable, zero per-call cost |
| Vector store | ChromaDB (persistent) | local, no infra, metadata pre-filter support |
| API | FastAPI | async, automatic OpenAPI schema |
| Frontend | Jinja2 + Plotly.js | no build step, interactive market charts |
| CLI | Typer | type-annotated, zero boilerplate |
| Config | pydantic-settings | fails fast at startup on missing secrets |
| Logging | structlog | structured key-value, queryable in production |
| Testing | pytest + respx | 228 tests, 89% coverage, no network in unit suite |
| Quality | ruff, mypy, pre-commit | enforced on every commit |
| Packaging | uv | fast, reproducible |

---

## Repository layout

```
src/clasicheck/
  domain/          models, taxonomy, statistics, rendering  (pure Python, no framework deps)
  application/     extraction, ingestion, retrieval, stats  (use cases)
  ports/           LLMProvider, EmbeddingProvider, ListingRepository  (Protocol interfaces)
  adapters/
    llm/           ollama, openai, gemini
    embeddings/    ollama, cloud
    storage/       chromadb repository
    scraping/      ikman.lk SERP + ad-detail scraper, fixture loader
  graph/           AppraisalState, nodes, conditional edges, builder
  guardrails/      deterministic faithfulness check
  interfaces/
    api/           FastAPI app, routes, schemas
    web/           Jinja2 templates, Plotly.js dashboard + market index panel
    cli/           Typer app (ingest, appraise)
  config.py        pydantic-settings
  logging.py       structlog setup
tests/
  unit/            fast, in-memory, no network (228 tests, <15s)
  integration/     requires ChromaDB + Ollama
  llm/             calls the configured LLM provider
  golden/          verdict regression set
  fakes.py         shared in-memory fakes satisfying all Ports
scripts/
  evaluate.py      live evaluation harness (fetches SERP, runs pipeline, reports metrics)
docs/
  architecture.md  ai-engineering.md  decisions.md  evaluation.md  retrospective.md
  eval_results.json               raw per-listing evaluation data
  diagrams/        system-overview.png  layers.png  appraisal-graph.png  ingestion-sequence.png
```

---

## Configuration

All settings load from environment variables via pydantic-settings. `.env` is never committed; `.env.example` documents every variable.

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama`, `openai`, or `gemini` |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server address |
| `OLLAMA_LLM_MODEL` | `llama3.1` | Chat model name |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embedding model name |
| `OPENAI_API_KEY` | _(none)_ | Required when `LLM_PROVIDER=openai` |
| `GEMINI_API_KEY` | _(none)_ | Required when `LLM_PROVIDER=gemini` |
| `CHROMA_PATH` | `./chroma_data` | ChromaDB persistence directory |
| `RETRIEVAL_TOP_K` | `20` | Comparables to retrieve per appraisal |
| `RETRIEVAL_MIN_COMPARABLES` | `3` | Minimum required for a verdict |

---

## API reference (selected endpoints)

```bash
# Health check
curl http://localhost:8000/health

# Appraise a listing
curl -s -X POST http://localhost:8000/appraise \
  -H "Content-Type: application/json" \
  -d '{"title":"Dell XPS 15","description":"i7, 16GB, 512GB SSD, used","price_lkr":148000,"source_url":"https://ikman.lk/1"}'

# Start a background scrape job (returns immediately)
curl -s -X POST http://localhost:8000/ingest/start \
  -H "Content-Type: application/json" \
  -d '{"category_url":"https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&enum.item_type=laptop"}'

# Poll job status
curl http://localhost:8000/ingest/status/<job_id>

# Market index stats (cached, pass ?refresh=true to recompute)
curl http://localhost:8000/api/stats
```

---

## Running tests

```bash
make test                              # unit suite -- fast, no network, no Ollama
uv run pytest -m integration           # requires running ChromaDB + Ollama
uv run pytest -m llm                   # calls the configured LLM provider
uv run python scripts/evaluate.py      # live SERP evaluation (fetches 20 real ads)
```

---

## License

MIT. See [LICENSE](LICENSE).
