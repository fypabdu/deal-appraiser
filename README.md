# ClasiCheck

Automated market appraiser for local classified laptop ads. ClasiCheck turns messy, typo ridden listings into structured data, builds a local market baseline, and tells you whether a given ad is a good deal, a fair price, or overpriced. Every figure in an appraisal is grounded in real comparable listings, never invented by the model.

> Status: in active development. The build is sequenced in [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) and the design is described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## The problem

Buyers on local classified sites face unstructured, inconsistent listings. Specifications are buried in free text, hardware generations are mixed up, titles carry typos, and prices are arbitrary. Standard database queries cannot parse this, so judging fair value is manual, tedious, and error prone.

## The solution

ClasiCheck is a Python backend with three thin entry points (a local web dashboard, a REST API, and a CLI) over one shared core:

- Intelligent structuring: converts raw ad text into typed records (brand, model, CPU, GPU, RAM, storage, condition, price) using schema bound extraction.
- Hybrid retrieval: filters comparable listings on the attributes that actually drive price, then ranks by description similarity for soft signals such as condition and accessories.
- Grounded appraisal: a small state machine computes robust market statistics and produces a verdict whose numbers come only from computed values.
- Guardrails and evaluation: a deterministic check rejects any unsupported figure, with a secondary faithfulness check and a golden regression set.

## How it works

Ingestion runs in the background: scrape, extract, normalize, embed locally, and store. Appraisal runs interactively through a LangGraph state machine: parse the target ad, retrieve comparables, compute statistics, generate a structured verdict, render a grounded explanation, and validate it. The dashboard shows the explanation alongside explorable charts that place the target against the local market. Full detail is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tech stack

- Language: Python 3.11+
- Orchestration: LangGraph
- Vector store: ChromaDB (local, persistent)
- Embeddings: Ollama (nomic-embed-text) by default, cloud optional
- Reasoning: pluggable, local (Ollama) or cloud (OpenAI, Gemini), selected by configuration
- Interfaces: FastAPI (REST plus dashboard), Jinja2 templates, Plotly.js, Typer
- Configuration: pydantic-settings
- Logging: structlog
- Testing: pytest, DeepEval
- Quality: ruff, mypy, pre-commit, GitHub Actions
- Environment and packaging: uv

## Repository layout

```
.
  src/clasicheck/
    domain/          models, taxonomy, statistics, rendering, verdict rules
    application/     extraction, ingestion, retrieval, appraisal services
    ports/           llm, embeddings, repository, scraper interfaces
    adapters/
      llm/           ollama, openai, gemini
      embeddings/    ollama, cloud
      storage/       chromadb repository
      scraping/      ikman adapter, fixture loader
    graph/           state, nodes, edges, builder
    guardrails/      deterministic faithfulness checks
    interfaces/
      api/           fastapi app, routes, schemas
      web/           templates, static assets
      cli/           typer app
    config.py        settings
    logging.py       structlog setup
  tests/
    unit/  integration/  llm/  golden/  fixtures/
  docs/
    ARCHITECTURE.md  IMPLEMENTATION_PLAN.md
  .github/workflows/ci.yml
  pyproject.toml  uv.lock  .python-version  Makefile
  .env.example  .gitignore  .pre-commit-config.yaml
  README.md  AGENTS.md  CLAUDE.md  LICENSE
```

## Getting started (WSL2 Ubuntu)

Prerequisites: WSL2 with Ubuntu, Python 3.11 or newer, uv, and Ollama running locally.

1. Install dependencies and create the virtual environment: `make setup`
2. Pull the local models: `ollama pull nomic-embed-text` and a small chat model of your choice.
3. Copy `.env.example` to `.env` and adjust values. Leave cloud keys empty to run fully local.
4. Seed the market baseline with a fixture file: `make run-cli ARGS="ingest tests/fixtures/sample_listings.json"`
5. Start the API and dashboard: `make run-api`, then open `http://localhost:8000`.

## Configuration

All settings load from the environment through pydantic-settings. The `.env` file is never committed. The `.env.example` file documents every variable with a safe placeholder. Required secrets for the selected provider fail fast at startup with a clear message.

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

## Usage

**Dashboard:** open `http://localhost:8000` after `make run-api`, paste a listing title, description, price, and URL, then read the verdict and explore the comparison charts.

**API:**

```bash
curl -s http://localhost:8000/health
# {"status":"ok","version":"0.1.0"}

curl -s -X POST http://localhost:8000/appraise \
  -H "Content-Type: application/json" \
  -d '{"title":"Dell XPS 15","description":"i7, 16GB, 512GB SSD, used",
       "price_lkr":148000,"source_url":"https://ikman.lk/1"}'

curl -s -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{"fixture_path":"tests/fixtures/sample_listings.json"}'
```

**CLI:**

```bash
# Ingest listings from a fixture file
make run-cli ARGS="ingest tests/fixtures/sample_listings.json"

# Appraise a listing
make run-cli ARGS="appraise --title 'Dell XPS 15' --description 'i7 16GB used' --price 148000 --url https://ikman.lk/1"
```

## Testing

`make test` runs the fast unit suite. Integration and model backed tests are marked and run on demand. The deterministic guardrail is the primary correctness gate, DeepEval adds a secondary faithfulness layer, and a golden set guards against regressions.

## Engineering practices

Test driven development, SOLID boundaries with vendors kept at the edges, structured logging with rich context, configuration and secrets via environment variables, and Conventional Commits. Lint, type checks, and tests run in CI on every push.

## License

MIT. See LICENSE.
