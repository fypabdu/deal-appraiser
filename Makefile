.PHONY: setup test lint format run-api run-cli docs help

help:
	@echo "Available targets:"
	@echo "  setup      Create venv, install deps, and scaffold .env"
	@echo "  test       Run the unit test suite"
	@echo "  lint       Run ruff and mypy"
	@echo "  format     Apply ruff formatting"
	@echo "  run-api    Start the FastAPI app"
	@echo "  run-cli    Run the CLI (pass ARGS='...')"
	@echo "  docs       Re-render PlantUML diagrams to PNG"

setup:
	uv sync --all-groups
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Created .env from .env.example -- edit it with your settings before running"; \
	else \
		echo ".env already exists, skipping"; \
	fi

test:
	uv run pytest -m unit --cov=clasicheck --cov-report=term-missing -q

lint:
	uv run ruff check src/ tests/
	uv run mypy src/

format:
	uv run ruff format src/ tests/

run-api:
	uv run uvicorn clasicheck.interfaces.api.app:app --reload

run-cli:
	uv run clasicheck $(ARGS)

docs:
	java -jar docs/plantuml.jar -tpng docs/diagrams/*.puml
