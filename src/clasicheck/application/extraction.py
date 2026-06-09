"""Structured extraction service: LLM text to validated, normalized LaptopSpec."""

from typing import Any

import structlog
from pydantic import BaseModel, Field

from clasicheck.domain.models import LaptopSpec
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.ports.llm import LLMProvider

log = structlog.get_logger(__name__)


class _ExtractSchema(BaseModel):
    """LLM extraction target -- excludes scraper-only fields (listed_at)."""

    brand: str
    model: str
    cpu: str
    gpu: str
    ram_gb: int = Field(gt=0)
    storage_gb: int = Field(gt=0)
    storage_type: str
    condition: str
    price_lkr: float = Field(gt=0)
    source_url: str
    windows_included: bool = False
    warranty_months: int = Field(default=0, ge=0)


_EXTRACTION_PROMPT = """\
Extract laptop specifications from the listing below.

Title: {title}
Description: {description}
Price (LKR): {price_lkr}
URL: {source_url}

Rules:
- condition: "new" if the seller says brand new / sealed box / unopened; \
"refurbished" if reconditioned / renewed; otherwise "used"
- storage_type: "SSD" if NVMe / SSD / M.2 mentioned, "HDD" if HDD / hard disk, \
"eMMC" if eMMC
- windows_included: true ONLY if a Windows licence is explicitly mentioned
- warranty_months: number of months of seller/brand warranty stated (0 if none mentioned)
- gpu: use the full GPU name if discrete (e.g. "NVIDIA GeForce RTX 3060"); \
for integrated graphics write the exact string from the description \
(e.g. "Integrated Intel Graphics", "Intel Iris Xe", "AMD Radeon Graphics")
- If a field cannot be determined from the text use: \
brand/model/cpu/gpu/storage_type/condition -> "unknown", \
ram_gb/storage_gb -> minimum plausible positive integer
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
        listed_at: str | None = None,
    ) -> LaptopSpec:
        """Extract and normalize a LaptopSpec. Retries once on parse failure.

        listed_at is passed through from the scraper -- not extracted by the LLM.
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
                raw = self._llm.complete(prompt, schema=_ExtractSchema)
                if not isinstance(raw, dict):
                    raise ValueError(f"Expected dict from LLM, got {type(raw).__name__}")
                spec = self._build_spec(raw, listed_at=listed_at)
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
                    f"{prompt}\n\nPrevious attempt failed: {exc}\n" "Fix the values and try again."
                )

        raise ExtractionError(
            f"Extraction failed after 2 attempts for {source_url!r}: {last_error}"
        )

    def _build_spec(self, raw: dict[str, Any], *, listed_at: str | None) -> LaptopSpec:
        """Validate the raw dict and re-normalize tiers through the taxonomy."""
        return normalize_spec(
            brand=raw.get("brand", "unknown"),
            model=raw.get("model", "unknown"),
            cpu=raw.get("cpu", "unknown"),
            gpu=raw.get("gpu", "unknown"),
            ram_gb=int(raw.get("ram_gb", 1)),
            storage_gb=int(raw.get("storage_gb", 1)),
            storage_type=raw.get("storage_type", "unknown"),
            condition=raw.get("condition", "unknown"),
            price_lkr=float(raw.get("price_lkr", 1)),
            source_url=raw.get("source_url", ""),
            listed_at=listed_at,
            windows_included=bool(raw.get("windows_included", False)),
            warranty_months=int(raw.get("warranty_months", 0)),
        )
