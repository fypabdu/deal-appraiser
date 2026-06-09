"""Market-wide statistics computed from the full listing corpus."""

import json
import statistics
from collections import defaultdict
from typing import Any

from pydantic import BaseModel


class TierStat(BaseModel):
    tier: str
    count: int
    median_price: float
    min_price: float
    max_price: float


class MarketSummary(BaseModel):
    total: int
    latest_listed_at: str | None
    oldest_listed_at: str | None
    price_min: float
    price_max: float
    price_median: float
    condition_counts: dict[str, int]
    condition_median_prices: dict[str, float]
    ram_distribution: dict[str, int]
    storage_type_counts: dict[str, int]
    gpu_tier_stats: list[TierStat]
    year_counts: dict[str, int]
    unknown_gpu_count: int


_TIER_DISPLAY: dict[str, str] = {
    "rtx_5090": "RTX 5090",
    "rtx_5080": "RTX 5080",
    "rtx_5070": "RTX 5070",
    "rtx_5060": "RTX 5060",
    "rtx_5050": "RTX 5050",
    "rtx_4090": "RTX 4090",
    "rtx_4080": "RTX 4080",
    "rtx_4070": "RTX 4070",
    "rtx_4060": "RTX 4060",
    "rtx_4050": "RTX 4050",
    "rtx_3090": "RTX 3090",
    "rtx_3080": "RTX 3080",
    "rtx_3070": "RTX 3070",
    "rtx_3060": "RTX 3060",
    "rtx_3050": "RTX 3050",
    "rtx_2080": "RTX 2080",
    "rtx_2070": "RTX 2070",
    "rtx_2060": "RTX 2060",
    "rtx_2050": "RTX 2050",
    "gtx_1080": "GTX 1080",
    "gtx_1070": "GTX 1070",
    "gtx_1660": "GTX 1660",
    "gtx_1650": "GTX 1650",
    "gtx_1060": "GTX 1060",
    "gtx_1050": "GTX 1050",
    "gtx_900": "GTX 900s",
    "nvidia_mx300": "MX300 Series",
    "nvidia_mx200": "MX200 Series",
    "mx_series": "MX Series",
    "amd_rx": "AMD RX",
    "amd_radeon": "AMD Radeon",
    "amd_radeon_integrated": "AMD Radeon (int.)",
    "amd_vega": "AMD Vega",
    "intel_arc": "Intel Arc",
    "intel_iris_xe": "Intel Iris Xe",
    "intel_iris": "Intel Iris",
    "intel_uhd": "Intel UHD",
    "intel_hd": "Intel HD",
    "intel_integrated": "Intel (int.)",
}

_CONDITION_ALIASES: dict[str, str] = {
    "brand new": "new",
    "Brand New": "new",
    "like new": "used",
    "Mint Condition": "used",
    "A grade Condition": "used",
    "mint condition": "used",
    "a grade condition": "used",
}


def _normalise_condition(raw: str) -> str:
    return _CONDITION_ALIASES.get(raw, raw.lower())


def _fmt_tier(tier: str) -> str:
    return _TIER_DISPLAY.get(tier, tier.replace("_", " ").title())


def compute_market_summary(metadata_list: list[dict[str, Any]]) -> MarketSummary:
    if not metadata_list:
        return MarketSummary(
            total=0,
            latest_listed_at=None,
            oldest_listed_at=None,
            price_min=0.0,
            price_max=0.0,
            price_median=0.0,
            condition_counts={},
            condition_median_prices={},
            ram_distribution={},
            storage_type_counts={},
            gpu_tier_stats=[],
            year_counts={},
            unknown_gpu_count=0,
        )

    prices: list[float] = []
    dates: list[str] = []
    condition_prices: dict[str, list[float]] = defaultdict(list)
    condition_counts: dict[str, int] = defaultdict(int)
    ram_counts: dict[str, int] = defaultdict(int)
    storage_type_counts: dict[str, int] = defaultdict(int)
    gpu_tier_prices: dict[str, list[float]] = defaultdict(list)
    year_counts: dict[str, int] = defaultdict(int)
    unknown_gpu_count = 0

    for m in metadata_list:
        price = float(m.get("price_lkr") or 0)
        if price > 0:
            prices.append(price)

        condition = _normalise_condition(str(m.get("condition") or "unknown"))
        condition_counts[condition] += 1
        if price > 0:
            condition_prices[condition].append(price)

        ram = m.get("ram_gb")
        if ram and int(ram) >= 4:
            ram_counts[f"{int(ram)} GB"] += 1

        spec_raw = m.get("spec_json")
        if spec_raw:
            try:
                spec = json.loads(spec_raw)
                st = (spec.get("storage_type") or "").upper()
                if st:
                    storage_type_counts[st] += 1
                date = spec.get("listed_at")
                if date:
                    dates.append(str(date))
            except (json.JSONDecodeError, AttributeError, TypeError):
                pass

        gpu_tier = str(m.get("gpu_tier") or "unknown")
        if gpu_tier in ("unknown", ""):
            unknown_gpu_count += 1
        else:
            if price > 0:
                gpu_tier_prices[gpu_tier].append(price)

        year = m.get("listed_year")
        if year and int(year) > 2000:
            year_counts[str(int(year))] += 1

    top_tiers = sorted(
        gpu_tier_prices.keys(),
        key=lambda t: len(gpu_tier_prices[t]),
        reverse=True,
    )[:12]

    gpu_tier_stats = [
        TierStat(
            tier=_fmt_tier(t),
            count=len(gpu_tier_prices[t]),
            median_price=round(statistics.median(gpu_tier_prices[t]), 0),
            min_price=min(gpu_tier_prices[t]),
            max_price=max(gpu_tier_prices[t]),
        )
        for t in top_tiers
    ]

    ram_distribution = dict(sorted(ram_counts.items(), key=lambda x: int(x[0].split()[0])))

    return MarketSummary(
        total=len(metadata_list),
        latest_listed_at=max(dates) if dates else None,
        oldest_listed_at=min(dates) if dates else None,
        price_min=min(prices) if prices else 0.0,
        price_max=max(prices) if prices else 0.0,
        price_median=round(statistics.median(prices), 0) if prices else 0.0,
        condition_counts=dict(condition_counts),
        condition_median_prices={
            c: round(statistics.median(ps), 0) for c, ps in condition_prices.items()
        },
        ram_distribution=ram_distribution,
        storage_type_counts=dict(storage_type_counts),
        gpu_tier_stats=gpu_tier_stats,
        year_counts=dict(sorted(year_counts.items())),
        unknown_gpu_count=unknown_gpu_count,
    )
