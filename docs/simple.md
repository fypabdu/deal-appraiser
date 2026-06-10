# Deal Appraiser -- Plain English Guide

## What is this?

It's a tool that looks at a second-hand laptop listing on ikman.lk and tells you: **is this a good deal, fairly priced, or overpriced?**

You paste a link. It does the research. It tells you what comparable laptops are selling for and whether you're getting a good price.

---

## The two main things it does

### 1. Build a database of laptop prices (ingestion)

Before it can appraise anything, it needs data. It works like this:

1. Go to ikman.lk and scrape hundreds of laptop listings
2. For each listing, ask an AI to extract the key specs (brand, CPU, GPU, RAM, storage, condition, price)
3. Store everything in a database alongside a "fingerprint" (an embedding) of each listing
4. On future runs, only fetch new ads since last time (not the whole catalog again)

This is a one-time setup, then daily top-ups.

### 2. Appraise a listing

When you submit a URL to appraise:

1. Fetch the ad details from ikman.lk
2. Extract the specs using AI
3. Find similar laptops in the database
4. Calculate the market median price and fair-price range
5. Ask the AI: given all this data, is this listing fair, a deal, or overpriced?
6. Show you the result with explanation and a table of the comparable ads

---

## How the similarity search works

Finding "similar" laptops is not just a keyword search. Here's what happens:

1. **Hardware tier matching** -- "RTX 3060", "GeForce RTX 3060", and "NVIDIA 3060" all get normalized to the same code (`rtx_3060`). This lets us filter: only compare RTX 3060 laptops to other RTX 3060 laptops.

2. **Condition matching** -- new listings are compared to other new listings. Used to used. (Comparing a brand-new laptop to a 4-year-old used one would make every new laptop look overpriced.)

3. **Vector similarity** -- each listing is converted to a list of numbers (a "fingerprint") that captures what it's about. Listings with similar fingerprints are ranked highest.

4. **Self-exclusion** -- if the listing being appraised is already in the database, it's excluded from its own comparables (otherwise it would compare itself to itself).

---

## How the AI verdict works

The AI gets a prompt like this:

> "Here is the target listing. Here are 8 comparable listings with their prices, specs, and condition. The median comparable price is 180,000 LKR. The fair band is 160,000--195,000 LKR. The listing is priced at 210,000 LKR. It includes a Windows licence. Decide: fair, great deal, or overpriced? Explain why."

The AI considers:
- Is the price inside or outside the fair band?
- Does this listing have better/worse specs than the comparables?
- Does it include extras like a Windows licence or warranty?
- Is the condition the same as the comparables?

---

## How it avoids making things up

### Faithfulness check (invented numbers)

LLMs sometimes invent numbers. After the AI writes its verdict, the system automatically checks: **does every price mentioned in the text actually exist in the data?**

If the AI writes "similar laptops sell for 250,000 LKR" but the comparables data has no 250,000 LKR listing, the response is rejected and the AI is asked to try again.

### Band-consistency check (wrong verdict label)

A separate guard catches a different failure mode: the AI returning a verdict label that contradicts the price position.

Example: a laptop priced 12% below the fair-price floor. The correct verdict is "great deal". But the AI once returned "overpriced" -- it reasoned that a new laptop "should" be priced higher than used comparables, and confused that observation with the listing being expensive.

After every verdict, the system checks: if the price is below the floor, the verdict cannot be "overpriced". If it is above the ceiling, the verdict cannot be "great deal". When that rule is violated, the AI is shown a correction message and asked to revise. If it still gets it wrong after retries, the system overrides the label deterministically.

---

## The technology choices, explained simply

| What | Technology | Why |
|---|---|---|
| AI reasoning | OpenAI gpt-4o | Stronger reasoning for extraction + verdict; ~$0.01 per appraisal |
| Embeddings (fingerprinting) | Ollama nomic-embed-text (local) | Free, fast, and consistent -- changing this would break the whole database |
| Database | ChromaDB | Designed for vector/similarity search; runs locally, no server needed |
| Scraping | Custom httpx scraper | ikman.lk serves everything in the page HTML, no JS needed |
| Web framework | FastAPI | Fast, automatic API docs, easy async |
| Workflow | LangGraph | Handles three independent retry loops: thin market (relax filters), band-consistency (verdict label contradicts price position), and faithfulness (AI invented a number) |
| Validation | Pydantic | Forces the AI output to match a strict schema; rejects nonsense automatically |

---

## Project structure, briefly

```
src/clasicheck/
  domain/       <- The core logic. Models, rules, math. No AI, no database, no web.
  application/  <- The main use cases: scrape, extract, retrieve, appraise
  adapters/     <- The connectors: OpenAI, ChromaDB, ikman.lk, Ollama
  ports/        <- The interfaces between layers (so you can swap OpenAI for Gemini)
  graph/        <- The step-by-step appraisal workflow
  interfaces/   <- The web UI, REST API, and command-line tool
```

The design principle: the core logic (`domain/`) has no dependencies on anything external. It can be tested completely offline. Adapters can be swapped without touching the logic.

---

## What went wrong and how it was fixed

**Problem: everything was coming up "overpriced"**
Why: integrated GPU laptops (like Intel Core with no discrete GPU) weren't recognized in the taxonomy, so no filter was applied -- brand-new laptops were being compared to old used ones, which made them look expensive.
Fix: added the missing GPU patterns to the taxonomy, added condition filtering.

**Problem: a listing was comparing itself to itself**
Why: after ingesting a listing, appraising it would find it as its own top result (similarity of 1.0 -- identical to itself).
Fix: exclude any comparable that has the same URL as the listing being appraised.

**Problem: scraping kept timing out**
Why: hitting ikman.lk too fast triggered rate limiting.
Fix: increased delay to 3s with random jitter, increased timeout to 60s, added exponential backoff on retries.

**Problem: scraping was slow (hours for 400 ads)**
Why: every listing was processed one at a time -- fetch, then extract (3s AI call), then next.
Fix: scraping stays serial (to respect rate limits), but AI extraction + embedding now runs in parallel (4-6 workers at once). Much faster.

**Problem: the verdict label contradicted the price**
Why: an HP ProBook priced 12% below the fair-price floor was labelled "overpriced". The AI correctly noticed the listing was new while comparables were used, but incorrectly concluded "new listings should cost more, so this price is wrong" -- inverting the actual conclusion ("new and still cheaper than used comparables = even better deal").
Fix: the prompt rule was clarified, and a new check was added: after every verdict the system compares the label to the price position. If the label is mathematically impossible (overpriced below the floor, great deal above the ceiling), the AI is shown the contradiction and asked to fix it. If retries fail, the label is overridden deterministically.

---

## Current state

- ~400 laptop ads indexed from across Sri Lanka
- Works for mainstream hardware (common Intel/AMD CPUs, popular GPUs)
- Web dashboard is functional: paste a URL, get a verdict in ~5 seconds
- Needs a manual re-run to pick up new listings (automation not yet set up)
