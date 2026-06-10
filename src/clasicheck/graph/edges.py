"""Conditional edge functions: route the graph based on state contents."""

from typing import Literal

import structlog

from clasicheck.graph.state import AppraisalState
from clasicheck.guardrails.faithfulness import check_faithfulness

log = structlog.get_logger(__name__)

_NextAfterRetrieve = Literal["verdict", "retrieve", "end"]
_NextAfterVerdictNode = Literal["verdict", "render"]
_NextAfterVerdict = Literal["verdict", "end"]


def next_after_retrieve(
    state: AppraisalState,
    *,
    min_comparables: int,
    max_attempts: int,
) -> _NextAfterRetrieve:
    """Route after the retrieve node: retry on thin market, proceed or end otherwise."""
    n = len(state["comparables"])
    attempts = state["retrieval_attempts"]

    if n >= min_comparables:
        log.info("edge.after_retrieve.proceed", comparables=n)
        return "verdict"

    if attempts < max_attempts:
        log.info("edge.after_retrieve.retry", comparables=n, attempts=attempts)
        return "retrieve"

    log.warning("edge.after_retrieve.exhausted", comparables=n, attempts=attempts)
    return "end"


def next_after_verdict_node(
    state: AppraisalState,
    *,
    max_attempts: int,
) -> _NextAfterVerdictNode:
    """Route directly after the verdict node: retry if band inconsistency detected."""
    if state.get("band_violation") and state["verdict_attempts"] < max_attempts:
        log.info(
            "edge.after_verdict_node.band_retry",
            attempts=state["verdict_attempts"],
            violation=state["band_violation"],
        )
        return "verdict"
    return "render"


def next_after_verdict(
    state: AppraisalState,
    *,
    max_attempts: int,
) -> _NextAfterVerdict:
    """Route after the verdict node: end if guard passes, retry or end if it fails."""
    attempts = state["verdict_attempts"]
    target = state["target_spec"]
    stats = state["stats"]
    recommended_price = state["recommended_price"]
    rendered_text = state["rendered_text"]

    if target is None or stats is None or recommended_price is None or not rendered_text:
        log.warning("edge.after_verdict.no_output")
        return "end"

    violation = check_faithfulness(
        rendered_text=rendered_text,
        target=target,
        stats=stats,
        recommended_price=recommended_price,
        comparables=state["comparables"],
    )

    if violation is None:
        log.info("edge.after_verdict.pass")
        return "end"

    log.warning("edge.after_verdict.guard_fail", detail=violation.detail, attempts=attempts)
    if attempts < max_attempts:
        return "verdict"
    return "end"
