import pytest

from clasicheck.domain.models import RawListing
from clasicheck.domain.taxonomy import (
    bucket_ram,
    bucket_storage,
    canonicalize_cpu,
    canonicalize_gpu,
    normalize_spec,
)


@pytest.mark.unit
def test_cpu_canonicalize_known() -> None:
    tier, rank = canonicalize_cpu("Intel Core i7-1185G7")
    assert tier == "i7_11th"
    assert rank > 0


@pytest.mark.unit
def test_cpu_canonicalize_case_insensitive() -> None:
    tier1, rank1 = canonicalize_cpu("intel core i5-1135g7")
    tier2, rank2 = canonicalize_cpu("INTEL CORE I5-1135G7")
    assert tier1 == tier2
    assert rank1 == rank2


@pytest.mark.unit
def test_cpu_canonicalize_unknown_fallback() -> None:
    tier, rank = canonicalize_cpu("Some Unknown CPU XYZ")
    assert tier == "unknown"
    assert rank == 0


@pytest.mark.unit
def test_gpu_canonicalize_known() -> None:
    tier, rank = canonicalize_gpu("NVIDIA GeForce RTX 3060")
    assert "rtx_3060" in tier
    assert rank > 0


@pytest.mark.unit
def test_gpu_canonicalize_unknown_fallback() -> None:
    tier, rank = canonicalize_gpu("Some Random GPU")
    assert tier == "unknown"
    assert rank == 0


@pytest.mark.unit
def test_gpu_canonicalize_rtx_2050() -> None:
    tier, rank = canonicalize_gpu("NVIDIA GeForce RTX 2050")
    assert tier == "rtx_2050"
    assert rank > 0


@pytest.mark.unit
def test_gpu_canonicalize_gtx_10_series() -> None:
    assert canonicalize_gpu("GTX 1060")[0] == "gtx_1060"
    assert canonicalize_gpu("GTX 1050 Ti")[0] == "gtx_1050ti"
    assert canonicalize_gpu("GTX 1050")[0] == "gtx_1050"
    assert canonicalize_gpu("GeForce GTX 1080")[0] == "gtx_1080"


@pytest.mark.unit
def test_gpu_canonicalize_gtx_9_series() -> None:
    assert canonicalize_gpu("GTX 960M")[0] == "gtx_960"
    assert canonicalize_gpu("NVIDIA GTX 950")[0] == "gtx_950"


@pytest.mark.unit
def test_bucket_ram_values() -> None:
    assert bucket_ram(4) == "4gb"
    assert bucket_ram(8) == "8gb"
    assert bucket_ram(16) == "16gb"
    assert bucket_ram(32) == "32gb"
    assert bucket_ram(12) == "8gb"  # rounds down to nearest bucket
    assert bucket_ram(64) == "32gb"  # caps at highest bucket


@pytest.mark.unit
def test_bucket_storage_values() -> None:
    assert bucket_storage(256) == "256gb"
    assert bucket_storage(512) == "512gb"
    assert bucket_storage(1000) == "1tb"
    assert bucket_storage(128) == "256gb"  # rounds up to min bucket
    assert bucket_storage(2000) == "1tb"  # caps at highest bucket


@pytest.mark.unit
def test_normalize_spec_populates_tiers() -> None:
    raw = RawListing(
        title="Dell XPS 15",
        description="Intel Core i7-11800H, NVIDIA RTX 3060, 16GB RAM, 512GB SSD",
        price_lkr=300000,
        source_url="https://example.com/1",
    )
    spec = normalize_spec(
        brand="Dell",
        model="XPS 15",
        cpu="Intel Core i7-11800H",
        gpu="NVIDIA GeForce RTX 3060",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=300000,
        source_url=raw.source_url,
    )
    assert spec.cpu_tier != "unknown"
    assert spec.gpu_tier != "unknown"
    assert spec.cpu_rank > 0
    assert spec.gpu_rank > 0


@pytest.mark.unit
def test_cpu_core5_ultra5_recognized() -> None:
    """Intel Core 5 and Core Ultra 5 (new naming scheme) must not map to unknown."""
    for cpu_str in (
        "Intel Core 5 120U",
        "Intel Core 7 150U",
        "Intel Core Ultra 5 125H",
        "Intel Core Ultra 7 165H",
        "Intel Core 3 100U",
        "Intel Core Ultra 9 185H",
    ):
        tier, rank = canonicalize_cpu(cpu_str)
        assert tier != "unknown", f"Expected known tier for {cpu_str!r}, got {tier!r}"
        assert rank > 0, f"Expected rank > 0 for {cpu_str!r}"


@pytest.mark.unit
def test_integrated_intel_gpu_recognized() -> None:
    """Integrated Intel graphics descriptions must not map to gpu_tier='unknown'."""
    for gpu_str in (
        "Integrated Intel® UHD Graphics",
        "Intel Integrated Graphics",
        "integrated intel iris xe",
    ):
        tier, rank = canonicalize_gpu(gpu_str)
        assert tier != "unknown", f"Expected known tier for {gpu_str!r}, got {tier!r}"
