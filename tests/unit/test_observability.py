"""Unit tests for optional graph tracing."""

import pytest

from clasicheck.observability import TracingProvider, configure_tracing


@pytest.mark.unit
def test_settings_has_trace_provider_field() -> None:
    from clasicheck.config import Settings

    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert hasattr(s, "trace_provider")
    assert s.trace_provider == TracingProvider.NONE


@pytest.mark.unit
def test_create_app_calls_configure_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[TracingProvider] = []

    def fake_configure(provider: TracingProvider = TracingProvider.NONE, **_: object) -> None:
        calls.append(provider)

    monkeypatch.setattr("clasicheck.interfaces.api.app.configure_tracing", fake_configure)
    from clasicheck.interfaces.api.app import create_app
    from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider

    create_app(
        llm_override=FakeLLMProvider(),
        embed_override=FakeEmbeddingProvider(),
        repo_override=FakeListingRepository(),
    )
    assert len(calls) == 1


@pytest.mark.unit
def test_tracing_disabled_by_default() -> None:
    configure_tracing(provider=TracingProvider.NONE)
    # No exception raised; tracing is a no-op when disabled


@pytest.mark.unit
def test_tracing_langsmith_sets_env_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGCHAIN_API_KEY", "fake-key")
    configure_tracing(provider=TracingProvider.LANGSMITH, project="test-project")
    import os

    assert os.environ.get("LANGCHAIN_TRACING_V2") == "true"
    assert os.environ.get("LANGCHAIN_PROJECT") == "test-project"


@pytest.mark.unit
def test_appraisal_works_with_tracing_disabled() -> None:
    from clasicheck.domain.taxonomy import normalize_spec
    from clasicheck.graph.builder import run_appraisal
    from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider

    configure_tracing(provider=TracingProvider.NONE)
    repo = FakeListingRepository()
    embed = FakeEmbeddingProvider()
    for i in range(4):
        spec = normalize_spec(
            brand="fake",
            model=f"m-{i}",
            cpu="fake",
            gpu="fake",
            ram_gb=1,
            storage_gb=1,
            storage_type="SSD",
            condition="used",
            price_lkr=140000.0 + i * 2000,
            source_url=f"https://x.com/{i}",
        )
        repo.upsert(f"id-{i}", spec, embed.embed(spec.model_dump_json()))

    state = run_appraisal(
        title="t",
        description="d",
        price_lkr=148000.0,
        source_url="https://x.com/t",
        llm=FakeLLMProvider(),
        embeddings=embed,
        repository=repo,
    )
    assert isinstance(state, dict)
