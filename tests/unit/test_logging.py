import logging
from pathlib import Path

import pytest
import structlog

from clasicheck.logging import bind_context, configure_logging, mask_secrets


@pytest.mark.unit
def test_configure_logging_sets_up_structlog() -> None:
    configure_logging(level="DEBUG", use_json=False)
    log = structlog.get_logger("test")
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


@pytest.mark.unit
def test_configure_logging_creates_log_files(tmp_path: Path) -> None:
    configure_logging(level="INFO", use_json=False, log_dir=tmp_path)
    log = structlog.get_logger("clasicheck.adapters.scraping.ikman")
    log.info("scrape.test")
    # Flush handlers so the write is committed before we check.
    for h in logging.getLogger().handlers:
        h.flush()
    assert (tmp_path / "app.log").exists()
    assert (tmp_path / "error.log").exists()
    assert (tmp_path / "scrape.log").exists()
    assert (tmp_path / "llm.log").exists()


@pytest.mark.unit
def test_scrape_log_receives_scraping_events(tmp_path: Path) -> None:
    configure_logging(level="DEBUG", use_json=False, log_dir=tmp_path)
    scrape_logger = structlog.get_logger("clasicheck.adapters.scraping.ikman")
    scrape_logger.info("ikman.serp.fetched", page=1, count=26)
    for h in logging.getLogger().handlers:
        h.flush()
    content = (tmp_path / "scrape.log").read_text()
    assert "ikman.serp.fetched" in content


@pytest.mark.unit
def test_llm_log_receives_llm_events(tmp_path: Path) -> None:
    configure_logging(level="DEBUG", use_json=False, log_dir=tmp_path)
    llm_logger = structlog.get_logger("clasicheck.adapters.llm.openai")
    llm_logger.info("llm.done", elapsed_s=1.2)
    for h in logging.getLogger().handlers:
        h.flush()
    content = (tmp_path / "llm.log").read_text()
    assert "llm.done" in content


@pytest.mark.unit
def test_scrape_log_does_not_receive_llm_events(tmp_path: Path) -> None:
    configure_logging(level="DEBUG", use_json=False, log_dir=tmp_path)
    llm_logger = structlog.get_logger("clasicheck.adapters.llm.openai")
    llm_logger.info("llm.start", model="gpt-4o-mini")
    for h in logging.getLogger().handlers:
        h.flush()
    content = (tmp_path / "scrape.log").read_text()
    assert "llm.start" not in content


@pytest.mark.unit
def test_error_log_receives_only_errors(tmp_path: Path) -> None:
    configure_logging(level="DEBUG", use_json=False, log_dir=tmp_path)
    log = structlog.get_logger("clasicheck.some.module")
    log.info("info event")
    log.error("error event")
    for h in logging.getLogger().handlers:
        h.flush()
    content = (tmp_path / "error.log").read_text()
    assert "error event" in content
    assert "info event" not in content


@pytest.mark.unit
def test_no_log_dir_disables_file_logging(tmp_path: Path) -> None:
    configure_logging(level="INFO", use_json=False, log_dir=None)
    assert not (tmp_path / "app.log").exists()
