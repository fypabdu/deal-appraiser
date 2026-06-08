# ClasiCheck

Automated market appraiser for local classified laptop ads. ClasiCheck turns messy, typo-ridden listings into structured data, builds a local market baseline, and tells you whether a given ad is a good deal, a fair price, or overpriced. Every figure in an appraisal is grounded in real comparable listings, never invented by the model.

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## The problem

Buyers on local classified sites face unstructured, inconsistent listings. Specifications are buried in free text, hardware generations are mixed up, titles carry typos, and prices are arbitrary. Standard database queries cannot parse this, so judging fair value is manual, tedious, and error prone.

## The solution

ClasiCheck is a Python backend with three thin entry points (a local web dashboard, a REST API, and a CLI) over one shared core:

- Intelligent structuring: converts raw ad text into typed records (brand, model, CPU, GPU, RAM, storage, condition, price) using schema-bound extraction.
- Hybrid retrieval: filters comparable listings on the attributes that actually drive price, then ranks by description embedding similarity for soft signals such as condition and accessories.
- Grounded appraisal: a small LangGraph state machine computes robust market statistics and produces a verdict whose numbers come only from computed values.
- Guardrails and evaluation: a deterministic faithfulness check rejects any unsupported figure, with a secondary DeepEval layer and a golden regression set.

## How it works

Ingestion runs in the background: scrape ikman.lk (or load a fixture file), extract structured specs with an LLM, normalize through a hardware taxonomy, embed locally, and store in ChromaDB. Appraisal runs interactively through a LangGraph graph: parse the target ad, retrieve comparables, compute statistics (median, IQR), generate a structured verdict, render a grounded explanation, and validate it. The dashboard places the target against the local market with Plotly charts.

## Tech stack

| Area | Choice |
|---|---|
| Language | Python 3.11+ |
| Orchestration | LangGraph |
| Vector store | ChromaDB (local, persistent) |
| Embeddings | Ollama (nomic-embed-text) by default, cloud optional |
| Reasoning | Pluggable: Ollama, OpenAI, or Gemini, selected by config |
| Interfaces | FastAPI, Jinja2, Plotly.js, Typer |
| Configuration | pydantic-settings |
| Logging | structlog (structured key-value) |
| Testing | pytest, DeepEval, respx |
| Quality | ruff, mypy, pre-commit, GitHub Actions |
| Packaging | uv |

## Repository layout

```
src/clasicheck/
  domain/          models, taxonomy, statistics, rendering
  application/     extraction, ingestion, retrieval services
  ports/           llm, embeddings, repository, scraper interfaces
  adapters/
    llm/           ollama, openai, gemini
    embeddings/    ollama, cloud
    storage/       chromadb repository
    scraping/      ikman.lk scraper, fixture loader
  graph/           state, nodes, edges, builder
  guardrails/      deterministic faithfulness check
  interfaces/
    api/           fastapi app, routes, schemas
    web/           jinja2 templates, static assets
    cli/           typer app
  config.py        pydantic-settings
  logging.py       structlog setup
tests/
  unit/  integration/  llm/  golden/  fixtures/
docs/
  ARCHITECTURE.md  IMPLEMENTATION_PLAN.md
```

## Getting started (WSL2 Ubuntu)

Prerequisites: WSL2 with Ubuntu, Python 3.11+, [uv](https://docs.astral.sh/uv/), and [Ollama](https://ollama.ai/) running locally.

```bash
# 1. Clone and install
git clone <repo-url> && cd deal-appraiser
make setup         # creates .venv, installs deps, copies .env.example -> .env

# 2. Pull local models
ollama pull nomic-embed-text
ollama pull llama3.1         # or any supported chat model

# 3. Edit .env if needed (defaults work for a standard local Ollama setup)
# nano .env

# 4. Seed the market baseline
make run-cli ARGS="ingest tests/fixtures/sample_listings.json"

# 5. Start the API and dashboard
make run-api
# open http://localhost:8000
```

## Configuration

All settings load from the environment via pydantic-settings. The `.env` file is never committed. `.env.example` documents every variable with a safe placeholder. Required secrets for the selected provider fail fast at startup with a clear message.

Key variables:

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

## Usage

### Dashboard

Open `http://localhost:8000` after `make run-api`. Paste a listing title, description, price, and URL, then read the verdict and explore the market comparison charts.

### CLI

```bash
# Ingest from a fixture file
make run-cli ARGS="ingest tests/fixtures/sample_listings.json"

# Ingest live from ikman.lk (uses cursor for incremental updates)
make run-cli ARGS="ingest --url 'https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&buy_now=0&urgent=0&page=1&enum.item_type=laptop' --cache-dir scrape_cache"

# Appraise a listing
make run-cli ARGS="appraise --title 'Dell XPS 15' --description 'i7 16GB used' --price 148000 --url https://ikman.lk/1"
```

### API

```bash
# Health check
curl -s http://localhost:8000/health
# {"status":"ok","version":"0.1.0"}

# Appraise a listing
curl -s -X POST http://localhost:8000/appraise \
  -H "Content-Type: application/json" \
  -d '{"title":"Dell XPS 15","description":"i7, 16GB, 512GB SSD, used",
       "price_lkr":148000,"source_url":"https://ikman.lk/1"}'

# Ingest from a fixture file (synchronous)
curl -s -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{"fixture_path":"tests/fixtures/sample_listings.json"}'

# Start a live scrape job (returns immediately with a job ID)
curl -s -X POST http://localhost:8000/ingest/start \
  -H "Content-Type: application/json" \
  -d '{"category_url":"https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&buy_now=0&urgent=0&page=1&enum.item_type=laptop"}'
# {"job_id":"<uuid>","status":"running","ingested":0,"skipped":0}

# Poll job status
curl -s http://localhost:8000/ingest/status/<job_id>
# {"job_id":"...","status":"done","ingested":87,"skipped":3}
```

## Live scraping

The ikman.lk scraper paginates the laptops category, extracts data from the embedded `window.initialData` JSON on each page (no separate API required), and saves raw SERP and ad-detail JSON to a local cache before any processing. A cursor stored in `cursor.json` ensures subsequent runs only fetch ads newer than the last run. The initial scrape is capped to ads from the current year by default.

## Testing

```bash
make test          # fast unit suite (no network, no Ollama)
uv run pytest -m integration   # requires running ChromaDB and Ollama
uv run pytest -m llm           # calls the configured LLM
```

The deterministic faithfulness guardrail is the primary correctness gate; DeepEval adds a secondary faithfulness check, and a golden set in `tests/golden/` guards against verdict regressions.

## Design decisions

**Why LangGraph for appraisal?** The graph captures retry logic (relax constraints on thin markets, self-correct on guardrail failure) as explicit edges rather than nested conditionals, making the control flow auditable.

**Why reject invented figures?** Hallucinated price claims would directly harm buyers. The deterministic guardrail parses every number from the rendered explanation and asserts it appears in the computed stats or the retrieved comparable set.

**Why local-first?** ChromaDB and Ollama run on a laptop with no cloud dependency, which matters for a Sri Lankan market tool where API costs are non-trivial.

**Why cursor-based scraping?** Classified listings are append-heavy. Storing the newest seen ad ID means incremental runs are O(new ads) rather than O(total history), keeping routine refreshes fast.

## Engineering practices

Test-driven development, SOLID boundaries with vendors at the edges, structured logging with rich context, configuration and secrets via environment variables only, and Conventional Commits. Lint, type checks, and the unit suite run in CI on every push.

## License

MIT. See LICENSE.
