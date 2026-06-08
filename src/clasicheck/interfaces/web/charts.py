"""Chart data builder: formats appraisal output for Plotly.js visualizations."""

from typing import Any

from clasicheck.interfaces.api.schemas import AppraiseResponse


def build_chart_data(response: AppraiseResponse, *, target_price: float) -> dict[str, Any]:
    """Return serializable chart specifications for a completed appraisal.

    The returned dict is intended for direct JSON serialization and consumption
    by the Plotly.js charts in the dashboard.
    """
    comp_prices = [c.price_lkr for c in response.comparables]
    comp_labels = [f"{c.brand} {c.model}" for c in response.comparables]
    stats = response.stats

    # IQR to Q1/Q3
    q1 = stats.median - stats.iqr / 2
    q3 = stats.median + stats.iqr / 2

    price_distribution = {
        "comparable_prices": comp_prices,
        "comparable_labels": comp_labels,
        "target_prices": [target_price],
        "target_label": "Your listing",
        "median": stats.median,
        "low_band": stats.low_band,
        "high_band": stats.high_band,
    }

    box_plot = {
        "prices": comp_prices,
        "median": stats.median,
        "q1": q1,
        "q3": q3,
        "min": stats.min,
        "max": stats.max,
        "target_price": target_price,
        "recommended_price": response.recommended_price,
    }

    return {
        "price_distribution": price_distribution,
        "box_plot": box_plot,
        "verdict": response.verdict,
    }
