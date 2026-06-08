"""Structured logging configuration using structlog."""

import logging
import sys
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


def configure_logging(*, level: str = "INFO", use_json: bool = False) -> None:
    """Configure structlog and the stdlib root logger.

    Call once at application startup. Subsequent calls reconfigure in place,
    which is useful in tests where each case may need a different level.
    """
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
        force=True,
    )
    logging.getLogger("clasicheck").setLevel(log_level)

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _mask_processor,
    ]

    if use_json:
        renderer: Any = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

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

    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(log_level)


def bind_context(**kwargs: Any) -> structlog.BoundLogger:
    """Return a logger with the given key-value pairs bound as context."""
    logger: structlog.BoundLogger = structlog.get_logger()
    return logger.bind(**kwargs)
