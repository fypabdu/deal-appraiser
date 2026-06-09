"""Structured logging configuration using structlog.

Console output uses the human-readable ConsoleRenderer (or JSON when
use_json=True). File handlers always write JSON for structured grep.

Log files (when log_dir is provided):
  app.log    -- all clasicheck logs at the configured level, 30-day rolling
  error.log  -- ERROR+ from all loggers, 90-day rolling
  scrape.log -- clasicheck.adapters.scraping.* only, 14-day rolling
  llm.log    -- clasicheck.adapters.llm.* and .embeddings.*, 14-day rolling
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Any

import structlog

_SECRET_KEYS = frozenset(
    {
        "api_key",
        "openai_api_key",
        "gemini_api_key",
        "password",
        "secret",
        "token",
    }
)


def mask_secrets(event: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of event with known secret keys replaced by '***'."""
    return {k: "***" if k in _SECRET_KEYS else v for k, v in event.items()}


def _mask_processor(logger: Any, method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    return mask_secrets(event_dict)


class _PrefixFilter(logging.Filter):
    """Pass only records whose logger name starts with one of the given prefixes."""

    def __init__(self, *prefixes: str) -> None:
        super().__init__()
        self._prefixes = prefixes

    def filter(self, record: logging.LogRecord) -> bool:
        return any(record.name.startswith(p) for p in self._prefixes)


def _timed_rotating(
    path: Path,
    formatter: logging.Formatter,
    *,
    level: int = logging.DEBUG,
    backup_count: int = 30,
    filter_: logging.Filter | None = None,
) -> logging.Handler:
    handler = logging.handlers.TimedRotatingFileHandler(
        path,
        when="midnight",
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setFormatter(formatter)
    handler.setLevel(level)
    if filter_ is not None:
        handler.addFilter(filter_)
    return handler


def configure_logging(
    *,
    level: str = "INFO",
    use_json: bool = False,
    log_dir: Path | None = None,
) -> None:
    """Configure structlog and stdlib logging with optional file sinks.

    Call once at application startup. Subsequent calls reconfigure in place,
    which is useful in tests where each case may need a different level.

    Args:
        level: Minimum log level string (DEBUG, INFO, WARNING, ERROR).
        use_json: When True the console handler emits JSON; otherwise
            human-readable console output.
        log_dir: Directory for rotating log files. When None, file logging
            is disabled and only the console handler is active.
    """
    log_level = getattr(logging, level.upper(), logging.INFO)

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _mask_processor,
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )

    json_renderer: Any = structlog.processors.JSONRenderer()
    console_renderer: Any = json_renderer if use_json else structlog.dev.ConsoleRenderer()

    def _make_formatter(renderer: Any) -> structlog.stdlib.ProcessorFormatter:
        return structlog.stdlib.ProcessorFormatter(
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                renderer,
            ],
            foreign_pre_chain=shared_processors,
        )

    console_formatter = _make_formatter(console_renderer)
    json_formatter = _make_formatter(json_renderer)

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(console_formatter)
    console_handler.setLevel(log_level)

    handlers: list[logging.Handler] = [console_handler]

    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)

        # All clasicheck logs at configured level.
        handlers.append(
            _timed_rotating(
                log_dir / "app.log",
                json_formatter,
                level=log_level,
                backup_count=30,
            )
        )

        # ERROR+ from every logger -- long retention for post-mortem.
        handlers.append(
            _timed_rotating(
                log_dir / "error.log",
                json_formatter,
                level=logging.ERROR,
                backup_count=90,
            )
        )

        # Scraping adapter: ikman fetch/parse/cache events.
        handlers.append(
            _timed_rotating(
                log_dir / "scrape.log",
                json_formatter,
                level=log_level,
                backup_count=14,
                filter_=_PrefixFilter("clasicheck.adapters.scraping"),
            )
        )

        # LLM and embedding adapter calls: latency, token counts, retries.
        handlers.append(
            _timed_rotating(
                log_dir / "llm.log",
                json_formatter,
                level=log_level,
                backup_count=14,
                filter_=_PrefixFilter(
                    "clasicheck.adapters.llm",
                    "clasicheck.adapters.embeddings",
                ),
            )
        )

    root = logging.getLogger()
    root.handlers = handlers
    root.setLevel(log_level)
    logging.getLogger("clasicheck").setLevel(log_level)


def bind_context(**kwargs: Any) -> structlog.BoundLogger:
    """Return a logger with the given key-value pairs bound as context."""
    logger: structlog.BoundLogger = structlog.get_logger()
    return logger.bind(**kwargs)
