import logging

import pytest
import structlog

from clasicheck.logging import bind_context, configure_logging, mask_secrets


@pytest.mark.unit
def test_configure_logging_sets_up_structlog() -> None:
    configure_logging(level="DEBUG", use_json=False)
    log = structlog.get_logger("test")
    # Verify the logger is usable without raising
    log.info("hello", key="value")


@pytest.mark.unit
def test_configure_logging_json_mode() -> None:
    configure_logging(level="INFO", use_json=True)
    log = structlog.get_logger("test")
    log.info("json mode active")


@pytest.mark.unit
def test_bind_context_returns_bound_logger() -> None:
    configure_logging(level="DEBUG", use_json=False)
    bound = bind_context(run_id="abc123", listing_id="L1")
    bound.info("context bound")


@pytest.mark.unit
def test_mask_secrets_hides_known_keys() -> None:
    event = {
        "openai_api_key": "sk-secret",
        "gemini_api_key": "gm-secret",
        "api_key": "raw-secret",
        "message": "normal value",
    }
    masked = mask_secrets(event)
    assert masked["openai_api_key"] == "***"
    assert masked["gemini_api_key"] == "***"
    assert masked["api_key"] == "***"
    assert masked["message"] == "normal value"


@pytest.mark.unit
def test_configure_logging_respects_level(caplog: pytest.LogCaptureFixture) -> None:
    configure_logging(level="WARNING", use_json=False)
    stdlib_logger = logging.getLogger("clasicheck")
    assert stdlib_logger.level == logging.WARNING
