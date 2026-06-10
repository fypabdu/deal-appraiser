# Architecture Decisions

Each entry states the decision, why it was made, and what was traded away.

---

## 1. Hexagonal architecture (Ports & Adapters)

**Decision:** All external dependencies (LLMs, vector store, scraper, HTTP) are hidden behind `Protocol` interfaces. The domain and application layers never import adapter code.

**Why:** Lets the entire application logic be tested with in-memory fakes -- no network, no database, no LLM calls in unit tests. Adapters can be swapped without changing business logic (demonstrated by three working LLM adapters).

**Tradeoff:** More files and indirection than a direct implementation. Adds overhead when the application is simple enough that the abstraction boundary rarely changes.

---

## 2. LangGraph for the appraisal workflow

**Decision:** The appraisal pipeline is a compiled `StateGraph` with typed state, named nodes, and conditional edges rather than a linear function chain.

**Why:** The workflow has genuine branching: retry on thin market, retry on faithfulness failure, early exit on insufficient data. A plain function chain cannot express these loops without ad-hoc flags and nested conditionals. LangGraph makes the control flow explicit and inspectable (every node writes to a shared state dict that can be logged or traced).

**Tradeoff:** LangGraph adds a dependency and a learning curve. For a strictly linear pipeline it would be over-engineering. The complexity pays off here because there are three independent retry axes: retrieval (thin comparable pool), band-consistency (verdict label contradicts price position), and faithfulness (hallucinated number in output). Each axis needs its own conditional edge and budget without interfering with the others.

---

## 3. Hybrid embedding stack (cloud LLM + local embeddings)

**Decision:** OpenAI/Gemini for text generation and reasoning; Ollama `nomic-embed-text` always for embeddings.

**Why:** Embedding models must stay consistent across the lifetime of the ChromaDB collection. Changing the embedding model invalidates all stored vectors and requires a full re-index. Locking embeddings to a local model avoids this fragility and removes per-embedding API costs (zero cost, no rate limits).

**Tradeoff:** Requires a running Ollama instance. Not suitable for a fully serverless deployment without modification.

---

## 4. Metadata pre-filter before vector similarity

**Decision:** ChromaDB queries filter by `gpu_tier`, `cpu_tier`, and `condition` before ranking by cosine similarity.

**Why:** Pure vector similarity retrieves the most textually similar listings, not the most market-comparable ones. A brand-new Core i5 laptop is textually similar to a used Core i5 from 2019 -- but they are not comparable for pricing. The metadata filter enforces hardware-tier and condition comparability before similarity ranking begins.

**Tradeoff:** A strict filter with few matching documents returns a thin or empty pool. Solved by the relaxed retry (drops filters on second attempt) and the taxonomy (ensures consistent tier tokens across listings).

---

## 5. Hardware taxonomy as a normalization layer

**Decision:** Raw CPU/GPU strings are normalized to `(tier_token, numeric_rank)` pairs using a regex rule table before storage and querying.

**Why:** Sellers write GPU names inconsistently ("RTX3060", "NVIDIA 3060", "GeForce RTX 3060 6GB"). Without normalization, the metadata filter would not match listings that describe the same hardware differently. The numeric rank additionally enables relative reasoning ("this GPU is two tiers below the comparables").

**Tradeoff:** The rule table must be maintained as new hardware is released. Missing a new CPU/GPU model causes it to fall through to `tier="unknown"`, which disables the primary filter for that listing (the system falls back to CPU tier or goes relaxed). This has happened in practice (Intel Core Ultra, RTX 2050) and required taxonomy updates.

---

## 6. Deterministic faithfulness guardrail

**Decision:** After the LLM writes the verdict text, a regex-based check verifies that every price figure in the output matches a number from the computed data. Implemented in pure Python, not with an LLM judge.

**Why:** The most dangerous LLM failure mode for a pricing tool is hallucinating a price. A simple set-membership check catches this instantly with zero cost and zero false negatives for this specific constraint.

**Tradeoff:** Only checks numeric values. Semantic label errors ("overpriced" when the price is below the floor) are not caught by this guard -- they require comparing the verdict label against the price band, which is a separate deterministic check (see Decision 11).

---

## 7. IQR-based statistics over mean/stdev

**Decision:** Market statistics use median, Q1, Q3, and IQR rather than mean and standard deviation.

**Why:** Classified ad prices have heavy tails (one seller asks 10x the market rate). Mean and standard deviation are highly sensitive to outliers, which would widen the "fair band" to the point of uselessness. Median and IQR are robust -- a single outlier at any price cannot shift them significantly.

**Tradeoff:** IQR requires sorting, which is O(n log n). For the dataset sizes here (3-20 comparables) this is irrelevant.

---

## 8. Parallel extraction with serial scraping

**Decision:** The `IngestionPipeline` scrapes serially (one page at a time, with rate-limit delays) but runs extract + embed + upsert in a `ThreadPoolExecutor`.

**Why:** The bottleneck in a full ingest run is LLM extraction (~3s per ad via OpenAI). Scraping is I/O-bound but rate-limited. Running extraction in parallel while the scraper fetches the next batch gives roughly 4x throughput without changing the scraper's request rate to ikman.lk.

**Tradeoff:** ChromaDB upserts must be serialized with a lock (SQLite's WAL mode handles concurrent reads but serializes writes). The lock is fine because upserts are fast (~1ms); the expensive work (LLM + embedding calls) happens outside the lock.

---

## 9. MongoDB ObjectID cursor for incremental scraping

**Decision:** The scraper stores the ID of the most recently seen ad. On subsequent runs it stops when it encounters that ID, processing only newer ads.

**Why:** ikman.lk paginates by date (newest first). The MongoDB ObjectID encodes a UTC timestamp in its first four bytes, which gives a free listing date without needing a separate date field in the API response. The cursor approach means a daily incremental run processes only new ads, not the entire catalog.

**Tradeoff:** If ads are deleted or reposted, the cursor may skip or re-process some. The content-hash-based deduplication (`sha256(url + title + price)[:16]`) in ChromaDB prevents duplicates on re-processing, but deleted ads remain in the store indefinitely.

---

## 10. Self-exclusion from comparables

**Decision:** The retrieval service filters out any comparable whose `source_url` matches the target listing.

**Why:** Any listing that has previously been ingested will appear as its own nearest neighbour (cosine similarity approaching 1.0) when appraised. This would skew the statistics and produce a circular verdict. The fix is a simple filter applied after the vector query.

**Tradeoff:** Requires `source_url` to be stored in ChromaDB metadata and returned in query results. This was not in the original schema and was added as a fix when the bug was observed in production.

---

## 11. Deterministic band-consistency guardrail

**Decision:** After every LLM verdict call, the verdict node checks whether the returned label is mathematically consistent with the price position: if `price < low_band` the verdict cannot be `overpriced`; if `price > high_band` the verdict cannot be `great_deal`. On a violation, a correction block is written to state and the graph retries the verdict node. If retries are exhausted, the render node applies a deterministic label override as a last resort.

**Why:** The faithfulness guardrail (Decision 6) checks numbers but not label semantics. A live appraisal of an HP ProBook priced 12% below the fair-band floor returned `overpriced` -- the LLM correctly observed the listing was new while comparables were used, then inverted the conclusion ("new should cost more, therefore this price is wrong") rather than the correct one ("new and cheaper than used = even better deal"). The contradiction was invisible to the faithfulness check because no number was hallucinated. The band-consistency guard catches this class of error deterministically without an LLM judge.

**Tradeoff:** Only catches label errors at the hard boundaries (below floor / above ceiling). Within-band verdicts are left to LLM discretion -- a listing priced inside the fair band can legitimately be called overpriced (bad condition vs comparables) or a great deal (accessories included). Intercepting those cases would remove the spec-aware reasoning that justifies having an LLM in the loop at all.
