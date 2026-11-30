import datetime
import decimal
import logging
import time

import duckdb

from app.services.datecoerce import rewrite_text_date_casts

LOGGER = logging.getLogger(__name__)


def clean_value(val):
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.isoformat()
    if isinstance(val, decimal.Decimal):
        return round(float(val), 2)
    if isinstance(val, float):
        if val != val:
            return None
        return round(val, 2)
    return val


def execute_query(duckdb_path: str, sql: str, timeout_seconds: int = 10) -> dict:
    conn = duckdb.connect(duckdb_path, read_only=True)
    start = time.time()

    try:
        # Text date columns (for example DD/MM/YYYY) are rewritten to parse
        # with the format found in the stored values. Best effort: if the
        # rewrite itself fails, run the original SQL unchanged.
        try:
            safe_sql = rewrite_text_date_casts(conn, sql)
        except Exception as exc:
            LOGGER.warning("Date rewrite skipped: %s", exc)
            safe_sql = sql

        result = conn.execute(safe_sql)
        columns = [desc[0] for desc in result.description]
        rows = result.fetchall()

        # Convert tuples to lists and clean dates/decimals for JSON
        rows_list = [[clean_value(cell) for cell in row] for row in rows]

        duration = int((time.time() - start) * 1000)
        return {
            "columns": columns,
            "rows": rows_list,
            "row_count": len(rows_list),
            "duration_ms": duration,
        }
    except Exception as e:
        raise ValueError(f"Database error: {str(e)}")
    finally:
        conn.close()