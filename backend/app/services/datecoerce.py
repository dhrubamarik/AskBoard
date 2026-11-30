"""Coerce text date columns so generated SQL can group them by period.

The planner writes SQL such as

    DATE_TRUNC('MONTH', CAST(order_date AS TIMESTAMP))

DuckDB accepts only ISO text in that cast. Uploaded files can hold their dates
in another order (day first, month first), and the warehouse keeps the text
exactly as it was uploaded, so the cast raises a Conversion Error.

This module inspects the warehouse table, detects which text columns hold dates,
and rewrites the cast to use the format found in those values. Nothing is
invented: the format comes from the stored data. Values that do not match the
detected format become NULL instead of failing the whole query.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Iterable

LOGGER = logging.getLogger(__name__)

TABLE_NAME = "data"
SAMPLE_SIZE = 500
MIN_MATCH_RATIO = 0.95

# Ordered: ISO shapes come first so a column that a plain CAST already
# understands is left untouched.
_DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%d.%m.%Y",
    "%Y/%m/%d",
)

_CAST = re.compile(
    r"CAST\(\s*(?P<column>(?:\w+\.)?\"?\w+\"?)\s+AS\s+(?P<type>TIMESTAMP|DATE)\s*\)",
    re.IGNORECASE,
)
_SHORTHAND = re.compile(
    r"(?P<column>(?:\w+\.)?\"?\w+\"?)\s*::\s*(?P<type>TIMESTAMP|DATE)\b",
    re.IGNORECASE,
)
_TRUNC = re.compile(
    r"DATE_TRUNC\(\s*'(?P<part>[A-Za-z]+)'\s*,\s*(?P<column>(?:\w+\.)?\"?\w+\"?)\s*\)",
    re.IGNORECASE,
)


def _parses(value: str, fmt: str) -> bool:
    try:
        datetime.strptime(value, fmt)
    except (TypeError, ValueError):
        return False
    return True


def detect_text_date_format(values: Iterable[Any]) -> str | None:
    """Return the one strptime format that explains the sampled values.

    Returns None when the values are already ISO or do not look like dates,
    in which case the caller leaves the SQL alone.
    """
    sample = [str(v).strip() for v in values if v is not None and str(v).strip()]
    if not sample:
        return None

    best_format: str | None = None
    best_ratio = 0.0
    for fmt in _DATE_FORMATS:
        hits = sum(1 for value in sample if _parses(value, fmt))
        ratio = hits / len(sample)
        if ratio > best_ratio:
            best_format, best_ratio = fmt, ratio

    if best_format is None or best_ratio < MIN_MATCH_RATIO:
        return None
    if best_format.startswith("%Y-"):
        return None
    # Day-first is listed before month-first, so a column where both readings
    # parse every value resolves to day first. That matches the demo file.
    if best_ratio < 1.0:
        LOGGER.info(
            "Date format %s matches %.0f%% of %s sampled values",
            best_format,
            best_ratio * 100,
            len(sample),
        )
    return best_format


def _text_columns(connection) -> dict[str, str]:
    """Map lower-case column name to the name as stored, for text columns."""
    try:
        rows = connection.execute(f"DESCRIBE {TABLE_NAME}").fetchall()
    except Exception:
        return {}
    found: dict[str, str] = {}
    for row in rows:
        name = str(row[0])
        kind = str(row[1]).upper()
        if "VARCHAR" in kind or kind == "TEXT":
            found[name.lower()] = name
    return found


def _sampled_values(connection, column: str) -> list[Any]:
    quoted = '"' + column.replace('"', '""') + '"'
    sql = (
        f"SELECT {quoted} FROM {TABLE_NAME} "
        f"WHERE {quoted} IS NOT NULL LIMIT {SAMPLE_SIZE}"
    )
    try:
        return [row[0] for row in connection.execute(sql).fetchall()]
    except Exception:
        return []


def _bare(identifier: str) -> str:
    name = identifier.split(".")[-1].strip()
    if name.startswith('"') and name.endswith('"'):
        name = name[1:-1]
    return name.lower()


def _formats_for(connection, wanted: set[str]) -> dict[str, str]:
    stored = _text_columns(connection)
    formats: dict[str, str] = {}
    for name in wanted:
        column = stored.get(name)
        if column is None:
            continue
        fmt = detect_text_date_format(_sampled_values(connection, column))
        if fmt:
            formats[name] = fmt
    return formats


def rewrite_text_date_casts(connection, sql: str) -> str:
    """Return sql with text date casts replaced by format-aware parsing."""
    candidates = {
        _bare(match.group("column"))
        for pattern in (_CAST, _SHORTHAND, _TRUNC)
        for match in pattern.finditer(sql)
    }
    if not candidates:
        return sql

    formats = _formats_for(connection, candidates)
    if not formats:
        return sql

    def replace_cast(match: re.Match[str]) -> str:
        fmt = formats.get(_bare(match.group("column")))
        if not fmt:
            return match.group(0)
        column = match.group("column")
        cast_type = match.group("type").upper()
        return f"CAST(TRY_STRPTIME({column}, '{fmt}') AS {cast_type})"

    def replace_shorthand(match: re.Match[str]) -> str:
        fmt = formats.get(_bare(match.group("column")))
        if not fmt:
            return match.group(0)
        return f"TRY_STRPTIME({match.group('column')}, '{fmt}')"

    def replace_trunc(match: re.Match[str]) -> str:
        fmt = formats.get(_bare(match.group("column")))
        if not fmt:
            return match.group(0)
        return (
            f"DATE_TRUNC('{match.group('part')}', "
            f"TRY_STRPTIME({match.group('column')}, '{fmt}'))"
        )

    rewritten = _CAST.sub(replace_cast, sql)
    rewritten = _SHORTHAND.sub(replace_shorthand, rewritten)
    rewritten = _TRUNC.sub(replace_trunc, rewritten)
    if rewritten != sql:
        LOGGER.info("Applied date formats to query: %s", formats)
    return rewritten