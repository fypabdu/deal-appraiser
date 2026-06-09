"""Canonical hardware taxonomy: maps raw CPU/GPU strings to tier tokens and numeric ranks."""

import re

from clasicheck.domain.models import LaptopSpec

# (pattern, tier_token, rank)
# Patterns are matched case-insensitively against the full CPU string.
# Higher rank = more capable. Ordered from most to least specific.
_CPU_RULES: list[tuple[str, str, int]] = [
    # Intel 13th gen
    (r"i9.?13", "i9_13th", 18),
    (r"i7.?13", "i7_13th", 16),
    (r"i5.?13", "i5_13th", 14),
    (r"i3.?13", "i3_13th", 12),
    # Intel 12th gen
    (r"i9.?12", "i9_12th", 17),
    (r"i7.?12", "i7_12th", 15),
    (r"i5.?12", "i5_12th", 13),
    (r"i3.?12", "i3_12th", 11),
    # Intel 11th gen
    (r"i9.?11", "i9_11th", 16),
    (r"i7.?11", "i7_11th", 14),
    (r"i5.?11", "i5_11th", 12),
    (r"i3.?11", "i3_11th", 10),
    # Intel 10th gen
    (r"i7.?10", "i7_10th", 13),
    (r"i5.?10", "i5_10th", 11),
    (r"i3.?10", "i3_10th", 9),
    # Intel older (7th-9th gen heuristic)
    (r"i9", "i9_legacy", 15),
    (r"i7", "i7_legacy", 12),
    (r"i5", "i5_legacy", 10),
    (r"i3", "i3_legacy", 8),
    # AMD Ryzen 7000 series
    (r"ryzen\s*9\s*7", "r9_7000", 19),
    (r"ryzen\s*7\s*7", "r7_7000", 17),
    (r"ryzen\s*5\s*7", "r5_7000", 15),
    # AMD Ryzen 6000 series
    (r"ryzen\s*9\s*6", "r9_6000", 18),
    (r"ryzen\s*7\s*6", "r7_6000", 16),
    (r"ryzen\s*5\s*6", "r5_6000", 14),
    # AMD Ryzen 5000 series
    (r"ryzen\s*9\s*5", "r9_5000", 17),
    (r"ryzen\s*7\s*5", "r7_5000", 15),
    (r"ryzen\s*5\s*5", "r5_5000", 13),
    (r"ryzen\s*3\s*5", "r3_5000", 9),
    # AMD Ryzen 4000 series
    (r"ryzen\s*7\s*4", "r7_4000", 14),
    (r"ryzen\s*5\s*4", "r5_4000", 12),
    # AMD Ryzen generic fallback
    (r"ryzen\s*9", "r9_legacy", 16),
    (r"ryzen\s*7", "r7_legacy", 13),
    (r"ryzen\s*5", "r5_legacy", 11),
    (r"ryzen\s*3", "r3_legacy", 7),
    # Intel Core Ultra (Meteor/Arrow Lake, 2023+) -- must precede plain "core N" rules
    (r"core\s*ultra\s*9", "intel_ultra_9", 19),
    (r"core\s*ultra\s*7", "intel_ultra_7", 17),
    (r"core\s*ultra\s*5", "intel_ultra_5", 14),
    (r"core\s*ultra\s*3", "intel_ultra_3", 11),
    # Intel Core 5/7/9 (Lunar/Arrow Lake consumer, 2024+)
    (r"core\s*9", "intel_core_9", 17),
    (r"core\s*7", "intel_core_7", 15),
    (r"core\s*5", "intel_core_5", 12),
    (r"core\s*3", "intel_core_3", 9),
    # Intel Celeron / Pentium (budget)
    (r"celeron", "celeron", 2),
    (r"pentium", "pentium", 3),
    # Apple Silicon
    (r"m3\s*(pro|max|ultra)", "apple_m3_pro", 20),
    (r"m3", "apple_m3", 18),
    (r"m2\s*(pro|max|ultra)", "apple_m2_pro", 19),
    (r"m2", "apple_m2", 17),
    (r"m1\s*(pro|max|ultra)", "apple_m1_pro", 18),
    (r"m1", "apple_m1", 16),
]

_GPU_RULES: list[tuple[str, str, int]] = [
    # NVIDIA RTX 40 series
    (r"rtx\s*4090", "rtx_4090", 20),
    (r"rtx\s*4080", "rtx_4080", 19),
    (r"rtx\s*4070", "rtx_4070", 18),
    (r"rtx\s*4060", "rtx_4060", 17),
    (r"rtx\s*4050", "rtx_4050", 16),
    # NVIDIA RTX 30 series
    (r"rtx\s*3080", "rtx_3080", 17),
    (r"rtx\s*3070", "rtx_3070", 16),
    (r"rtx\s*3060", "rtx_3060", 15),
    (r"rtx\s*3050", "rtx_3050", 14),
    # NVIDIA RTX 20 series
    (r"rtx\s*2080", "rtx_2080", 15),
    (r"rtx\s*2070", "rtx_2070", 14),
    (r"rtx\s*2060", "rtx_2060", 13),
    (r"rtx\s*2050", "rtx_2050", 11),
    # NVIDIA GTX 16 series
    (r"gtx\s*1660", "gtx_1660", 12),
    (r"gtx\s*1650", "gtx_1650", 11),
    # NVIDIA GTX 10 series (very common in Sri Lanka used market)
    (r"gtx\s*1080", "gtx_1080", 13),
    (r"gtx\s*1070", "gtx_1070", 12),
    (r"gtx\s*1060", "gtx_1060", 11),
    (r"gtx\s*1050\s*ti", "gtx_1050ti", 9),
    (r"gtx\s*1050", "gtx_1050", 8),
    # NVIDIA GTX 9 series
    (r"gtx\s*980", "gtx_980", 10),
    (r"gtx\s*970", "gtx_970", 9),
    (r"gtx\s*960", "gtx_960", 8),
    (r"gtx\s*950", "gtx_950", 7),
    (r"gtx\s*940", "gtx_940", 5),
    (r"gtx\s*930", "gtx_930", 4),
    # NVIDIA MX series (budget discrete)
    (r"mx\s*5", "nvidia_mx500", 7),
    (r"mx\s*4", "nvidia_mx400", 6),
    (r"mx\s*3", "nvidia_mx300", 5),
    (r"mx\s*2", "nvidia_mx200", 4),
    (r"\bmx\b", "nvidia_mx", 5),
    # AMD Radeon RX 7000
    (r"rx\s*7900", "rx_7900", 19),
    (r"rx\s*7800", "rx_7800", 18),
    (r"rx\s*7700", "rx_7700", 17),
    (r"rx\s*7600", "rx_7600", 16),
    # AMD Radeon RX 6000
    (r"rx\s*6800", "rx_6800", 17),
    (r"rx\s*6700", "rx_6700", 16),
    (r"rx\s*6600", "rx_6600", 15),
    (r"rx\s*6500", "rx_6500", 13),
    # AMD Radeon RX 5000
    (r"rx\s*5700", "rx_5700", 14),
    (r"rx\s*5600", "rx_5600", 13),
    (r"rx\s*5500", "rx_5500", 12),
    # Intel Arc
    (r"arc\s*a7", "intel_arc_a7", 14),
    (r"arc\s*a5", "intel_arc_a5", 12),
    (r"arc\s*a3", "intel_arc_a3", 10),
    (r"\barc\b", "intel_arc", 11),
    # Intel integrated
    (r"iris\s*xe", "intel_iris_xe", 4),
    (r"iris\s*plus", "intel_iris_plus", 3),
    (r"uhd\s*6", "intel_uhd_600", 3),
    (r"uhd\s*7", "intel_uhd_700", 4),
    (r"\buhd\b", "intel_uhd", 3),
    (r"intel\s*(hd|graphics)", "intel_hd", 2),
    # Generic "Integrated Intel® Graphics" / "Intel Integrated Graphics" (both orders)
    (r"integrated\s+intel|intel\s+integrated", "intel_integrated", 3),
    # AMD integrated (Radeon without explicit RX)
    (r"radeon\s*rx", "amd_radeon_rx", 10),
    (r"radeon\s*vega", "amd_vega", 5),
    (r"radeon\s*graphics", "amd_radeon_integrated", 4),
    (r"\bradeon\b", "amd_radeon", 6),
    # Apple GPU (integrated in Apple Silicon)
    (r"apple\s*(m3|m2|m1)", "apple_gpu", 8),
]

_RAM_BUCKETS = [4, 8, 16, 32]
_STORAGE_BUCKETS = [256, 512, 1000]


def canonicalize_cpu(cpu_string: str) -> tuple[str, int]:
    """Return (tier_token, rank) for a raw CPU string. Falls back to ('unknown', 0)."""
    normalized = cpu_string.lower()
    for pattern, tier, rank in _CPU_RULES:
        if re.search(pattern, normalized):
            return tier, rank
    return "unknown", 0


def canonicalize_gpu(gpu_string: str) -> tuple[str, int]:
    """Return (tier_token, rank) for a raw GPU string. Falls back to ('unknown', 0)."""
    normalized = gpu_string.lower()
    for pattern, tier, rank in _GPU_RULES:
        if re.search(pattern, normalized):
            return tier, rank
    return "unknown", 0


def bucket_ram(ram_gb: int) -> str:
    """Map a RAM value to the nearest lower bucket label."""
    for bucket in reversed(_RAM_BUCKETS):
        if ram_gb >= bucket:
            return f"{bucket}gb"
    return f"{_RAM_BUCKETS[0]}gb"


def bucket_storage(storage_gb: int) -> str:
    """Map a storage value to the nearest bucket label."""
    for bucket in _STORAGE_BUCKETS:
        if storage_gb <= bucket:
            return f"{bucket}gb" if bucket < 1000 else "1tb"
    return "1tb"


def normalize_spec(
    *,
    brand: str,
    model: str,
    cpu: str,
    gpu: str,
    ram_gb: int,
    storage_gb: int,
    storage_type: str,
    condition: str,
    price_lkr: float,
    source_url: str,
    listed_at: str | None = None,
    windows_included: bool = False,
    warranty_months: int = 0,
) -> LaptopSpec:
    """Build a fully normalized LaptopSpec from raw field values."""
    cpu_tier, cpu_rank = canonicalize_cpu(cpu)
    gpu_tier, gpu_rank = canonicalize_gpu(gpu)
    return LaptopSpec(
        brand=brand,
        model=model,
        cpu=cpu,
        gpu=gpu,
        ram_gb=ram_gb,
        storage_gb=storage_gb,
        storage_type=storage_type,
        condition=condition,
        price_lkr=price_lkr,
        source_url=source_url,
        cpu_tier=cpu_tier,
        gpu_tier=gpu_tier,
        cpu_rank=cpu_rank,
        gpu_rank=gpu_rank,
        listed_at=listed_at,
        windows_included=windows_included,
        warranty_months=warranty_months,
    )
