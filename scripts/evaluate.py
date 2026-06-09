"""
Quality evaluation harness for the deal-appraiser system.

Scrapes fresh laptop ads from ikman.lk SERP, runs appraisals through the
full Python stack (no HTTP), computes quality metrics, and saves results.

Usage:
    uv run python scripts/evaluate.py [--max-ads N] [--output FILE]
"""

import json
import re
import statistics
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Annotated, Any

import chromadb
import httpx
import typer

# -- project imports --
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clasicheck.adapters.factory import build_providers
from clasicheck.adapters.scraping.ikman import (
    _UA,
    _parse_init_data,
    fetch_single_ad,
)
from clasicheck.adapters.storage.chroma import ChromaListingRepository
from clasicheck.config import Settings
from clasicheck.domain.models import Comparable, LaptopSpec
from clasicheck.graph.builder import run_appraisal

_SERP_URL = (
    "https://ikman.lk/en/ads/sri-lanka/computers-tablets"
    "?sort=date&order=desc&buy_now=0&urgent=0&enum.item_type=laptop"
)

# Numbers in rendered text that must come from the data.
_NUM_RE = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{5,})\b")


@dataclass
class AppraisalResult:
    url: str
    title: str
    target_price: float
    target_condition: str = ""
    target_ram_gb: int = 0
    target_gpu_tier: str = ""
    target_cpu_tier: str = ""

    verdict: str = "insufficient_data"
    rule_verdict: str = ""  # pure price-band heuristic
    verdict_agrees_band: bool = False

    comparable_count: int = 0
    retrieval_relaxed: bool = False  # True if relaxed retry was needed

    avg_similarity: float = 0.0
    min_similarity: float = 0.0
    max_similarity: float = 0.0

    gpu_tier_match_rate: float = 0.0
    condition_match_rate: float = 0.0
    ram_within_one_step_rate: float = 0.0  # comparable RAM within 1 doubling

    comparable_median_price: float = 0.0
    low_band: float = 0.0
    high_band: float = 0.0
    price_vs_median_pct: float = 0.0  # signed: + means overpriced
    price_in_band: bool = False

    recommended_price: float = 0.0
    recommended_vs_median_pct: float = 0.0

    self_excluded: bool = True  # target URL absent from comparables
    faithfulness_ok: bool = True  # no hallucinated numbers in text
    hallucinated_numbers: list[float] = field(default_factory=list)
    rendered_text: str = ""

    error: str = ""


def _fetch_serp_slugs(max_ads: int) -> list[dict[str, Any]]:
    """Return up to max_ads ad entries from SERP page 1."""
    client = httpx.Client(headers={"User-Agent": _UA}, follow_redirects=True, timeout=30)
    try:
        html = client.get(_SERP_URL).raise_for_status().text
    finally:
        client.close()
    data = _parse_init_data(html)
    ads_block = data.get("serp", {}).get("ads", {})
    if ads_block.get("type") != "Success":
        return []
    raw: list[dict[str, Any]] = ads_block["data"].get("ads", [])
    return raw[:max_ads]


def _rule_verdict(price: float, low_band: float, high_band: float) -> str:
    if price > high_band:
        return "overpriced"
    if price < low_band:
        return "great_deal"
    return "fair"


def _check_faithfulness(rendered: str, allowed_prices: set[float]) -> tuple[bool, list[float]]:
    """Verify every large number in the rendered text is in the allowed set."""
    hallucinated: list[float] = []
    for m in _NUM_RE.finditer(rendered):
        raw = float(m.group().replace(",", ""))
        if raw < 1000:
            continue
        # Allow if within 1 LKR of any allowed value (rounding tolerance)
        if not any(abs(raw - a) <= 1.0 for a in allowed_prices):
            hallucinated.append(raw)
    return len(hallucinated) == 0, hallucinated


def _ram_within_one_step(target_ram: int, comp_ram: int) -> bool:
    """True if comp_ram is within one doubling step of target_ram."""
    if target_ram <= 0 or comp_ram <= 0:
        return False
    ratio = max(target_ram, comp_ram) / min(target_ram, comp_ram)
    return ratio <= 2.0


def evaluate_listing(
    url: str,
    title: str,
    price: float,
    description: str,
    *,
    llm: Any,
    embeddings: Any,
    repository: Any,
) -> AppraisalResult:
    result = AppraisalResult(url=url, title=title, target_price=price)
    try:
        state = run_appraisal(
            title=title,
            description=description,
            price_lkr=price,
            source_url=url,
            llm=llm,
            embeddings=embeddings,
            repository=repository,
            top_k=10,
            min_comparables=3,
        )
    except Exception as exc:
        result.error = str(exc)
        return result

    verdict = state.get("verdict")
    stats = state.get("stats")
    spec: LaptopSpec | None = state.get("target_spec")
    comparables: list[Comparable] = state.get("comparables", [])
    rendered = state.get("rendered_text", "")

    result.verdict = str(verdict) if verdict else "insufficient_data"

    if spec:
        result.target_condition = spec.condition
        result.target_ram_gb = spec.ram_gb
        result.target_gpu_tier = spec.gpu_tier
        result.target_cpu_tier = spec.cpu_tier

    if stats and verdict and verdict.value != "insufficient_data":
        result.comparable_median_price = stats.median
        result.low_band = stats.low_band
        result.high_band = stats.high_band
        result.price_vs_median_pct = round((price - stats.median) / stats.median * 100, 1)
        result.price_in_band = stats.low_band <= price <= stats.high_band
        result.rule_verdict = _rule_verdict(price, stats.low_band, stats.high_band)
        result.verdict_agrees_band = result.verdict == result.rule_verdict

    rec_price: float | None = state.get("recommended_price")
    if rec_price:
        result.recommended_price = rec_price
        if stats and stats.median > 0:
            result.recommended_vs_median_pct = round(
                (result.recommended_price - stats.median) / stats.median * 100, 1
            )

    result.retrieval_relaxed = state.get("retrieval_attempts", 1) > 1

    if comparables:
        sims = [c.similarity_score for c in comparables]
        result.comparable_count = len(comparables)
        result.avg_similarity = round(statistics.mean(sims), 4)
        result.min_similarity = round(min(sims), 4)
        result.max_similarity = round(max(sims), 4)

        target_tier = result.target_gpu_tier
        target_cond = result.target_condition
        target_ram = result.target_ram_gb

        gpu_matches = sum(
            1
            for c in comparables
            if c.spec.gpu_tier == target_tier and target_tier not in ("", "unknown")
        )
        result.gpu_tier_match_rate = (
            round(gpu_matches / len(comparables), 3) if target_tier not in ("", "unknown") else -1.0
        )  # -1 = not applicable

        cond_matches = sum(1 for c in comparables if c.spec.condition == target_cond)
        result.condition_match_rate = round(cond_matches / len(comparables), 3)

        ram_close = sum(1 for c in comparables if _ram_within_one_step(target_ram, c.spec.ram_gb))
        result.ram_within_one_step_rate = round(ram_close / len(comparables), 3)

        # Self-exclusion check
        result.self_excluded = url not in {c.spec.source_url for c in comparables}

    result.rendered_text = rendered

    # Faithfulness check -- mirrors the actual guardrail's allowed set exactly
    if rendered and stats:
        allowed: set[float] = {
            price,
            stats.median,
            stats.iqr,
            stats.low_band,
            stats.high_band,
            stats.min,
            stats.max,
        }
        if result.recommended_price:
            allowed.add(result.recommended_price)
        for c in comparables:
            allowed.add(c.spec.price_lkr)
        ok, hallucinated = _check_faithfulness(rendered, allowed)
        result.faithfulness_ok = ok
        result.hallucinated_numbers = hallucinated

    return result


def main(
    max_ads: Annotated[int, typer.Option(help="Number of SERP ads to evaluate")] = 20,
    output: Annotated[Path, typer.Option(help="JSON output path")] = Path("docs/eval_results.json"),
) -> None:
    settings = Settings()
    llm, embeddings = build_providers(settings)
    client = chromadb.PersistentClient(path=settings.chroma_path)
    repository = ChromaListingRepository(client=client, embed_model=embeddings.model_name)

    print(f"DB has {repository.count()} listings indexed.")
    print(f"Fetching SERP for up to {max_ads} fresh ads...\n")

    entries = _fetch_serp_slugs(max_ads)
    if not entries:
        print("ERROR: could not fetch SERP page.")
        raise typer.Exit(1)

    print(f"Found {len(entries)} ads on SERP page 1.\n")

    results: list[AppraisalResult] = []
    with httpx.Client(
        headers={"User-Agent": _UA}, follow_redirects=True, timeout=60
    ) as client_http:
        for i, entry in enumerate(entries, 1):
            slug = entry.get("slug", "")
            url = f"https://ikman.lk/en/ad/{slug}"
            print(f"[{i:02d}/{len(entries)}] {slug}")

            listing = fetch_single_ad(url, client=client_http)
            if listing is None:
                print("         SKIP (fetch failed)")
                continue

            print(f"         title  : {listing.title[:60]}")
            print(f"         price  : LKR {listing.price_lkr:,.0f}")

            t0 = time.monotonic()
            result = evaluate_listing(
                url=url,
                title=listing.title,
                price=listing.price_lkr,
                description=listing.description,
                llm=llm,
                embeddings=embeddings,
                repository=repository,
            )
            elapsed = time.monotonic() - t0

            v = result.verdict.upper().replace("_", " ")
            sim = f"sim={result.avg_similarity:.3f}" if result.comparable_count else "no-data"
            print(
                f"         verdict: {v}  ({result.comparable_count} comps, {sim}, {elapsed:.1f}s)"
            )
            if not result.faithfulness_ok:
                print(f"         FAITHFULNESS FAIL: {result.hallucinated_numbers}")
            print()

            results.append(result)

            # Polite delay between appraisals
            if i < len(entries):
                time.sleep(1.0)

    # Save raw results
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps([asdict(r) for r in results], indent=2))
    print(f"Raw results saved to {output}\n")

    # Print aggregate summary
    _print_summary(results)


def _print_summary(results: list[AppraisalResult]) -> None:
    complete = [r for r in results if r.verdict != "insufficient_data" and not r.error]
    insuf = [r for r in results if r.verdict == "insufficient_data"]
    errors = [r for r in results if r.error]

    print("=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(f"Total appraised  : {len(results)}")
    print(f"Complete results : {len(complete)}")
    print(f"Insufficient data: {len(insuf)}")
    print(f"Errors           : {len(errors)}")
    print()

    if not complete:
        return

    # Verdict distribution
    from collections import Counter

    vdist = Counter(r.verdict for r in complete)
    print("Verdict distribution:")
    for v, n in sorted(vdist.items()):
        print(f"  {v:20s} {n:3d}  ({100*n/len(complete):.0f}%)")
    print()

    # Verdict vs band concordance
    agreeing = [r for r in complete if r.verdict_agrees_band]
    print(
        f"Verdict-band concordance : {len(agreeing)}/{len(complete)} ({100*len(agreeing)/len(complete):.0f}%)"
    )
    print()

    # Faithfulness
    faith_fails = [r for r in complete if not r.faithfulness_ok]
    print(f"Faithfulness failures    : {len(faith_fails)}/{len(complete)}")
    print()

    # Self-exclusion
    not_excl = [r for r in complete if not r.self_excluded]
    print(f"Self-exclusion failures  : {len(not_excl)}/{len(complete)}")
    print()

    # Similarity stats
    sims = [r.avg_similarity for r in complete if r.avg_similarity > 0]
    if sims:
        print(
            f"Avg similarity           : {statistics.mean(sims):.3f} (min {min(sims):.3f}, max {max(sims):.3f})"
        )

    # GPU tier match rate (only for listings with known GPU tier)
    gpu_applicable = [r for r in complete if r.gpu_tier_match_rate >= 0]
    if gpu_applicable:
        print(
            f"GPU tier match rate      : {statistics.mean(r.gpu_tier_match_rate for r in gpu_applicable):.1%}"
        )

    # Condition match rate
    cond_rates = [r.condition_match_rate for r in complete if r.comparable_count > 0]
    if cond_rates:
        print(f"Condition match rate     : {statistics.mean(cond_rates):.1%}")

    # Price deviation from median
    deviations = [abs(r.price_vs_median_pct) for r in complete if r.comparable_count > 0]
    if deviations:
        print(f"Mean |price vs median|   : {statistics.mean(deviations):.1f}%")

    # Relaxed retrieval usage
    relaxed = [r for r in complete if r.retrieval_relaxed]
    print(f"Relaxed retrieval used   : {len(relaxed)}/{len(complete)}")
    print()


if __name__ == "__main__":
    typer.run(main)
