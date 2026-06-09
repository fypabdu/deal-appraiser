"""Unit tests for the structured extraction service."""

from typing import Any

import pytest

from clasicheck.application.extraction import ExtractionError, ExtractionService
from clasicheck.domain.models import LaptopSpec


def _valid_spec_dict() -> dict[str, Any]:
    # Matches _ExtractSchema (no tier fields -- those are derived by normalize_spec)
    return {
        "brand": "Dell",
        "model": "XPS 15",
        "cpu": "Intel Core i7-11800H",
        "gpu": "NVIDIA GeForce RTX 3060",
        "ram_gb": 16,
        "storage_gb": 512,
        "storage_type": "SSD",
        "condition": "used",
        "price_lkr": 300000.0,
        "source_url": "https://ikman.lk/1",
        "windows_included": False,
        "warranty_months": 0,
    }


class SuccessfulLLM:
    """Always returns a valid spec dict when schema is provided."""

    model_name: str = "success-llm"

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        if schema is not None:
            return _valid_spec_dict()
        return "ok"


class MalformedThenFixedLLM:
    """First call raises ValueError; second call returns valid data."""

    model_name: str = "retry-llm"
    _calls: int = 0

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        self._calls += 1
        if self._calls == 1:
            raise ValueError("JSON parse failed: bad json")
        return _valid_spec_dict()


class AlwaysFailsLLM:
    """Always raises ValueError."""

    model_name: str = "failing-llm"

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        raise ValueError("JSON parse failed persistently")


@pytest.mark.unit
def test_extract_valid_returns_spec() -> None:
    service = ExtractionService(llm=SuccessfulLLM())
    spec = service.extract(
        title="Dell XPS 15",
        description="i7-11800H RTX 3060 16GB 512GB SSD",
        price_lkr=300000.0,
        source_url="https://ikman.lk/1",
    )
    assert isinstance(spec, LaptopSpec)
    assert spec.brand == "Dell"
    assert spec.cpu_tier != "unknown"


@pytest.mark.unit
def test_extract_retry_on_json_error() -> None:
    llm = MalformedThenFixedLLM()
    service = ExtractionService(llm=llm)
    spec = service.extract(
        title="Dell XPS 15",
        description="i7 RTX 3060 16GB",
        price_lkr=300000.0,
        source_url="https://ikman.lk/2",
    )
    assert isinstance(spec, LaptopSpec)
    assert llm._calls == 2


@pytest.mark.unit
def test_extract_persistent_failure_raises() -> None:
    service = ExtractionService(llm=AlwaysFailsLLM())
    with pytest.raises(ExtractionError):
        service.extract(
            title="Some laptop",
            description="specs unknown",
            price_lkr=100000.0,
            source_url="https://ikman.lk/3",
        )
