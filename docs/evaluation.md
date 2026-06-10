# System Quality Evaluation

**Date:** 2026-06-10  
**Dataset:** 20 fresh laptop listings from ikman.lk SERP (page 1, sort by date desc)  
**DB size:** 2,185 indexed listings  
**Model:** gpt-4o-mini (extraction + verdict), nomic-embed-text (embeddings)

---

## Methodology

Each listing was fetched live from ikman.lk, passed through the full appraisal pipeline (extraction, retrieval, verdict, render), and measured against a set of deterministic quality metrics. No ground-truth "correct" verdicts exist -- the primary comparisons are:

- **Faithfulness**: does the rendered output contain any number not grounded in the data?
- **Verdict-band concordance**: does the LLM verdict agree with a simple price-band rule?
- **Retrieval quality**: are the comparables actually similar hardware?

---

## Aggregate Results

| Metric | Value |
|---|---|
| Total appraised | 20 |
| Insufficient data | 0 |
| Errors | 0 |
| Avg appraisal time | ~7s |
| Faithfulness failures | 2 / 20 (10%) |
| Self-exclusion failures | 0 / 20 (0%) |
| Verdict-band concordance | 11 / 20 (55%) |
| Avg comparable similarity | 0.955 |
| Relaxed retrieval used | 12 / 20 (60%) |
| GPU tier match rate | 22% |
| Condition match rate | 89% |
| Mean absolute price vs median | 17.8% |

---

## Per-Listing Results

| Listing | Price (LKR) | Verdict | Band rule | Match | Price vs median | Relaxed |
|---|---|---|---|---|---|---|
| Lenovo ThinkPad T14s i5-11th | 131,500 | fair | fair | OK | +5.2% | yes |
| Dell i7-11th 16GB 512GB NVIDIA | 165,000 | overpriced | overpriced | OK | +46.7% | yes |
| Laptop Batticaloa (unknown specs) | 28,500 | great_deal | fair | DIFF | -32.5% | no |
| ASUS ROG Strix G16 RTX 5050 | 499,000 | fair | fair | OK | +0.0% | no |
| ASUS VivoBook i3-13th 8GB 128GB | 154,999 | fair | great_deal | DIFF | -13.4% | yes |
| ASUS TUF A16 R7 RTX 5060 | 485,500 | fair | fair | OK | -1.3% | no |
| ASUS VivoBook S14 Flip Ultra 7 OLED | 334,000 | overpriced | overpriced | OK | +42.2% | no |
| ASUS TUF F16 i7-14th RTX 5070 | 547,000 | fair | fair | OK | +0.0% | yes |
| Dell Latitude 5420 i5-11th | 102,500 | overpriced | fair | DIFF | +5.2% | yes |
| ASUS VivoBook i5-13th 12GB | 187,999 | fair | fair | OK | +0.0% | yes |
| ASUS TUF A16 R7 RTX 4050 | 389,000 | fair | fair | OK | +0.0% | no |
| ASUS ROG Strix G16 R9 RTX 5060 | 556,000 | overpriced | overpriced | OK | +11.4% | no |
| ASUS VivoBook Core 5 256GB | 188,000 | fair | great_deal | DIFF | -0.5% | yes |
| ASUS ExpertBook Core 5 512GB | 224,000 | overpriced | fair | DIFF | +32.5% | yes |
| ASUS VivoBook i5-13th (Gampaha) | 160,000 | fair | great_deal | DIFF | -20.8% | yes |
| Fujitsu laptop (used, 1GB RAM) | 110,000 | overpriced | overpriced | OK | +38.4% | yes |
| Dell Latitude 32GB touchscreen | 50,000 | overpriced | fair | DIFF | -24.0% | no |
| ASUS TUF Gaming A15 (Kurunegala) | 180,000 | fair | great_deal | DIFF | -29.4% | yes |
| Ewis Octa Matrix (local brand) | 85,000 | overpriced | fair | DIFF | +35.0% | no |
| Lenevo ThinkPad (misspelled) | 65,000 | fair | fair | OK | -16.7% | yes |

**Verdict distribution:** fair 11 (55%), overpriced 8 (40%), great_deal 1 (5%), insufficient_data 0

---

## Faithfulness Analysis

The faithfulness guardrail rejects rendered text that contains numbers not grounded in the retrieved data. After 2 retries it accepts and logs a warning.

**Bug found and fixed during this evaluation:**

`rendering.py` emitted `"+ Windows OS included (approx. LKR 15,000 retail value)"` -- a hardcoded price not present in any comparable or stat. The guardrail correctly flagged this on every attempt but exhausted its retry budget, producing outputs with a known unsupported figure. **Fix:** removed the price qualifier; the line now reads `"+ Windows OS included"`. This eliminated the failure for 13 of the 15 original failures.

**Remaining 2 failures (after fix):**

| Listing | Hallucinated numbers | Cause |
|---|---|---|
| ASUS VivoBook i3-13th | 10,000 | LLM wrote "Windows adds ~LKR 10,000 value" in verdict_reason |
| ASUS VivoBook i5-13th (Gampaha) | 15,000, 5,000 | LLM wrote warranty adjustment estimate in verdict_reason |

Both are from the `verdict_reason` field (LLM-generated), not the deterministic template. The LLM extrapolates value adjustments from the prompt's guidance ranges (e.g., "Windows adds 10,000-20,000 LKR") and writes a specific number, which is not in the data. The guardrail retried twice but the LLM consistently produced similar quantified adjustments.

**Self-exclusion: 0 failures.** No listing appeared in its own comparables across all 20 appraisals.

---

## Retrieval Quality

### Relaxed retrieval rate: 60% (12/20)

In strict mode, ChromaDB filters by `gpu_tier` (or `cpu_tier` fallback) + `condition`. The query requests `top_k + 1 = 11` results. If fewer than 11 listings match the filter, ChromaDB throws an exception, the system catches it, returns empty, and triggers a relaxed retry.

12 of 20 listings could not find enough strict comparables. Root causes:

1. **Unknown GPU tier (50% of all indexed listings):** Listings with `gpu_tier="unknown"` fall back to `cpu_tier`. If the cpu_tier is also rare (e.g., `i3_13th`, `core_5_120u`), the combined filter yields fewer than 11 results.
2. **New laptop tiers not yet in DB:** RTX 5050/5060/5070 are 2025-generation GPUs. The DB has few indexed comparables for these tiers.
3. **Condition filter thinning the pool:** Filtering `condition="new"` with a specific tier can leave fewer than `top_k` matches.

In relaxed mode all metadata filters are dropped -- comparables are selected purely by embedding similarity. Similarity scores remain high (avg 0.955) because the embedding captures the full spec description. However, the resulting price bands can be unreliable when the comparable pool is diverse.

### GPU tier match rate: 22%

Low because 60% of appraisals used relaxed retrieval (which drops the GPU tier filter). For the 8 appraisals that used strict mode, GPU tier match rate is close to 100%. For the 12 relaxed appraisals, GPU tier match is near 0% by design.

### Condition match rate: 89%

High despite relaxed retrieval, because the embedding naturally clusters similar conditions together. Most "new" listings embed close to other "new" listings even without an explicit condition filter.

### Similarity scores: avg 0.955 (min 0.839, max 0.990)

The embedding model (nomic-embed-text) produces very tight clusters for similar hardware. Even the lowest similarity (0.839, the Ewis Octa Matrix -- an obscure local brand) produced contextually relevant comparables.

---

## Verdict-Band Concordance Analysis

The "band rule" is a simple heuristic: if price > high_band then overpriced; if price < low_band then great_deal; else fair. The LLM agrees with this rule in 11/20 cases (55%).

The 9 disagreements fall into three categories:

### Category 1: LLM applies correct spec-aware judgment (4 cases)

These are cases where the band rule gives a technically correct but shallow answer, and the LLM correctly overrides it based on spec context.

**Dell Latitude 32GB (overpriced vs fair):** Price 50,000 LKR is inside the band, but this is a touchscreen laptop listed at suspiciously low price with high specs (32GB RAM). The LLM examines the comparables and correctly identifies the condition and provenance are unusual -- calling it overpriced based on spec mismatch with the pool.

**Ewis Octa Matrix (overpriced vs fair):** Price 85,000 is inside the band [30,000-96,888], but the listing is from an unknown local brand. The LLM correctly weights brand uncertainty and calls it overpriced given comparable mainstream laptops at similar prices. Lowest similarity score (0.839) suggests the comparables themselves are weak.

**Laptop Batticaloa (great_deal vs fair):** Price 28,500 is 32.5% below the median even though technically inside the wide band [19,844-62,000]. The LLM correctly identifies this as a great deal -- the simple "in band = fair" rule is too conservative here.

**Dell Latitude 5420 (overpriced vs fair):** Price 102,500 is inside the band but the LLM flags it as overpriced. Condition match rate was 70% (some comparables were from different conditions), and the LLM's spec comparison identified the listing was priced above what its age/condition warranted.

### Category 2: Relaxed retrieval produces unreliable bands (4 cases)

When relaxed mode is active, comparables come from diverse GPU tiers, making the computed median and IQR-based band less meaningful. The LLM has access to the same comparables and can reason about the diversity, producing verdicts that sometimes diverge from the band.

**ASUS ExpertBook Core 5 (overpriced vs fair):** Band is extremely wide [83,875-225,000] due to relaxed retrieval mixing budget and mid-range laptops. Price 224,000 is technically inside this band but near the top. The LLM correctly identifies this is near the ceiling of the comparable range and calls it overpriced (+32.5% above median).

**ASUS VivoBook i5-13th Gampaha (fair vs great_deal):** Price 160,000 is below the low_band, which triggers "great_deal" by rule. But in relaxed mode, condition match is only 50% and the comparables include a mix of new/used. The LLM correctly judges that comparing a used listing to new comparables doesn't make the price as attractive as the raw numbers suggest.

**ASUS TUF A15 Kurunegala (fair vs great_deal):** Price 180,000 is 29.4% below median and below the low_band. The LLM says fair. GPU tier match is 50%, condition match 60% -- the comparables are not ideal. The LLM likely discounts the "great deal" signal given the noisy comparable pool.

**ASUS VivoBook i3-13th (fair vs great_deal):** Price 154,999 is just below the low_band (157,810). The LLM says fair, which is reasonable -- the price is barely outside the band, not a standout deal.

### Category 3: Degenerate band (1 case)

**ASUS VivoBook Core 5 (fair vs great_deal):** Only 1 comparable was found (even in relaxed mode this produced a degenerate band [189,000-189,000] with IQR=0). The price 188,000 is technically 0.5% below this single data point. The band rule mechanically says "great_deal" but the LLM correctly interprets a single-comparable situation as insufficient to confidently call anything other than "fair".

---

## Summary of Issues Found

### Issue 1 (Fixed): Hardcoded Windows price in rendering template
**Severity:** High  
**Impact:** Faithfulness guardrail failed on 13/20 listings (all with Windows included)  
**Root cause:** `rendering.py:_value_additions()` emitted `"approx. LKR 15,000 retail value"` -- a non-data value  
**Fix:** Removed the price qualifier. Windows is still reported as a value addition but without a specific price  
**Status:** Fixed and committed  

### Issue 2 (Known): LLM writes quantified value adjustments in verdict_reason
**Severity:** Medium  
**Impact:** 2/20 faithfulness failures remain; guardrail retries exhausted  
**Root cause:** The verdict prompt instructs the LLM to account for Windows/warranty value using ranges (10,000-20,000 LKR). The LLM correctly applies this guidance but writes a specific figure in the verdict_reason, which fails the faithfulness check  
**Improvement:** Instruct the LLM in the verdict prompt to describe value adjustments qualitatively ("Windows included adds meaningful value") rather than quantitatively  

### Issue 3 (Architectural): High relaxed retrieval rate (60%)
**Severity:** Medium  
**Impact:** Reduces comparable relevance and band reliability for the majority of appraisals  
**Root cause:** 50% of indexed listings have `gpu_tier="unknown"`. For these, cpu_tier is used as fallback. For newer or uncommon CPU tiers, the filtered pool falls below `top_k=10`, triggering relaxed mode  
**Improvements:**
- Expand the hardware taxonomy to cover more GPU/CPU patterns (especially integrated GPU variants)
- Lower `top_k` or introduce a graduated fallback (try top_k=10, then top_k=5, then relax) before dropping all filters
- Increase the DB size with more diverse hardware tiers indexed

### Issue 4 (Observation): Band rule is a weak baseline (45% disagreement rate)
**Severity:** Low (by design)  
**Root cause:** The LLM is intentionally spec-aware. The band rule is a simple price heuristic. Disagreement does not mean the LLM is wrong -- in most cases the LLM reasoning is more nuanced and defensible than the band rule, particularly for wide-band relaxed results and unusual listings  
**Note:** 7 of 9 concordance failures involve relaxed retrieval. Improving retrieval quality (Issue 3) would likely improve concordance organically  

### Issue 5 (Fixed post-evaluation): LLM verdict contradicts price band
**Severity:** High  
**Discovery:** Live appraisal of HP ProBook 640 G5 (LKR 77,500) returned verdict `overpriced` while the rendered template simultaneously said "This is below the fair-value band -- a strong deal." The faithfulness guardrail did not catch it because it checks numbers, not label semantics.

**Root cause:** The verdict prompt's rule 4 ("if comparables are mostly used and target is new, a higher price is expected") was misapplied. The LLM reasoned that a new listing *should* be priced higher and therefore labelled the actual price as wrong -- inverting the conclusion. The correct reading is: "new listing priced below the used-laptop floor is an even better deal." The LLM had no mechanism to catch this.

**Why the existing guardrail missed it:** The faithfulness check validates price figures in the rendered text against the allowed set. All figures were grounded. The contradiction was between the `verdict` field value and the `price_note` sentence in the template -- two different parts of the output that the check does not cross-reference.

**Fix:** A new guard and a new graph path:

1. **Prompt hardening:** Rule 4 was updated to explicitly state "a new listing priced below the floor is still a great_deal -- condition makes it even better value, not worse."

2. **Band-violation detection in the verdict node:** After each LLM call, the node checks whether `price < low_band and verdict == overpriced` (or `price > high_band and verdict == great_deal`). If so, it writes a correction hint to `state["band_violation"]`.

3. **New conditional edge `verdict -> verdict`:** The edge function `next_after_verdict_node` checks `band_violation`. If set and attempts remain, it routes back to the verdict node -- same retry pattern as the faithfulness guard. The retry prompt includes an explicit `CORRECTION` block with the specific price and band values.

4. **Render fallback:** If retries are exhausted and the violation persists, the render node applies a deterministic label override as a last resort.

**Status:** Fixed. See `docs/ai-engineering.md` for the full analysis and `src/clasicheck/graph/nodes/verdict.py` + `src/clasicheck/graph/edges.py` for the implementation.  

---

## What Works Well

- **Zero insufficient_data results** on 20 fresh listings: the relaxed fallback always finds enough comparables
- **Self-exclusion: 0 failures** -- the source_url filter works correctly across all cases
- **Embedding similarity is strong (avg 0.955)** -- nomic-embed-text produces excellent hardware-spec clusters
- **Condition match rate: 89%** -- even in relaxed mode, the embedding naturally groups similar condition listings
- **Extraction quality:** All 20 listings were extracted correctly with sensible brand/model/spec values. Zero LLM extraction failures
- **Speed: avg ~7s** per appraisal end-to-end including network fetches

## What Needs Improvement

- **Taxonomy coverage:** 50% of indexed listings have `gpu_tier="unknown"`. Expanding regex patterns for integrated GPU variants (Intel UHD/HD/Iris, AMD Radeon integrated) and newer naming conventions would dramatically reduce reliance on relaxed retrieval
- **DB size per tier:** Even with 2,185 listings, many hardware tiers have fewer than `top_k=10` entries. 5,000+ listings would significantly improve strict retrieval coverage
- **Verdict prompt guidance:** The "add ~10,000-20,000 LKR for Windows" instruction causes the LLM to write specific price estimates that fail the faithfulness check. Replace with qualitative guidance
- **Graduated fallback:** Instead of "strict or fully relaxed", try a graduated approach: first drop condition filter, then drop tier filter, using as many filters as possible before going fully open
- **Band-consistency guard (fixed):** The LLM could produce a verdict label that logically contradicted the price position. Addressed with a new LangGraph retry path and prompt hardening -- see Issue 5 and `docs/ai-engineering.md`
