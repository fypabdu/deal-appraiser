"""Golden regression set: guards verdicts against model drift.

Add new entries to tests/golden/seed.json to extend coverage.
Each entry specifies a listing and an expected_verdict_band (list of acceptable Verdict values).
Run with: pytest -m llm
"""

import json
from pathlib import Path

import pytest

from clasicheck.domain.models import Verdict
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.graph.builder import run_appraisal
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider

_GOLDEN = Path(__file__).parent.parent / "golden" / "seed.json"


def _seeded_repo() -> FakeListingRepository:
    """Repo pre-loaded with a realistic price spread for the golden test specs."""
    repo = FakeListingRepository()
    embed = FakeEmbeddingProvider()
    prices = [180000, 200000, 210000, 220000, 240000, 260000, 280000, 300000]
    for i, price in enumerate(prices):
        spec = normalize_spec(
            brand="fake",
            model=f"fake-{i}",
            cpu="fake",
            gpu="fake",
            ram_gb=1,
            storage_gb=1,
            storage_type="SSD",
            condition="used",
            price_lkr=float(price),
            source_url=f"https://ikman.lk/{i}",
        )
        repo.upsert(f"id-{i}", spec, embed.embed(spec.model_dump_json()))
    return repo


def _load_cases() -> list[tuple[str, str, float, str, list[str]]]:
    cases = json.loads(_GOLDEN.read_text())
    return [
        (
            c["title"],
            c["description"],
            float(c["price_lkr"]),
            c["source_url"],
            c["expected_verdict_band"],
        )
        for c in cases
    ]


@pytest.mark.llm
@pytest.mark.parametrize("title,description,price_lkr,source_url,band", _load_cases())
def test_golden_verdict_in_expected_band(
    title: str,
    description: str,
    price_lkr: float,
    source_url: str,
    band: list[str],
) -> None:
    state = run_appraisal(
        title=title,
        description=description,
        price_lkr=price_lkr,
        source_url=source_url,
        llm=FakeLLMProvider(),
        embeddings=FakeEmbeddingProvider(),
        repository=_seeded_repo(),
    )
    verdict = state.get("verdict")
    acceptable = {Verdict(v) for v in band}
    assert verdict in acceptable, (
        f"Expected verdict in {band}, got {verdict!r}. "
        f"Rendered: {state.get('rendered_text', '')[:200]}"
    )
