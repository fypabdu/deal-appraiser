# Retrospective

## What was built

A fully working laptop deal appraiser for the Sri Lankan classifieds market (ikman.lk). Given any listing URL, it:

- Fetches the ad automatically
- Finds real comparable listings from a scraped database of ~400+ ads
- Returns a verdict (great deal / fair / overpriced) with a price recommendation
- Shows the comparable ads in a table with specs, condition, and listing dates
- Explains the verdict in plain language with evidence from the comparables

The full pipeline -- from scraping raw HTML through LLM extraction, vector storage, graph-based reasoning, and web UI -- is end-to-end functional.

---

## What went well

**Hexagonal architecture paid off immediately.** Every component was testable in isolation from day one. The full test suite runs in under 10 seconds with no network calls -- all external dependencies are replaced by deterministic fakes. Adding a new LLM provider (Gemini) required writing one adapter file and zero changes elsewhere.

**LangGraph was the right choice for the appraisal graph.** The retry loops (thin market, faithfulness failure) would have been messy with a linear chain. The `AppraisalState` TypedDict made it easy to inspect what each node received and produced, which sped up debugging significantly.

**Function calling eliminated extraction bugs.** Before switching to OpenAI tool/function calling, the extraction relied on parsing freeform JSON from the LLM response -- which failed unpredictably on unusual listing formats. Function calling constrains the output schema at the API level, so malformed responses became rare.

**The taxonomy paid dividends.** Normalizing CPU/GPU strings to tier tokens was more work upfront but made the retrieval filter reliable. Without it, "RTX 3060" and "GeForce RTX 3060" would be treated as different hardware.

**The faithfulness guardrail caught real bugs.** During development the LLM occasionally invented prices not in the input data. The deterministic number-check caught every instance and triggered a retry. None of these hallucinated figures reached a user.

**Parallel ingestion gave a meaningful speedup.** Running extract+embed in a thread pool (4-6 workers) while scraping stayed serial reduced full ingest time from hours to ~30-40 minutes for 400 ads.

---

## What didn't go well

**The "everything is overpriced" bug.** Early on, laptops with integrated Intel graphics mapped to `gpu_tier="unknown"` (because the taxonomy didn't cover "Integrated Intel Graphics" phrasing). This meant no GPU-tier filter was applied, so a brand-new laptop was being compared against 300 listings including five-year-old used machines. The median dropped far below any new listing's price, making everything look overpriced. Diagnosis required tracing through the ChromaDB query metadata manually.

**Self-inclusion in comparables.** Any listing that had been ingested would appear as its own first comparable (similarity ~1.0) when appraised. This produced nonsensical verdicts and was only caught when testing with a real listing. The fix (filter by `source_url`) was simple, but the bug was subtle -- the content hash used as the ChromaDB ID did not include the URL, so re-ingesting the same listing with a different hash would have created a duplicate anyway.

**ikman.lk rate limiting during scraping.** The original scraper used a 1.5s fixed delay and 30s timeout. Under sustained scraping, ikman.lk throttled requests with timeouts. Moving to a 3s jittered delay, 60s timeout, and exponential backoff with 4 retries resolved this -- but the debugging process (watching timeout retries cascade) was slow.

**Condition filter was added late.** The condition field (`new`/`used`/`refurbished`) was extracted by the LLM from the start, but was not used as a filter in ChromaDB until a quality audit revealed that new listings were being compared to used ones. This required adding `condition` to the ChromaDB metadata schema and re-indexing the entire database.

---

## Where things stand

- ~400 ads indexed (full historical catalog, no cutoff year)
- Appraisals work end-to-end via the web dashboard
- Verdict quality is good for mainstream tiers (i5/i7 + common GPUs); thinner on rare hardware
- The incremental scraper cursor is in place for daily updates

---

## Improvements

**Short term**
- Scheduled daily scrape to keep the database current (currently manual)
- Confidence score on the verdict: "based on 3 comparables" is less reliable than "based on 15"
- Price trend awareness: show whether prices for this tier are rising or falling over time

**Medium term**
- Re-rank comparables by spec similarity, not just embedding similarity -- a listing with the same GPU but half the RAM should rank below one that matches all specs
- Multi-site support: extend the scraper to other Sri Lankan classifieds or second-hand marketplaces
- User feedback loop: let users mark verdicts as correct/incorrect to identify systematic errors

**Long term**
- Automatic taxonomy updates: detect new CPU/GPU model strings that fall through to `"unknown"` and flag them for taxonomy addition
- Persistent user sessions: save appraisal history so users can track a listing over time
- Fine-tune a small model on the extraction task to reduce per-listing cost and latency
