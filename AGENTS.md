# AGENTS.md

Operating manual for any AI agent or human working on ClasiCheck. Read this fully before starting work. Claude Code reads CLAUDE.md, which points here.

## 1. Prime directives

1. Work one task at a time, by ID, in the order given in `docs/IMPLEMENTATION_PLAN.md`. Do not start a task before its dependencies are complete.
2. Test driven. Run the relevant tests before changing code, write a failing test for new behavior, then make it pass. A task is not done until the full suite is green.
3. Be frugal with tokens and tool calls. Read only what the current task needs. See section 7.
4. Never commit or push without an explicit confirmation of the suggested commit message from the user. See section 9.
5. No em dashes anywhere in code, comments, or docs. Use commas, parentheses, or colons instead.

## 2. Environment (WSL2 Ubuntu)

- OS: Ubuntu on WSL2. All commands assume a bash shell inside WSL.
- Python: 3.11 or newer.
- Dependency and virtual environment manager: uv. The environment lives in `.venv` at the repository root.
- Local model runtime: Ollama, reachable at the host set in configuration.
- Common commands run through the Makefile or `uv run`:
  - `make setup` creates the venv and installs dependencies from the lock file.
  - `make test` runs the test suite.
  - `make lint` runs ruff and mypy.
  - `make format` applies formatting.
  - `make run-api` starts the FastAPI app and dashboard.
  - `make run-cli ARGS="appraise ..."` runs the CLI.
- For ad hoc commands, activate the venv with `source .venv/bin/activate`.

## 3. Per task workflow

For every task in the plan:

1. Read the task entry: Goal, Depends on, Touches, Steps, Tests, Done when, Commit.
2. Baseline. Run the relevant tests. They must be green before you start. If they are red, stop and report.
3. Write a failing test that captures the new behavior (red).
4. Implement the minimal code to pass it (green). Keep changes inside the files listed under Touches unless the task says otherwise.
5. Refactor for clarity while keeping tests green.
6. Run the full suite plus lint and type checks. All must pass.
7. Update any docs the change affects (docstrings, README, plan status).
8. Suggest a commit message in the required format and wait for confirmation.
9. On confirmation, commit and push, then mark the task done.

## 4. Coding standards

- SOLID, applied here:
  - Single responsibility: one module per concern (extraction, retrieval, statistics, rendering, and so on).
  - Open closed: add providers and adapters behind interfaces, do not edit core logic to add a model vendor.
  - Liskov: every provider and repository honors its interface contract, verified by shared contract tests.
  - Interface segregation: small focused ports (LLMProvider, EmbeddingProvider, ListingRepository, Scraper).
  - Dependency inversion: core services depend on interfaces, concrete adapters are injected at the edges.
- Clean code: small functions, clear names, no dead code, no premature abstraction.
- Type hints everywhere. mypy must pass.
- Comments explain why, not what. The code shows what it does, the comment explains the reason or the trade off.
- No hard coded paths, no magic numbers. Use named constants or configuration.

## 5. Logging

- Use structlog with structured key value context. No bare print statements in library code.
- Bind context early (run id, listing id, graph node, model name) and let it flow through the call.
- Levels: DEBUG for developer detail, INFO for lifecycle events, WARNING for recoverable issues, ERROR for failures with stack context.
- Every external call (LLM, embeddings, vector store, scrape) logs start, outcome, duration, and key sizes (input length, number of comparables, token counts when the provider returns them).
- Never log secrets, API keys, or prompt content that contains them. Mask sensitive values.

## 6. Configuration and secrets

- All configuration flows through pydantic-settings, loaded from the environment and an optional `.env` file.
- `.env` is never committed. `.env.example` lists every variable with a safe placeholder and a comment.
- Required secrets fail fast at startup with a clear message naming the missing variable.
- Provider selection (local or cloud, which model) is configuration, not code.

## 7. Token and tool discipline

- Read the task first. Open only the files under Touches and their direct collaborators. Do not scan the whole repository.
- Prefer a targeted search for a symbol over reading an entire file. Read by line range when a file is large.
- Do not re read files that are already in context and unchanged.
- Do not paste large outputs. Summarize test runs (counts and failing names) and show only the failing assertion.
- Keep diffs minimal and scoped to the task. Avoid drive by edits.
- Treat the plan as the source of truth instead of re deriving context each step.

## 8. Testing standards

- Framework: pytest. The tests layout mirrors the package under `tests/`.
- Markers: `unit` (default, fast, no network), `integration` (touches Chroma or Ollama), `llm` (calls a model), `slow`. CI runs `unit` on every push, the rest on demand.
- Unit tests use fakes for providers and repositories. No real network in unit tests.
- Coverage target: 85 percent on core logic (services, statistics, rendering, guardrails). Adapters are covered by contract and integration tests.
- Model behavior is checked with DeepEval faithfulness as a secondary layer, and with the deterministic guardrail as the primary gate.
- A golden eval set under `tests/golden` anchors verdict regression checks.

## 9. Git workflow

- Conventional Commits. Format: `type(scope): short imperative summary`.
- Types: feat, fix, refactor, test, docs, chore, perf, ci, build.
- Scopes map to areas: scaffold, config, logging, models, taxonomy, providers, storage, retrieval, stats, ingest, graph, guardrails, eval, api, web, cli, docs, observability.
- Examples:
  - `feat(scraping): add ikman listing adapter`
  - `test(retrieval): cover adjacent gpu tier filtering`
  - `refactor(graph): extract verdict renderer from appraisal node`
  - `docs(readme): document WSL2 setup`
- One task is one logical commit where possible. Keep the subject in the imperative and under about 72 characters. Add a short body when the reason is not obvious.
- Procedure: finish the task, show the suggested message, wait for confirmation, then `git add` the task files, commit, and `git push`. Never commit secrets or the `.env` file.

## 10. Documentation

- Public modules, classes, and functions carry docstrings stating purpose, inputs, outputs, and failure modes.
- Update README and `docs/ARCHITECTURE.md` when a feature changes how the system is used or structured.
- Keep `docs/IMPLEMENTATION_PLAN.md` status current as tasks complete.
- No em dashes. The CI docs check fails the build if any are found.

## 11. Definition of done (every task)

- New behavior covered by tests, full suite green.
- ruff and mypy clean.
- Logging and docstrings added for new code.
- Docs updated where affected.
- Commit message confirmed, committed, and pushed.
