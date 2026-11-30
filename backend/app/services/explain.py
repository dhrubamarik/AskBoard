"""Build the "why did it change" explainer as a waterfall of contributors.

Every number comes from rows already in the dashboard payload. Nothing is
recomputed from the source table and nothing is estimated.

The explainer is only built when the result holds all three of:
    a period column, a category column, and one numeric metric.
Otherwise it returns None and the section stays hidden.

Step values are rounded to two decimals. The sum of the steps can therefore
differ from the true total by a cent or two, exactly as a rounded table does.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any

MAX_STEPS = 5
MIN_CATEGORY_VALUES = 2
MAX_CATEGORY_VALUES = 12

_MONTH_LABEL = re.compile(r"^(?P<month>[A-Za-z]{3,9})\s+(?P<year>\d{4})$")
_YEAR_MONTH = re.compile(r"^(?P<year>\d{4})-(?P<month>\d{2})$")
_DAY_MONTH_YEAR = re.compile(
    r"^(?P<day>\d{1,2})\s+(?P<month>[A-Za-z]{3,9})\s+(?P<year>\d{4})$"
)

_MONTH_NUMBERS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if value != value:
            return None
        return float(value)
    if isinstance(value, str):
        text = value.replace(",", "").strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None
    return None


def parse_period(value: Any) -> _dt.datetime | None:
    if isinstance(value, _dt.datetime):
        return value
    if isinstance(value, _dt.date):
        return _dt.datetime(value.year, value.month, value.day)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    try:
        return _dt.datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        pass

    day_label = _DAY_MONTH_YEAR.match(text)
    if day_label:
        number = _MONTH_NUMBERS.get(day_label["month"].lower()[:3])
        if number:
            try:
                return _dt.datetime(
                    int(day_label["year"]), number, int(day_label["day"])
                )
            except ValueError:
                return None

    year_month = _YEAR_MONTH.match(text)
    if year_month:
        try:
            return _dt.datetime(int(year_month["year"]), int(year_month["month"]), 1)
        except ValueError:
            return None

    month_label = _MONTH_LABEL.match(text)
    if month_label:
        number = _MONTH_NUMBERS.get(month_label["month"].lower()[:3])
        if number:
            try:
                return _dt.datetime(int(month_label["year"]), number, 1)
            except ValueError:
                return None

    return None


def display_period(value: Any) -> str:
    if isinstance(value, str) and _MONTH_LABEL.match(value.strip()):
        return value.strip()
    moment = parse_period(value)
    if moment is None:
        return str(value)
    if moment.day == 1 and moment.hour == 0 and moment.minute == 0:
        return moment.strftime("%b %Y")
    return moment.strftime("%d %b %Y")


def format_number(value: float) -> str:
    return f"{value:,.2f}"


def _join(parts: list[str]) -> str:
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _looks_like_period(values: list[Any]) -> bool:
    seen = 0
    for value in values:
        if value is None:
            continue
        if not isinstance(value, (str, _dt.date, _dt.datetime)):
            return False
        if parse_period(value) is None:
            return False
        seen += 1
    return seen > 0


def _looks_like_numeric(values: list[Any]) -> bool:
    seen = 0
    for value in values:
        if value is None:
            continue
        if as_number(value) is None:
            return False
        seen += 1
    return seen > 0


def result_roles(payload: dict) -> dict[str, int | None]:
    """Locate the period, metric and category columns of a result set."""
    columns = payload.get("columns") or []
    rows = payload.get("rows") or []
    if not columns or not rows:
        return {"period": None, "metric": None, "category": None}

    width = len(columns)
    by_column = {
        index: [row[index] if index < len(row) else None for row in rows]
        for index in range(width)
    }

    period = None
    for index in range(width):
        if _looks_like_period(by_column[index]):
            period = index
            break

    metric = None
    for index in reversed(range(width)):
        if index == period:
            continue
        if _looks_like_numeric(by_column[index]):
            metric = index
            break

    category = None
    category_size = 0
    for index in range(width):
        if index in (period, metric):
            continue
        distinct = {value for value in by_column[index] if value is not None}
        size = len(distinct)
        if MIN_CATEGORY_VALUES <= size <= MAX_CATEGORY_VALUES:
            if category is None or size < category_size:
                category, category_size = index, size

    return {"period": period, "metric": metric, "category": category}


def _metric_label(payload: dict, metric_index: int) -> str:
    for chart in payload.get("charts") or []:
        if isinstance(chart, dict):
            label = chart.get("y_label")
            if isinstance(label, str) and label.strip():
                return label.strip()
    columns = payload.get("columns") or []
    if 0 <= metric_index < len(columns):
        return str(columns[metric_index])
    return "The total"


def build_explainer(payload: dict) -> dict | None:
    columns = payload.get("columns") or []
    rows = payload.get("rows") or []
    if len(columns) < 3 or len(rows) < 4:
        return None

    roles = result_roles(payload)
    period_index = roles["period"]
    metric_index = roles["metric"]
    category_index = roles["category"]
    if period_index is None or metric_index is None or category_index is None:
        return None

    buckets: dict[_dt.datetime, dict[str, float]] = {}
    labels: dict[_dt.datetime, str] = {}
    for row in rows:
        moment = parse_period(row[period_index])
        amount = as_number(row[metric_index])
        label = row[category_index]
        if moment is None or amount is None or label is None:
            continue
        buckets.setdefault(moment, {})
        buckets[moment][str(label)] = buckets[moment].get(str(label), 0.0) + amount
        labels.setdefault(moment, display_period(row[period_index]))

    ordered = sorted(buckets)
    if len(ordered) < 2:
        return None

    previous_key, latest_key = ordered[-2], ordered[-1]
    previous, latest = buckets[previous_key], buckets[latest_key]

    moves = []
    for name in set(previous) | set(latest):
        before = previous.get(name, 0.0)
        after = latest.get(name, 0.0)
        moves.append((name, before, after, after - before))
    moves = [move for move in moves if abs(move[3]) >= 0.01]
    if not moves:
        return None
    moves.sort(key=lambda move: abs(move[3]), reverse=True)

    top, tail = moves[:MAX_STEPS], moves[MAX_STEPS:]

    steps = [
        {
            "label": name,
            "value": round(change, 2),
            "previous": round(before, 2),
            "latest": round(after, 2),
        }
        for name, before, after, change in top
    ]
    if tail:
        steps.append(
            {
                "label": f"Other ({len(tail)})",
                "value": round(sum(move[3] for move in tail), 2),
                "previous": round(sum(move[1] for move in tail), 2),
                "latest": round(sum(move[2] for move in tail), 2),
            }
        )

    start_value = round(sum(previous.values()), 2)
    end_value = round(sum(latest.values()), 2)
    delta = round(end_value - start_value, 2)

    metric_label = _metric_label(payload, metric_index)
    from_label = labels[previous_key]
    to_label = labels[latest_key]

    if delta > 0.004:
        direction = "up"
        headline = (
            f"{metric_label} rose {format_number(abs(delta))} "
            f"from {from_label} to {to_label}"
        )
    elif delta < -0.004:
        direction = "down"
        headline = (
            f"{metric_label} fell {format_number(abs(delta))} "
            f"from {from_label} to {to_label}"
        )
    else:
        direction = "flat"
        headline = f"{metric_label} was unchanged from {from_label} to {to_label}"

    named = [step for step in steps if not step["label"].startswith("Other (")][:2]
    clauses = []
    for step in named:
        word = "added" if step["value"] >= 0 else "took away"
        clauses.append(f"{step['label']} {word} {format_number(abs(step['value']))}")
    sentence = headline + ". " + _join(clauses) + "." if clauses else headline + "."

    return {
        "kind": "change",
        "title": f"Why the change from {from_label} to {to_label}",
        "metric_label": metric_label,
        "from_period": from_label,
        "to_period": to_label,
        "start_label": f"Total, {from_label}",
        "end_label": f"Total, {to_label}",
        "start_value": start_value,
        "end_value": end_value,
        "delta": delta,
        "direction": direction,
        "steps": steps,
        "sentence": sentence,
    }