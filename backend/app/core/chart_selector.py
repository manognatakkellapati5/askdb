"""Deterministic chart recommendation engine based on query result shape and column types."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from backend.app.core.executor import CellValue

_DATE_VALUE_RE = re.compile(
    r"^\d{4}-\d{2}(?:-\d{2})?(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$"
)
_DATE_NAME_HINTS = ("date", "month", "year", "day", "week", "quarter", "time", "created_at", "paid")
_MAX_BAR_CATEGORIES = 12


class _ColumnKind(StrEnum):
    NUMERIC = "numeric"
    DATE = "date"
    CATEGORY = "category"
    EMPTY = "empty"


ChartType = Literal["kpi", "line", "bar", "pie", "scatter", "table"]


class ChartRecommendation(BaseModel):
    """Structured visualization recommendation returned with query results."""

    chart_type: ChartType
    x_column: str | None = None
    y_column: str | None = None
    title: str | None = None
    value: int | float | None = None


def _is_numeric_value(val: CellValue) -> bool:
    """Return True for ints and floats, explicitly excluding booleans."""
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _is_date_value(val: CellValue) -> bool:
    """Return True if a string value matches common ISO date or year-month formats."""
    return isinstance(val, str) and bool(_DATE_VALUE_RE.match(val.strip()))


def _classify_column(col_name: str, rows: list[dict[str, CellValue]]) -> _ColumnKind:
    """Infer column kind from non-null cell values."""
    non_null = [row[col_name] for row in rows if row.get(col_name) is not None]
    if not non_null:
        return _ColumnKind.EMPTY

    if all(_is_numeric_value(val) for val in non_null):
        # Treat integer-only year columns named 'year' as date-axis when paired with another metric.
        if col_name.lower() == "year" and all(
            isinstance(val, int) and 1900 <= val <= 2100 for val in non_null
        ):
            return _ColumnKind.DATE
        return _ColumnKind.NUMERIC

    if all(_is_date_value(val) for val in non_null):
        return _ColumnKind.DATE

    lowered = col_name.lower()
    if any(hint in lowered for hint in _DATE_NAME_HINTS) and all(
        isinstance(val, str) and _is_date_value(val) for val in non_null
    ):
        return _ColumnKind.DATE

    return _ColumnKind.CATEGORY


def select_chart(
    columns: list[str],
    rows: list[dict[str, CellValue]],
    *,
    title: str | None = None,
) -> ChartRecommendation:
    """Select the best chart type deterministically from columns and rows."""
    if not columns or not rows:
        return ChartRecommendation(chart_type="table", title=title)

    kinds = {col: _classify_column(col, rows) for col in columns}
    numeric_cols = [col for col in columns if kinds[col] == _ColumnKind.NUMERIC]
    date_cols = [col for col in columns if kinds[col] == _ColumnKind.DATE]
    category_cols = [col for col in columns if kinds[col] == _ColumnKind.CATEGORY]

    # Rule 1: 1x1 numeric -> KPI
    if len(rows) == 1 and len(columns) == 1 and len(numeric_cols) == 1:
        col = numeric_cols[0]
        raw_val = rows[0].get(col)
        kpi_val = raw_val if _is_numeric_value(raw_val) else None
        return ChartRecommendation(
            chart_type="kpi",
            y_column=col,
            title=title,
            value=kpi_val,
        )

    # Rule 2: date + numeric -> line
    if date_cols and numeric_cols:
        return ChartRecommendation(
            chart_type="line",
            x_column=date_cols[0],
            y_column=numeric_cols[0],
            title=title,
        )

    # Rule 3: category (<= 12 distinct values) + numeric -> bar
    if category_cols and numeric_cols:
        for cat_col in category_cols:
            distinct_values = {
                row.get(cat_col) for row in rows if row.get(cat_col) is not None
            }
            if 1 <= len(distinct_values) <= _MAX_BAR_CATEGORIES:
                return ChartRecommendation(
                    chart_type="bar",
                    x_column=cat_col,
                    y_column=numeric_cols[0],
                    title=title,
                )

    # Rule 4: two numerics -> scatter
    if len(numeric_cols) >= 2:
        return ChartRecommendation(
            chart_type="scatter",
            x_column=numeric_cols[0],
            y_column=numeric_cols[1],
            title=title,
        )

    # Rule 5: fallback -> table only
    return ChartRecommendation(chart_type="table", title=title)
