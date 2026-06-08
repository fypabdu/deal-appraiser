"""Unit tests for the Typer CLI commands."""

from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from clasicheck.interfaces.cli.main import create_cli
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider

FIXTURES_PATH = Path(__file__).parent.parent / "fixtures" / "sample_listings.json"

runner = CliRunner()


def _cli() -> typer.Typer:
    return create_cli(
        llm_override=FakeLLMProvider(),
        embed_override=FakeEmbeddingProvider(),
        repo_override=FakeListingRepository(),
    )


@pytest.mark.unit
def test_ingest_command_returns_zero_exit() -> None:
    result = runner.invoke(_cli(), ["ingest", str(FIXTURES_PATH)])
    assert result.exit_code == 0


@pytest.mark.unit
def test_ingest_command_prints_counts() -> None:
    result = runner.invoke(_cli(), ["ingest", str(FIXTURES_PATH)])
    output = result.output.lower()
    assert "ingested" in output or "skipped" in output


@pytest.mark.unit
def test_ingest_missing_file_exits_nonzero() -> None:
    result = runner.invoke(_cli(), ["ingest", "/no/such/file.json"])
    assert result.exit_code != 0


@pytest.mark.unit
def test_appraise_command_returns_zero_exit() -> None:
    result = runner.invoke(
        _cli(),
        [
            "appraise",
            "--title",
            "Dell XPS 15 i7",
            "--description",
            "used good condition",
            "--price",
            "148000",
            "--url",
            "https://ikman.lk/target",
        ],
    )
    assert result.exit_code == 0
