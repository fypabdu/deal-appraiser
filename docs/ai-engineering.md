# AI Engineering

This document covers the LLM-specific design: how the models are called, how retrieval works, and how the system defends against LLM failure modes.

---

## LLM usage

### Structured extraction (function calling)

When a listing is ingested, the LLM is asked to extract structured fields from free-form text. Rather than parsing prose output, the system uses **OpenAI function/tool calling**:

```python
# The LLM is given a Pydantic schema as the tool definition.
# It must respond by calling that tool -- the output is guaranteed JSON.
class _ExtractSchema(BaseModel):
    brand: str
    model: str
    cpu: str
    gpu: str
    ram_gb: int = Field(gt=0)
    storage_gb: int = Field(gt=0)
    storage_type: str          # "SSD" | "HDD" | "eMMC"
    condition: str             # "new" | "used" | "refurbished"
    windows_included: bool
    warranty_months: int
    ...
```

The prompt contains explicit rules to reduce ambiguity (e.g. "windows_included: true ONLY if a Windows licence is explicitly mentioned"). On parse failure the error is appended to the prompt and the LLM is asked to fix it (one retry).

**Why not parse free-form text?** Regex or heuristic parsers break on varied listing formats. Function calling constrains the output shape while leaving the field interpretation to the model.

### Verdict generation

The verdict node gives the LLM:
- The target listing's full spec (as JSON)
- Market statistics (median, IQR band, min, max)
- Every comparable listing with its price, RAM, storage, condition, GPU/CPU tier, and listing date
- A numbered ruleset (price band thresholds, spec adjustment rules, value addition weights)

The LLM returns a structured response: `verdict`, `recommended_price`, `verdict_reason`, `used_comparable_ids`.

**Why give the LLM the full comparables instead of just stats?** Stats alone cannot capture "this listing is new while all comparables are used" or "it has twice the RAM". The LLM uses the per-listing context to write a grounded, evidence-backed explanation.

---

![Ingestion sequence](diagrams/ingestion-sequence.png)

## Retrieval (Hybrid RAG)

The comparables search is not pure vector similarity. It uses a two-stage approach:

### Stage 1: Metadata pre-filter

Before any vector math, ChromaDB filters by:

1. **GPU tier** (e.g. `gpu_tier = "rtx_3060"`) -- ensures hardware-tier comparability
2. **CPU tier fallback** -- for integrated-GPU laptops where GPU tier is unknown, filter by CPU tier instead
3. **Condition** (e.g. `condition = "new"`) -- avoids comparing new listings to used ones

This is the critical step that prevents "everything is overpriced" verdicts. Without it, a brand-new Core i5 laptop would be compared against five-year-old used machines -- pulling the median down and making any new laptop look expensive.

### Stage 2: Cosine similarity ranking

Within the filtered pool, listings are ranked by the cosine similarity of their embeddings. The embedding captures the full spec as a JSON blob, so `nomic-embed-text` encodes the semantic meaning of the hardware description.

### Relaxed retry

If the filtered pool has fewer than `min_comparables` (default 3), the graph retries with `relaxed=True` -- which drops the metadata filters and lets embedding similarity alone select comparables. This handles thin markets (e.g. a rare GPU tier with only one or two indexed ads).

### Self-exclusion

The target listing is excluded from its own comparables by filtering out any result whose `source_url` matches the target. Without this, a listing already in the store would appear as its own nearest neighbour (similarity ~1.0) and skew the verdict.

---

## Hardware taxonomy

Raw GPU/CPU strings from listings are wildly inconsistent ("NVIDIA GeForce RTX 3060", "RTX3060", "3060 Ti"). The taxonomy normalizes them to a tier token and numeric rank:

```
"NVIDIA GeForce RTX 3060"  -->  tier="rtx_3060",  rank=15
"Intel Core i7-11800H"     -->  tier="i7_11th",   rank=14
"Integrated Intel Graphics" --> tier="intel_integrated", rank=3
```

The numeric rank enables relative comparisons (is this GPU stronger or weaker than the comparables?). The tier token is used as the ChromaDB metadata filter.

Without this normalization, vector similarity would be the only signal -- and two listings with the same brand/price but different GPU generations could appear as near-identical comparables.

---

## Faithfulness guardrail

After the LLM writes the verdict text, a **deterministic post-generation check** validates every large number in the output:

```python
# Every price figure in the rendered text must match one of these values
allowed = {
    target.price_lkr, stats.median, stats.low_band, stats.high_band,
    stats.min, stats.max, recommended_price,
    *[c.spec.price_lkr for c in comparables]
}
```

If any number in the text is not in the allowed set (within a tolerance of 1.0 LKR), the graph retries the verdict node with an error message. This prevents the LLM from hallucinating prices.

**Why deterministic instead of an LLM-as-judge approach?** Price figures are the core claim of the output. A rule-based check is fast (microseconds), free, and has no false negatives for this specific constraint. An LLM judge would add latency and cost for something a regex can solve.

---

## Prompt design principles

1. **Structured output over prose** -- schemas force the model to commit to typed values
2. **Explicit rules over implicit expectations** -- the extraction prompt spells out every edge case (what counts as "new", when to set `windows_included=true`)
3. **Evidence in context** -- the verdict prompt includes full comparable detail so the model can cite specific listings
4. **Error feedback loop** -- failed extractions append the error to the prompt and retry; the model can self-correct
5. **Grounded rendering** -- the final human text is built by `rendering.py` (pure Python), not the LLM, so figures cannot be hallucinated

---

## Provider abstraction

All LLM and embedding calls go through `Protocol` interfaces:

```python
class LLMProvider(Protocol):
    model_name: str
    def complete(self, prompt: str, *, schema: type | None = None) -> str | dict: ...

class EmbeddingProvider(Protocol):
    model_name: str
    def embed(self, text: str) -> list[float]: ...
```

Three LLM adapters are implemented (OpenAI, Ollama, Gemini). Switching providers is a single environment variable change with no code changes.

**Embeddings are always Ollama** (`nomic-embed-text`), regardless of which LLM is used. This is a deliberate constraint: the ChromaDB collection is built with a specific embedding model, and changing it would require re-indexing the entire database. Decoupling LLM selection from embedding model selection avoids this trap.

---

## Cost model

| Operation | Model | Approximate cost |
|---|---|---|
| Extraction (per listing) | gpt-4o-mini | ~$0.0003 |
| Verdict (per appraisal) | gpt-4o-mini | ~$0.001 |
| Embedding (per listing) | nomic-embed-text (local) | $0 |

Running a full scrape of ~400 ads costs roughly $0.12 in LLM calls. Appraisals cost less than $0.002 each.
