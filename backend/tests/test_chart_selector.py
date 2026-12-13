"""Tests for deterministic chart_selector rules and CORS middleware."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.chart_selector import ChartRecommendation, select_chart
from backend.app.main import create_app


def test_select_chart_1x1_numeric_returns_kpi() -> None:
    """Verify a single-row single-numeric-column result recommends a KPI card."""
    chart = select_chart(
        ["total_revenue"],
        [{"total_revenue": 124560.75}],
        title="Total revenue",
    )

    assert isinstance(chart, ChartRecommendation)
    assert chart.chart_type == "kpi"
    assert chart.y_column == "total_revenue"
    assert chart.value == 124560.75
    assert chart.title == "Total revenue"


def test_select_chart_date_and_numeric_returns_line() -> None:
    """Verify date/month + numeric columns recommend a line chart."""
    chart = select_chart(
        ["month", "revenue"],
        [
            {"month": "2025-01", "revenue": 1000.0},
            {"month": "2025-02", "revenue": 1450.5},
            {"month": "2025-03", "revenue": 1320.25},
        ],
    )

    assert chart.chart_type == "line"
    assert chart.x_column == "month"
    assert chart.y_column == "revenue"


def test_select_chart_category_up_to_12_and_numeric_returns_bar() -> None:
    """Verify category (<=12) + numeric recommends a bar chart."""
    rows = [{"category": f"Cat {i}", "sales": i * 100} for i in range(1, 13)]
    chart = select_chart(["category", "sales"], rows)

    assert chart.chart_type == "bar"
    assert chart.x_column == "category"
    assert chart.y_column == "sales"


def test_select_chart_category_over_12_falls_back_to_table() -> None:
    """Verify category (>12) + single numeric falls back to table only."""
    rows = [{"customer_name": f"Customer {i}", "orders": i} for i in range(1, 14)]
    chart = select_chart(["customer_name", "orders"], rows)

    assert chart.chart_type == "table"


def test_select_chart_two_numerics_returns_scatter() -> None:
    """Verify two numeric columns recommend a scatter plot."""
    rows = [
        {"order_count": 3, "total_spent": 120.5},
        {"order_count": 7, "total_spent": 480.0},
        {"order_count": 12, "total_spent": 990.25},
    ]
    chart = select_chart(["order_count", "total_spent"], rows)

    assert chart.chart_type == "scatter"
    assert chart.x_column == "order_count"
    assert chart.y_column == "total_spent"


def test_select_chart_fallbacks_for_empty_boolean_and_text_results() -> None:
    """Verify empty rows, boolean columns, and 1x1 text fall back to table."""
    assert select_chart(["id"], []).chart_type == "table"
    assert select_chart([], []).chart_type == "table"
    assert select_chart(["top_country"], [{"top_country": "United States"}]).chart_type == "table"
    assert (
        select_chart(
            ["in_stock", "count"],
            [{"in_stock": True, "count": 90}, {"in_stock": False, "count": 10}],
        ).chart_type
        == "bar"
    )
    assert select_chart(["in_stock"], [{"in_stock": True}]).chart_type == "table"


def test_cors_allows_local_vite_origin() -> None:
    """Verify FastAPI CORS middleware responds with Allow-Origin for localhost:5173."""
    app = create_app()
    with TestClient(app) as client:
        resp = client.options(
            "/query",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )

    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
