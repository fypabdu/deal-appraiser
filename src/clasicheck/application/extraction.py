"""Structured extraction service: LLM text to validated, normalized LaptopSpec."""

from typing import Any

import structlog

from clasicheck.domain.models import LaptopSpec
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.ports.llm import LLMProvider

log = structlog.get_logger(__name__)

_EXTRACTION_PROMPT = """\
Extract laptop specifications from the listing below. Return only valid JSON.

Title: {title}
Description: {description}
Price (LKR): {price_lkr}
URL: {source_url}

Return a JSON object with these fields:
brand, model, cpu, gpu, ram_gb (integer), storage_gb (integer), storage_type,
condition (new/used/refurbished), price_lkr (number), source_url,
cpu_tier (use "unknown" if unsure), gpu_tier (use "unknown" if unsure),
cpu_rank (integer, 0 if unknown), gpu_rank (integer, 0 if unknown).
"""


class ExtractionError(Exception):
    """Raised when extraction fails after all retries are exhausted."""


class ExtractionService:
    """Extracts a normalized LaptopSpec from raw listing text using an LLM."""

    def __init__(self, *, llm: LLMProvider) -> None:
        self._llm = llm

    def extract(
        self,
        *,
        title: str,
        description: str,
        price_lkr: float,
        source_url: str,
    ) -> LaptopSpec:
        """Extract and normalize a LaptopSpec. Retries once on parse failure.

        Raises ExtractionError when both attempts fail.
        """
        prompt = _EXTRACTION_PROMPT.format(
            title=title,
            description=description,
            price_lkr=price_lkr,
            source_url=source_url,
        )
        log.info("extraction.start", model=self._llm.model_name, url=source_url)

        last_error: Exception | None = None
        for attempt in range(1, 3):
            try:
                raw = self._llm.complete(prompt, schema=LaptopSpec)
                if not isinstance(raw, dict):
                    raise ValueError(f"Expected dict from LLM, got {type(raw).__name__}")
                spec = self._build_spec(raw)
                log.info("extraction.done", model=self._llm.model_name, attempt=attempt)
                return spec
            except (ValueError, KeyError) as exc:
                last_error = exc
                log.warning(
                    "extraction.retry",
                    attempt=attempt,
                    error=str(exc),
                    model=self._llm.model_name,
                )
                prompt = (
                    f"{prompt}\n\nPrevious attempt failed: {exc}\n" "Fix the JSON and try again."
                )

        raise ExtractionError(
            f"Extraction failed after 2 attempts for {source_url!r}: {last_error}"
        )

    def _build_spec(self, raw: dict[str, Any]) -> LaptopSpec:
        """Validate the raw dict and re-normalize tiers through the taxonomy."""
        cpu = raw.get("cpu", "")
        gpu = raw.get("gpu", "")
        return normalize_spec(
            brand=raw.get("brand", "unknown"),
            model=raw.get("model", "unknown"),
            cpu=cpu,
            gpu=gpu,
            ram_gb=int(raw.get("ram_gb", 0)),
            storage_gb=int(raw.get("storage_gb", 0)),
            storage_type=raw.get("storage_type", "unknown"),
            condition=raw.get("condition", "unknown"),
            price_lkr=float(raw.get("price_lkr", 0)),
            source_url=raw.get("source_url", ""),
        )
