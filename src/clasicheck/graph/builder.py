"""Graph builder: wires nodes and edges into a compiled LangGraph StateGraph."""

from typing import Any

import structlog
from langgraph.graph import END, StateGraph

from clasicheck.domain.models import Verdict
from clasicheck.domain.rendering import render_verdict
from clasicheck.graph.edges import next_after_retrieve, next_after_verdict, next_after_verdict_node
from clasicheck.graph.nodes.parse_target import parse_target
from clasicheck.graph.nodes.retrieve import retrieve_and_stats
from clasicheck.graph.nodes.verdict import verdict_node
from clasicheck.graph.state import AppraisalState, initial_state
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)

_DEFAULT_TOP_K = 10
_DEFAULT_MIN_COMPARABLES = 3
_DEFAULT_MAX_RETRIEVAL = 2
_DEFAULT_MAX_VERDICT = 3  # budget covers: 1 band retry + 1 faithfulness retry


def build_graph(
    *,
    llm: LLMProvider,
    embeddings: EmbeddingProvider,
    repository: ListingRepository,
    top_k: int = _DEFAULT_TOP_K,
    min_comparables: int = _DEFAULT_MIN_COMPARABLES,
    max_retrieval_attempts: int = _DEFAULT_MAX_RETRIEVAL,
    max_verdict_attempts: int = _DEFAULT_MAX_VERDICT,
) -> Any:
    """Return a compiled LangGraph StateGraph for the appraisal workflow."""

    def _parse(state: AppraisalState) -> AppraisalState:
        return parse_target(state, llm=llm)

    def _retrieve(state: AppraisalState) -> AppraisalState:
        return retrieve_and_stats(state, repository=repository, embeddings=embeddings, top_k=top_k)

    def _verdict(state: AppraisalState) -> AppraisalState:
        return verdict_node(state, llm=llm)

    def _render(state: AppraisalState) -> AppraisalState:
        spec = state["target_spec"]
        stats = state["stats"]
        verdict = state["verdict"]
        price = state["recommended_price"]
        if spec is None or stats is None or verdict is None or price is None:
            return state

        # Fallback override: band retries exhausted but violation persists.
        # This is the last line of defence; normally the retry path resolves it.
        if state.get("band_violation"):
            target_price = spec.price_lkr
            if target_price < stats.low_band and verdict == Verdict.OVERPRICED:
                log.warning(
                    "render.band_override_fallback",
                    price=target_price,
                    low_band=stats.low_band,
                )
                verdict = Verdict.GREAT_DEAL
            elif target_price > stats.high_band and verdict == Verdict.GREAT_DEAL:
                log.warning(
                    "render.band_override_fallback",
                    price=target_price,
                    high_band=stats.high_band,
                )
                verdict = Verdict.OVERPRICED

        text = render_verdict(
            target=spec,
            verdict=verdict,
            stats=stats,
            recommended_price=price,
            comparables=state["comparables"],
            verdict_reason=state.get("verdict_reason", ""),
        )
        return {**state, "verdict": verdict, "rendered_text": text}

    def _route_retrieve(state: AppraisalState) -> str:
        return next_after_retrieve(
            state, min_comparables=min_comparables, max_attempts=max_retrieval_attempts
        )

    def _route_after_verdict_node(state: AppraisalState) -> str:
        return next_after_verdict_node(state, max_attempts=max_verdict_attempts)

    def _route_verdict(state: AppraisalState) -> str:
        return next_after_verdict(state, max_attempts=max_verdict_attempts)

    graph: StateGraph[AppraisalState] = StateGraph(AppraisalState)
    graph.add_node("parse_target", _parse)
    graph.add_node("retrieve", _retrieve)
    graph.add_node("verdict", _verdict)
    graph.add_node("render", _render)

    graph.set_entry_point("parse_target")
    graph.add_edge("parse_target", "retrieve")
    graph.add_conditional_edges(
        "retrieve",
        _route_retrieve,
        {"verdict": "verdict", "retrieve": "retrieve", "end": END},
    )
    graph.add_conditional_edges(
        "verdict",
        _route_after_verdict_node,
        {"verdict": "verdict", "render": "render"},
    )
    graph.add_conditional_edges(
        "render",
        _route_verdict,
        {"verdict": "verdict", "end": END},
    )

    return graph.compile()


def run_appraisal(
    *,
    title: str,
    description: str,
    price_lkr: float,
    source_url: str,
    llm: LLMProvider,
    embeddings: EmbeddingProvider,
    repository: ListingRepository,
    top_k: int = _DEFAULT_TOP_K,
    min_comparables: int = _DEFAULT_MIN_COMPARABLES,
    max_retrieval_attempts: int = _DEFAULT_MAX_RETRIEVAL,
    max_verdict_attempts: int = _DEFAULT_MAX_VERDICT,
) -> AppraisalState:
    """Build and run the appraisal graph, returning the final state."""
    graph = build_graph(
        llm=llm,
        embeddings=embeddings,
        repository=repository,
        top_k=top_k,
        min_comparables=min_comparables,
        max_retrieval_attempts=max_retrieval_attempts,
        max_verdict_attempts=max_verdict_attempts,
    )
    seed = initial_state(
        title=title,
        description=description,
        price_lkr=price_lkr,
        source_url=source_url,
    )
    log.info("appraisal.start", url=source_url)
    result: AppraisalState = graph.invoke(seed)
    log.info("appraisal.done", verdict=result.get("verdict"), url=source_url)
    return result
