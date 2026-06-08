# ClasiCheck Implementation Plan

## How to use this plan

Execute one task at a time, in order, by ID. Follow the per task workflow in [AGENTS.md](../AGENTS.md). Each task is sized to be completed and committed on its own. Do not begin a task until its dependencies are done.

Task IDs use the form `PREFIX-NN`, where the prefix names the area and the number is stable. If a task turns out too large, split it into `PREFIX-NNa` and `PREFIX-NNb` rather than renumbering the rest.

Each task lists:

- Goal: the outcome in one line.
- Depends on: task IDs that must be complete first.
- Touches: the only files you should open or create. This keeps token use low.
- Steps: the concrete work.
- Tests: what to write and run.
- Done when: the completion bar.
- Commit: the message to suggest, then commit and push on confirmation.

Phases run top to bottom: Scaffolding, Foundations, Providers, Storage and Retrieval, Ingestion, Graph, Guardrails and Evaluation, Interfaces, Documentation.

---

## Phase 0, Scaffolding (SCAF)

### SCAF-01 Initialize repository and seed docs
- Goal: create the repository skeleton and version the planning docs.
- Depends on: none.
- Touches: `.gitignore`, `LICENSE`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `docs/`, empty `src/clasicheck/` and `tests/` trees with package markers.
- Steps: run `git init`, add a Python `.gitignore` that ignores `.venv`, `__pycache__`, `.env`, the Chroma data directory, and caches, add a license, confirm the docs are present, and create the package and tests directories.
- Tests: none yet. Confirm `git status` is clean after the commit.
- Done when: the repository is initialized and the structure is present.
- Commit: `chore(scaffold): initialize repository and project docs`

### SCAF-02 Dependency and environment management with uv
- Goal: a reproducible environment and dependencies captured in files.
- Depends on: SCAF-01.
- Touches: `pyproject.toml`, `uv.lock`, `.python-version`, `Makefile`.
- Steps: define project metadata, pin Python 3.11+, declare runtime dependencies (pydantic, pydantic-settings, structlog, langgraph, chromadb, the ollama client, the chosen langchain integrations, fastapi, uvicorn, jinja2, typer, rich) and a dev group (pytest, pytest-cov, deepeval, ruff, mypy, pre-commit, respx, httpx), generate the lock file, and add Makefile targets.
- Tests: `make setup` builds the venv and installs from the lock, `uv run python -c "import clasicheck"` succeeds.
- Done when: a clean machine can reproduce the environment with one command.
- Commit: `build(scaffold): add uv project, dependencies, and Makefile`

### SCAF-03 Quality tooling configuration
- Goal: lint, format, type, and test settings in one place.
- Depends on: SCAF-02.
- Touches: `pyproject.toml` tool sections.
- Steps: configure ruff (lint and format), mypy (strict where practical), pytest (markers unit, integration, llm, slow, and test paths), and coverage (source and threshold). Add a docs check that fails on the em dash character.
- Tests: `make lint` and `make test` run cleanly on the empty suite.
- Done when: tooling runs with zero errors on the skeleton.
- Commit: `chore(scaffold): configure ruff, mypy, pytest, and coverage`

### SCAF-04 Pre commit hooks
- Goal: catch issues before they are committed.
- Depends on: SCAF-03.
- Touches: `.pre-commit-config.yaml`.
- Steps: add hooks for ruff, ruff format, mypy, and the em dash check, then install with `pre-commit install`.
- Tests: `pre-commit run --all-files` passes.
- Done when: hooks run on commit.
- Commit: `chore(scaffold): add pre commit hooks`

### SCAF-05 Continuous integration
- Goal: automated checks on every push.
- Depends on: SCAF-03.
- Touches: `.github/workflows/ci.yml`.
- Steps: on push and pull request, set up Python and uv, install, then run lint, type checks, and the unit suite with coverage. Exclude integration and llm markers by default.
- Tests: the first push is green.
- Done when: CI gates the repository.
- Commit: `ci(scaffold): add GitHub Actions for lint, type, and tests`

---

## Phase 1, Foundations (CORE)

### CORE-01 Settings and secrets
- Goal: typed configuration from the environment.
- Depends on: SCAF-02.
- Touches: `src/clasicheck/config.py`, `.env.example`, `tests/unit/test_config.py`.
- Steps: a pydantic-settings model covering provider selection, model names, the Ollama host, optional cloud keys, the Chroma path, the log level, and retrieval thresholds. Fail fast when a required secret for the selected provider is missing.
- Tests: defaults load, a missing cloud key raises a clear error when cloud is selected, env overrides apply.
- Done when: settings load and validate under unit tests.
- Commit: `feat(config): add typed settings and env example`

### CORE-02 Structured logging
- Goal: structured logging available everywhere.
- Depends on: CORE-01.
- Touches: `src/clasicheck/logging.py`, `tests/unit/test_logging.py`.
- Steps: configure structlog (timestamp, level, a console or JSON renderer by env), a helper to bind context, and masking for known secret keys.
- Tests: a log call emits the expected keys, secrets are masked.
- Done when: a single import gives a configured, context aware logger.
- Commit: `feat(logging): add structured logging with context binding`

### CORE-03 Domain models
- Goal: the typed vocabulary of the system.
- Depends on: CORE-01.
- Touches: `src/clasicheck/domain/models.py`, `tests/unit/test_models.py`.
- Steps: Pydantic models for RawListing, LaptopSpec (brand, model, cpu, gpu, ram_gb, storage_gb, storage_type, condition, price_lkr, source_url, cpu and gpu tier ranks), MarketStats, Comparable, RetrievalResult, the Verdict enum, and Appraisal. Add validation such as a positive price.
- Tests: valid construction, validation errors, serialization round trip.
- Done when: the models are stable and validated.
- Commit: `feat(models): add core domain models`

### CORE-04 Spec taxonomy and normalization
- Goal: turn messy hardware strings into canonical tokens and ranks.
- Depends on: CORE-03.
- Touches: `src/clasicheck/domain/taxonomy.py`, `tests/unit/test_taxonomy.py`.
- Steps: canonical maps for CPU and GPU to a tier token and a numeric rank, helpers to bucket RAM and storage, and a normalizer that handles case, spacing, and synonyms with a safe fallback for unknowns.
- Tests: messy inputs map to the expected tokens and ranks, unknowns are handled.
- Done when: normalization is deterministic and covered.
- Commit: `feat(taxonomy): add cpu and gpu canonicalization and ranks`

---

## Phase 2, Providers (PROV)

### PROV-01 Provider ports and fakes
- Goal: vendor neutral interfaces for models.
- Depends on: CORE-03.
- Touches: `src/clasicheck/ports/llm.py`, `src/clasicheck/ports/embeddings.py`, `tests/fakes.py`, `tests/unit/test_ports_contract.py`.
- Steps: define LLMProvider and EmbeddingProvider protocols, build deterministic fakes, and write the shared contract tests any implementation must pass.
- Tests: the fakes satisfy the contract tests.
- Done when: the core can depend on interfaces alone.
- Commit: `feat(providers): define llm and embedding ports with fakes`

### PROV-02 Ollama embedding adapter
- Goal: local embeddings.
- Depends on: PROV-01, CORE-02.
- Touches: `src/clasicheck/adapters/embeddings/ollama.py`, `tests/integration/test_ollama_embeddings.py`.
- Steps: call Ollama nomic-embed-text, return vectors, report the model name and dimension, and log timing.
- Tests: an integration test marked `integration` against a running Ollama, and a unit test for error handling with a stubbed client.
- Done when: the adapter satisfies the embedding contract.
- Commit: `feat(embeddings): add ollama embedding adapter`

### PROV-03 Ollama chat adapter
- Goal: local reasoning and extraction.
- Depends on: PROV-01.
- Touches: `src/clasicheck/adapters/llm/ollama.py`, `tests/unit/test_ollama_llm.py`.
- Steps: chat completion with JSON structured output mapped to LLMProvider, with model and latency logged.
- Tests: a unit test with a stubbed client returning JSON, an integration test marked `llm`.
- Done when: the adapter satisfies the LLM contract.
- Commit: `feat(providers): add ollama chat adapter`

### PROV-04 Cloud adapters
- Goal: cloud reasoning and embeddings as a swap in option.
- Depends on: PROV-01, CORE-01.
- Touches: `src/clasicheck/adapters/llm/openai.py`, `src/clasicheck/adapters/llm/gemini.py`, `src/clasicheck/adapters/embeddings/cloud.py`, `tests/unit/test_cloud_adapters.py`.
- Steps: implement the ports against the cloud SDKs using structured output, read keys from settings, and never log keys.
- Tests: unit tests with mocked HTTP through respx, contract tests pass with recorded responses.
- Done when: cloud and local are interchangeable behind the ports.
- Commit: `feat(providers): add cloud llm and embedding adapters`

### PROV-05 Provider factory
- Goal: build the configured providers from settings.
- Depends on: PROV-02, PROV-03, PROV-04.
- Touches: `src/clasicheck/adapters/factory.py`, `tests/unit/test_factory.py`.
- Steps: select and construct the providers from configuration, and surface a clear error for invalid combinations.
- Tests: the factory returns the right adapter per config, bad config raises.
- Done when: switching providers is a configuration change.
- Commit: `feat(providers): add configuration driven provider factory`

### PROV-06 Structured extraction service
- Goal: reliable raw text to LaptopSpec.
- Depends on: PROV-05, CORE-04.
- Touches: `src/clasicheck/application/extraction.py`, `tests/unit/test_extraction.py`.
- Steps: bind the LLM to the LaptopSpec schema, validate the output, retry once with the validation error fed back, then normalize through the taxonomy.
- Tests: a valid extraction, a malformed then corrected case, and a persistent failure that raises.
- Done when: extraction is schema safe and normalized.
- Commit: `feat(extraction): add schema bound extraction with retry`

---

## Phase 3, Storage and Retrieval (STORE, RETR, STAT)

### STORE-01 Repository port and fake
- Goal: a vendor neutral listing store.
- Depends on: CORE-03.
- Touches: `src/clasicheck/ports/repository.py`, `tests/fakes.py`, `tests/unit/test_repository_contract.py`.
- Steps: a ListingRepository port (upsert, filter then rank, count, collection info), an in memory fake, and contract tests.
- Tests: the fake satisfies the contract.
- Done when: services can depend on the port.
- Commit: `feat(storage): define listing repository port and fake`

### STORE-02 ChromaDB adapter
- Goal: the local persistent vector store.
- Depends on: STORE-01, PROV-02.
- Touches: `src/clasicheck/adapters/storage/chroma.py`, `tests/integration/test_chroma.py`.
- Steps: a persistent client, store embeddings with spec fields as metadata, dedupe by content hash, tag the collection with the embedding model name and dimension, and refuse queries when the configured embedding model does not match the tag, prompting a re index.
- Tests: integration upsert and query, and the mismatch guard raises.
- Done when: storage is local, deduped, and embedding model safe.
- Commit: `feat(storage): add chromadb adapter with embedding model guard`

### RETR-01 Hybrid retrieval
- Goal: precise comparable selection.
- Depends on: STORE-01, CORE-04.
- Touches: `src/clasicheck/application/retrieval.py`, `tests/unit/test_retrieval.py`.
- Steps: filter on GPU tier (exact or adjacent), RAM, and storage buckets through metadata, then rank the filtered set by description embedding similarity, returning comparables with scores.
- Tests: a seeded fake store, adjacent tier inclusion, off tier exclusion, and ranking order.
- Done when: retrieval returns a defensible comparable set.
- Commit: `feat(retrieval): add hybrid metadata filter and embedding rank`

### STAT-01 Robust market statistics
- Goal: a baseline that resists outliers.
- Depends on: CORE-03.
- Touches: `src/clasicheck/domain/statistics.py`, `tests/unit/test_statistics.py`.
- Steps: median, inter quartile range, minimum, maximum, and sample size, a confidence band, a relative verdict threshold helper, and explicit handling for a small sample.
- Tests: known inputs to known outputs, the small sample path, and outlier resistance compared to a mean.
- Done when: statistics are correct and covered.
- Commit: `feat(stats): add robust market statistics`

---

## Phase 4, Ingestion (INGEST)

### INGEST-01 Scraper port and adapter
- Goal: bring listings in behind an interface.
- Depends on: CORE-03.
- Touches: `src/clasicheck/ports/scraper.py`, `src/clasicheck/adapters/scraping/ikman.py`, `src/clasicheck/adapters/scraping/fixtures.py`, `tests/unit/test_scraper.py`, `tests/fixtures/`.
- Steps: a Scraper port returning RawListing items, an adapter that wraps the existing scraper, a fixture loader for offline tests and demos, and parsing of title, price, description, and url.
- Tests: parse sample fixtures to RawListing, resilient to missing fields.
- Done when: scraping is swappable and testable offline.
- Commit: `feat(scraping): add scraper port, ikman adapter, and fixtures`

### INGEST-02 Ingestion pipeline
- Goal: end to end baseline building.
- Depends on: INGEST-01, PROV-06, STORE-02.
- Touches: `src/clasicheck/application/ingestion.py`, `tests/unit/test_ingestion.py`.
- Steps: orchestrate scrape, extract, normalize, embed, and upsert, idempotent by content hash, with structured progress logging and returned counts.
- Tests: an end to end run with fakes, dedupe on a re run, and isolation of a single failing listing.
- Done when: a command builds the local baseline.
- Commit: `feat(ingest): add ingestion pipeline with dedupe`

---

## Phase 5, Graph (GRAPH)

### GRAPH-01 Graph state
- Goal: the typed state the machine carries.
- Depends on: CORE-03.
- Touches: `src/clasicheck/graph/state.py`, `tests/unit/test_state.py`.
- Steps: a typed state with the target spec, comparables, stats, verdict, rendered text, attempt counters, and errors.
- Tests: construction and update semantics.
- Done when: the state type is stable.
- Commit: `feat(graph): define appraisal state schema`

### GRAPH-02 Parse target node
- Goal: turn the input ad into a spec.
- Depends on: GRAPH-01, PROV-06.
- Touches: `src/clasicheck/graph/nodes/parse_target.py`, `tests/unit/test_parse_target.py`.
- Steps: a node that wraps extraction to fill the target spec, with entry and result logging.
- Tests: a valid ad produces a spec, a failure is recorded in state.
- Done when: the node is covered with the fake provider.
- Commit: `feat(graph): add parse target node`

### GRAPH-03 Retrieve and stats node
- Goal: gather comparables and the baseline.
- Depends on: GRAPH-01, RETR-01, STAT-01.
- Touches: `src/clasicheck/graph/nodes/retrieve.py`, `tests/unit/test_retrieve_node.py`.
- Steps: run hybrid retrieval, compute statistics, and write both to state with the sample size.
- Tests: the node fills comparables and stats from a seeded store.
- Done when: the node is covered.
- Commit: `feat(graph): add retrieval and statistics node`

### GRAPH-04 Structured verdict node
- Goal: a constrained verdict, no free numbers.
- Depends on: GRAPH-03, PROV-05.
- Touches: `src/clasicheck/graph/nodes/verdict.py`, `tests/unit/test_verdict_node.py`.
- Steps: the model returns a typed verdict (enum, used comparable ids, recommended price drawn from computed values). Prose carries no invented figures.
- Tests: a stubbed model yields a valid verdict object, an out of range recommendation is rejected.
- Done when: the verdict is structured and validated.
- Commit: `feat(graph): add structured verdict node`

### GRAPH-05 Verdict renderer
- Goal: a grounded human explanation.
- Depends on: GRAPH-04.
- Touches: `src/clasicheck/domain/rendering.py`, `tests/unit/test_rendering.py`.
- Steps: a pure function that builds the explanation from computed stats and the verdict object using a template. Deterministic, no model call.
- Tests: the rendered text contains only computed figures, formatting is stable.
- Done when: rendering is pure and covered.
- Commit: `feat(graph): add grounded verdict renderer`

### GRAPH-06 Conditional edges
- Goal: adaptivity and self correction.
- Depends on: GRAPH-03, GRAPH-05, GUARD-01.
- Touches: `src/clasicheck/graph/edges.py`, `tests/unit/test_edges.py`.
- Steps: relax one constraint and retry retrieval when comparables are below the minimum (bounded), return to verdict when the guard fails (bounded), and fail clearly when attempts are exhausted.
- Tests: routing for the thin market path, the recovery path, and the exhausted path.
- Done when: the routing logic is covered.
- Commit: `feat(graph): add adaptive retrieval and self correction edges`

### GRAPH-07 Assemble graph
- Goal: a compiled, runnable graph.
- Depends on: GRAPH-06.
- Touches: `src/clasicheck/graph/builder.py`, `tests/unit/test_graph_e2e.py`.
- Steps: wire the nodes and edges into a compiled StateGraph and expose a run function.
- Tests: an end to end run with fakes covering the happy path, the thin market path, and a guard failure then recovery.
- Done when: a single call appraises a target.
- Commit: `feat(graph): assemble and compile the appraisal graph`

---

## Phase 6, Guardrails and Evaluation (GUARD, EVAL)

### GUARD-01 Deterministic faithfulness check
- Goal: reject any unsupported figure.
- Depends on: GRAPH-05, STAT-01.
- Touches: `src/clasicheck/guardrails/faithfulness.py`, `tests/unit/test_guardrail.py`.
- Steps: parse numbers and model names out of model authored text, assert each appears in the computed stats or the retrieved set, and return a pass or a structured violation. Hard fail on a mismatch.
- Tests: a passing case and several violating cases.
- Done when: the primary correctness gate is in place.
- Commit: `feat(guardrails): add deterministic faithfulness check`

### EVAL-01 DeepEval faithfulness
- Goal: a secondary behavioral check.
- Depends on: GRAPH-07.
- Touches: `tests/llm/test_faithfulness_deepeval.py`.
- Steps: wrap a graph run and feed the output and retrieval context to the DeepEval faithfulness metric as a marked check.
- Tests: the metric runs and reports a score under the `llm` marker.
- Done when: the secondary layer is wired in.
- Commit: `test(eval): add deepeval faithfulness check`

### EVAL-02 Golden regression set
- Goal: guard verdicts against drift.
- Depends on: GRAPH-07.
- Touches: `tests/golden/`, `tests/llm/test_golden.py`.
- Steps: a small set of listings with expected verdict bands, and a runner that asserts the graph lands in the expected band, with a note on how to extend the set.
- Tests: the golden runner passes on the seed set.
- Done when: regressions are caught.
- Commit: `test(eval): add golden regression set`

---

## Phase 7, Interfaces (API, WEB, CLI)

### API-01 FastAPI skeleton and wiring
- Goal: the single serving process.
- Depends on: CORE-02, GRAPH-07.
- Touches: `src/clasicheck/interfaces/api/app.py`, `src/clasicheck/interfaces/api/deps.py`, `tests/unit/test_api_health.py`.
- Steps: an app factory, a health route, dependency wiring that builds services from settings, and request logging middleware.
- Tests: the health route returns ok, dependencies resolve.
- Done when: the app starts and is testable.
- Commit: `feat(api): add fastapi app skeleton and dependency wiring`

### API-02 Appraise endpoint
- Goal: appraisal over HTTP.
- Depends on: API-01.
- Touches: `src/clasicheck/interfaces/api/routes/appraise.py`, `src/clasicheck/interfaces/api/schemas.py`, `tests/unit/test_api_appraise.py`.
- Steps: a POST that accepts a link or raw text, runs the graph, and returns the verdict, explanation, statistics, and comparables shaped for charts.
- Tests: a request returns a complete payload, bad input returns a clear error.
- Done when: the endpoint serves the full appraisal.
- Commit: `feat(api): add appraise endpoint`

### API-03 Ingest endpoint
- Goal: trigger ingestion over HTTP.
- Depends on: API-01, INGEST-02.
- Touches: `src/clasicheck/interfaces/api/routes/ingest.py`, `tests/unit/test_api_ingest.py`.
- Steps: a POST that triggers ingestion for a query or set of urls and returns counts, guarded for long runs.
- Tests: a request triggers the pipeline (faked) and returns counts.
- Done when: the baseline can be refreshed from the API.
- Commit: `feat(api): add ingest endpoint`

### WEB-01 Dashboard page
- Goal: the input and verdict view.
- Depends on: API-02.
- Touches: `src/clasicheck/interfaces/web/templates/index.html`, `src/clasicheck/interfaces/web/static/app.js`, `src/clasicheck/interfaces/api/app.py`.
- Steps: a page with an input for a link or text, a submit that calls the appraise API, and a panel that shows the textual verdict. Mount the static assets and template on the same process.
- Tests: the page renders, a basic interaction test where practical.
- Done when: a user can appraise from the browser.
- Commit: `feat(web): add dashboard page with appraisal input`

### WEB-02 Visualizations
- Goal: place the target in the market.
- Depends on: WEB-01.
- Touches: `src/clasicheck/interfaces/web/static/charts.js`, `src/clasicheck/interfaces/web/templates/index.html`.
- Steps: render explorable Plotly charts from the API payload, a price distribution with the target marked, a price against spec tier scatter with the target highlighted, and a box plot of median and inter quartile range, with hover showing the underlying ad.
- Tests: the chart data builder is unit tested, the page wires the payload to the charts.
- Done when: the dashboard explains where the deal sits.
- Commit: `feat(web): add market comparison visualizations`

### CLI-01 Typer CLI
- Goal: the same core from the terminal.
- Depends on: INGEST-02, GRAPH-07.
- Touches: `src/clasicheck/interfaces/cli/main.py`, `tests/unit/test_cli.py`.
- Steps: `ingest` and `appraise` commands over the same services, rich output that mirrors the node trace, and clear exit codes.
- Tests: the commands run against fakes through the Typer runner.
- Done when: the CLI mirrors the API.
- Commit: `feat(cli): add ingest and appraise commands`

---

## Phase 8, Documentation and polish (DOC)

### DOC-01 README finalize
- Goal: a portfolio ready front page.
- Depends on: WEB-02, CLI-01.
- Touches: `README.md`, `docs/assets/`.
- Steps: verified WSL2 setup, usage for the CLI, the API, and the dashboard, screenshots or a short cast, the design decisions summary, and a pass of the em dash check.
- Tests: the docs check passes, links resolve.
- Done when: a stranger can run the project from the README.
- Commit: `docs(readme): finalize usage, setup, and screenshots`

### DOC-02 Architecture finalize
- Goal: docs match the code.
- Depends on: GRAPH-07.
- Touches: `docs/ARCHITECTURE.md`, docstrings across modules.
- Steps: confirm the diagrams match the code, complete the docstrings, and document logging and observability.
- Tests: the docs check passes.
- Done when: the architecture doc is accurate.
- Commit: `docs(architecture): finalize diagrams and module docs`

### DOC-03 Optional tracing
- Goal: visibility into graph runs.
- Depends on: GRAPH-07.
- Touches: `src/clasicheck/observability.py`, docs.
- Steps: wire optional Langfuse or LangSmith tracing for graph runs behind configuration, and document how to enable it.
- Tests: tracing toggles on and off by config without affecting results.
- Done when: runs can be traced when enabled.
- Commit: `feat(observability): add optional graph tracing`

---

## Phase 9, Production readiness (RUN, DATA, UX, SCRAPE)

Tasks identified after completing the scaffolded build. These are required for the app to start, respond correctly, and be genuinely useful.

**Status:** RUN-01, RUN-02, RUN-03, DATA-01, UX-01, UX-02, UX-03 -- DONE. SCRAPE-01 and SCRAPE-02 are blocked on the user providing the ikman.lk URL structure and pagination pattern.

### RUN-01 Fix module-level app for uvicorn
- Goal: `make run-api` works without error.
- Depends on: API-01.
- Touches: `src/clasicheck/interfaces/api/app.py`.
- Steps: add a module-level `app = create_app()` so uvicorn can import `clasicheck.interfaces.api.app:app`.
- Tests: `make run-api` starts without ImportError; existing unit tests stay green.
- Done when: the server starts with a plain `make run-api`.
- Commit: `fix(api): expose module-level app for uvicorn`

### RUN-02 Graceful insufficient_data response on thin market
- Goal: the API never returns 500 when the store is empty or thin.
- Depends on: RUN-01.
- Touches: `src/clasicheck/interfaces/api/routes/appraise.py`, `src/clasicheck/domain/rendering.py`.
- Steps: when the graph ends with `verdict=None` or `stats=None`, build a synthetic `insufficient_data` response using whatever partial state is available rather than raising HTTPException 500.
- Tests: a request against an empty repository returns HTTP 200 with `verdict=insufficient_data`.
- Done when: no appraise request can produce a 500.
- Commit: `fix(api): return insufficient_data instead of 500 on thin market`

### RUN-03 Wire Settings into the graph via create_app
- Goal: `RETRIEVAL_TOP_K` and `RETRIEVAL_MIN_COMPARABLES` from `.env` are respected.
- Depends on: RUN-01.
- Touches: `src/clasicheck/interfaces/api/app.py`, `src/clasicheck/interfaces/cli/main.py`.
- Steps: pass `settings.retrieval_top_k` and `settings.retrieval_min_comparables` through to `run_appraisal` in both the API route and the CLI command.
- Tests: setting `RETRIEVAL_MIN_COMPARABLES=1` in the environment causes the graph to proceed with one comparable.
- Done when: all graph tuning parameters flow from settings, not hardcoded defaults.
- Commit: `fix(config): wire retrieval settings into graph and CLI`

### DATA-01 Expand seed fixture dataset
- Goal: enough listings to produce meaningful market statistics across at least three GPU tiers.
- Depends on: nothing.
- Touches: `tests/fixtures/sample_listings.json`.
- Steps: hand-craft at least 20 realistic listings covering three tiers (integrated/entry discrete/mid discrete), with realistic price spread per tier, varied RAM and storage configurations, and a mix of conditions. Prices should be in a plausible LKR range for the Sri Lankan market.
- Tests: ingesting the expanded fixture and appraising a target produces a non-`insufficient_data` verdict with stats drawn from at least three comparables.
- Done when: a fresh `make run-cli ARGS="ingest tests/fixtures/sample_listings.json"` seeds a store that produces a real verdict.
- Commit: `test(fixtures): expand seed dataset to 20+ listings across three tiers`

### UX-01 Dashboard thin-market message
- Goal: the user sees a helpful message instead of a blank result when data is sparse.
- Depends on: RUN-02.
- Touches: `src/clasicheck/interfaces/web/static/app.js`, `src/clasicheck/interfaces/web/templates/index.html`.
- Steps: when the API returns `verdict=insufficient_data`, display a clear panel explaining that the store does not have enough comparable listings and suggesting the user run ingestion first.
- Tests: the JS logic for the insufficient_data case is covered by a unit test using a mock response.
- Done when: an empty-store appraise shows the message rather than silence.
- Commit: `feat(web): show thin-market message on insufficient_data verdict`

### UX-02 Makefile setup copies .env.example
- Goal: a new developer runs `make setup` and gets a working `.env` without reading the docs.
- Depends on: nothing.
- Touches: `Makefile`.
- Steps: in the `setup` target, if `.env` does not exist, copy `.env.example` to `.env` and print a one-line notice.
- Tests: running `make setup` in a directory without `.env` creates the file.
- Done when: `make setup` is self-sufficient for a first run.
- Commit: `chore(setup): auto-create .env from example if missing`

### SCRAPE-01 Real ikman.lk scraper
- Goal: ingest live listings from ikman.lk instead of fixture files.
- Depends on: user providing the category URL structure and pagination pattern for ikman.lk computers/laptops.
- Touches: `src/clasicheck/adapters/scraping/ikman.py`, `tests/unit/test_ikman_scraper.py`.
- Steps: implement the `Scraper` port for ikman.lk. Fetch the laptops category page, paginate to a configurable limit, extract title, description, price, and URL from each listing. Handle missing fields, HTTP errors, and rate limits with logging and backoff.
- Tests: scraper is tested against saved HTML fixtures so no live network calls are needed in the unit suite.
- Done when: `IkmanScraper(category_url=..., max_pages=5).scrape()` yields `RawListing` objects and satisfies the `Scraper` protocol.
- Commit: `feat(scraping): add ikman.lk scraper with pagination`

### SCRAPE-02 Ingest endpoint accepts a live scrape job
- Goal: refresh the market baseline from the API or CLI without touching the filesystem.
- Depends on: SCRAPE-01.
- Touches: `src/clasicheck/interfaces/api/routes/ingest.py`, `src/clasicheck/interfaces/cli/main.py`, `tests/unit/test_api_ingest.py`.
- Steps: extend the ingest request schema to accept an optional `category_url` field in addition to `fixture_path`. When `category_url` is provided, use `IkmanScraper`. Add a corresponding `--url` option to the CLI `ingest` command.
- Tests: posting `{"category_url": "..."}` triggers the scraper path (faked) and returns counts.
- Done when: `POST /ingest` with a URL seeds the store from a live page.
- Commit: `feat(ingest): accept live category URL in addition to fixture path`

### UX-03 Background ingestion with status polling
- Goal: long scrape jobs do not block or time out the HTTP response.
- Depends on: SCRAPE-02.
- Touches: `src/clasicheck/interfaces/api/routes/ingest.py`, `src/clasicheck/interfaces/api/app.py`.
- Steps: move ingestion off the request thread using a `BackgroundTask`. Return a job ID immediately. Add a `GET /ingest/{job_id}` endpoint that returns the current counts and a `done` flag.
- Tests: the initial POST returns immediately with a job ID; polling the status endpoint returns counts that grow over time (tested with a slow fake scraper).
- Done when: a live scrape of 5+ pages completes in the background without a client timeout.
- Commit: `feat(ingest): run ingestion as background task with status endpoint`
