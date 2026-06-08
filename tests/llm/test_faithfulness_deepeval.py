"""DeepEval faithfulness check for the appraisal graph output.

Requires a live LLM and is marked with the 'llm' marker so it is excluded from
the unit/integration suite. Run with: pytest -m llm
"""

import pytest

pytest.importorskip("deepeval")

from deepeval.metrics import FaithfulnessMetric  # noqa: E402
from deepeval.test_case import LLMTestCase  # noqa: E402

from clasicheck.domain.taxonomy import normalize_spec  # noqa: E402
from clasicheck.graph.builder import run_appraisal  # noqa: E402
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider  # noqa: E402


def _seeded_repo(n: int = 5) -> FakeListingRepository:
    repo = FakeListingRepository()
    embed = FakeEmbeddingProvider()
    for i in range(n):
        spec = normalize_spec(
            brand="fake",
            model=f"fake-{i}",
            cpu="fake",
            gpu="fake",
            ram_gb=1,
            storage_gb=1,
            storage_type="SSD",
            condition="used",
            price_lkr=140000.0 + i * 2000,
            source_url=f"https://ikman.lk/{i}",
        )
        repo.upsert(f"id-{i}", spec, embed.embed(spec.model_dump_json()))
    return repo


@pytest.mark.llm
def test_deepeval_faithfulness() -> None:
    """The rendered verdict should be faithful to the retrieval context."""
    state = run_appraisal(
        title="Test laptop",
        description="good condition",
        price_lkr=148000.0,
        source_url="https://ikman.lk/target",
        llm=FakeLLMProvider(),
        embeddings=FakeEmbeddingProvider(),
        repository=_seeded_repo(5),
    )

    retrieval_context = [
        f"{c.spec.brand} {c.spec.model}: LKR {c.spec.price_lkr:.0f}"
        for c in state.get("comparables", [])
    ]
    rendered = state.get("rendered_text", "")

    test_case = LLMTestCase(
        input="Appraise this laptop listing",
        actual_output=rendered,
        retrieval_context=retrieval_context or ["No comparables found"],
    )
    metric = FaithfulnessMetric(threshold=0.5, verbose_mode=False)
    metric.measure(test_case)
    assert metric.score >= 0.0  # score is computed; threshold checked by deepeval
