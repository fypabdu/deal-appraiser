"""Unit tests for the chart data builder."""

import pytest

from clasicheck.domain.models import Verdict
from clasicheck.interfaces.api.schemas import AppraiseResponse, ComparableOut, StatsOut
from clasicheck.interfaces.web.charts import build_chart_data


def _response() -> AppraiseResponse:
    stats = StatsOut(
        median=140000.0,
        iqr=10000.0,
        min=120000.0,
        max=160000.0,
        sample_size=3,
        low_band=132500.0,
        high_band=147500.0,
    )
    comparables = [
        ComparableOut(
            listing_id="c1",
            brand="Dell",
            model="XPS",
            price_lkr=135000.0,
            similarity_score=0.95,
            source_url="https://ikman.lk/1",
        ),
        ComparableOut(
            listing_id="c2",
            brand="HP",
            model="Envy",
            price_lkr=142000.0,
            similarity_score=0.85,
            source_url="https://ikman.lk/2",
        ),
        ComparableOut(
            listing_id="c3",
            brand="Lenovo",
            model="T14",
            price_lkr=158000.0,
            similarity_score=0.75,
            source_url="https://ikman.lk/3",
        ),
    ]
    return AppraiseResponse(
        verdict=Verdict.OVERPRICED,
        rendered_text="Overpriced",
        recommended_price=140000.0,
        stats=stats,
        comparables=comparables,
    )


@pytest.mark.unit
def test_chart_data_has_all_chart_types() -> None:
    data = build_chart_data(_response(), target_price=150000.0)
    assert "price_distribution" in data
    assert "box_plot" in data


@pytest.mark.unit
def test_price_distribution_contains_target() -> None:
    data = build_chart_data(_response(), target_price=150000.0)
    dist = data["price_distribution"]
    assert 150000.0 in dist["target_prices"]


@pytest.mark.unit
def test_box_plot_contains_stats() -> None:
    data = build_chart_data(_response(), target_price=150000.0)
    box = data["box_plot"]
    assert box["median"] == 140000.0
    assert box["q1"] is not None
    assert box["q3"] is not None
