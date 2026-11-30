"""Convert text date columns in every warehouse file into real dates.

Run once from the project root, with the backend stopped:

    python backend/scripts/repair_dates.py

Safe to run more than once: columns that already hold DATE or TIMESTAMP
values are skipped.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.datecoerce import detect_text_date_format  # noqa: E402

DATA_DIR = PROJECT_ROOT / "data"
SAMPLE_SIZE = 500


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _target_type(fmt: str) -> str:
    return "TIMESTAMP" if "%H" in fmt else "DATE"


def _repair_table(connection, table: str) -> list[str]:
    described = connection.execute(f"DESCRIBE {_quote(table)}").fetchall()
    text_columns = [
        str(row[0]) for row in described if "VARCHAR" in str(row[1]).upper()
    ]

    replacements: list[str] = []
    notes: list[str] = []
    for column in text_columns:
        quoted = _quote(column)
        rows = connection.execute(
            f"SELECT {quoted} FROM {_quote(table)} "
            f"WHERE {quoted} IS NOT NULL LIMIT {SAMPLE_SIZE}"
        ).fetchall()
        fmt = detect_text_date_format([row[0] for row in rows])
        if not fmt:
            continue
        replacements.append(
            f"CAST(TRY_STRPTIME({quoted}, '{fmt}') AS {_target_type(fmt)}) AS {quoted}"
        )
        notes.append(f"{table}.{column} read as {fmt}")

    if not replacements:
        return notes

    temp = f"{table}_date_fix"
    select = f"SELECT * REPLACE ({', '.join(replacements)}) FROM {_quote(table)}"
    connection.execute(f"CREATE OR REPLACE TABLE {_quote(temp)} AS {select}")
    connection.execute(f"DROP TABLE {_quote(table)}")
    connection.execute(f"ALTER TABLE {_quote(temp)} RENAME TO {_quote(table)}")
    return notes


def main() -> int:
    if not DATA_DIR.exists():
        print(f"No data folder at {DATA_DIR}")
        return 1

    files = sorted(DATA_DIR.rglob("*.duckdb"))
    if not files:
        print(f"No DuckDB files under {DATA_DIR}. Nothing to repair.")
        return 0

    for path in files:
        print(path.relative_to(PROJECT_ROOT))
        connection = duckdb.connect(str(path))
        try:
            tables = [str(row[0]) for row in connection.execute("SHOW TABLES").fetchall()]
            for table in tables:
                connection.execute("BEGIN TRANSACTION")
                try:
                    notes = _repair_table(connection, table)
                    connection.execute("COMMIT")
                except Exception as exc:
                    connection.execute("ROLLBACK")
                    print(f"  {table}: skipped ({exc})")
                    continue
                for note in notes:
                    print(f"  {note}")
                if not notes:
                    print(f"  {table}: no text date columns")
        finally:
            connection.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())