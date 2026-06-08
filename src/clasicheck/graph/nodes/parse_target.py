"""Parse target node: extracts a normalized LaptopSpec from the raw listing input."""

import structlog

from clasicheck.application.extraction import ExtractionError, ExtractionService
from clasicheck.graph.state import AppraisalState
from clasicheck.ports.llm import LLMProvider

log = structlog.get_logger(__name__)


def parse_target(state: AppraisalState, *, llm: LLMProvider) -> AppraisalState:
    """Extract a LaptopSpec from the raw listing fields and write it to state."""
    log.info("node.parse_target.start", url=state["raw_source_url"])
    extractor = ExtractionService(llm=llm)
    try:
        spec = extractor.extract(
            title=state["raw_title"],
            description=state["raw_description"],
            price_lkr=state["raw_price_lkr"],
            source_url=state["raw_source_url"],
        )
        log.info("node.parse_target.done", brand=spec.brand, model=spec.model)
        return {**state, "target_spec": spec}
    except ExtractionError as exc:
        log.error("node.parse_target.failed", error=str(exc))
        return {**state, "errors": [*state["errors"], f"parse_target: {exc}"]}
