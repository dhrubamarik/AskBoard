import ast
import json
import re
import uuid
from pathlib import Path

import duckdb
import pandas as pd

from ..config import settings
from . import profiling, rag


def clean_column_name(name, existing):
    cleaned = str(name).strip().lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned)
    cleaned = cleaned.strip("_")
    if not cleaned:
        cleaned = "column"

    base = cleaned
    counter = 1
    while cleaned in existing:
        cleaned = f"{base}_{counter}"
        counter += 1

    existing.add(cleaned)
    return cleaned


def detect_type(series):
    non_empty = series.dropna()
    if len(non_empty) == 0:
        return "text"

    if pd.api.types.is_bool_dtype(non_empty):
        return "boolean"
    if pd.api.types.is_numeric_dtype(non_empty):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(non_empty):
        return "date"

    as_text = non_empty.astype(str).str.strip()
    unique_lower = as_text.str.lower().unique()
    if set(unique_lower).issubset({"true", "false", "yes", "no"}) and len(unique_lower) <= 2:
        return "boolean"

    stripped = as_text.str.replace(r"[\$,%]", "", regex=True)
    numeric = pd.to_numeric(stripped, errors="coerce")
    if numeric.notna().mean() > 0.95:
        return "number"

    dates = pd.to_datetime(as_text, errors="coerce", format="mixed")
    if dates.notna().mean() > 0.95:
        return "date"

    if len(as_text.unique()) <= 20:
        return "category"

    return "text"


def _coerce_number(series):
    raw = series.astype(str).str.replace(r"[\$,%]", "", regex=True).str.strip()
    coerced = pd.to_numeric(raw, errors="coerce")
    invalid = int((series.notna() & coerced.isna()).sum())
    return coerced, invalid


def _coerce_date(series):
    coerced = pd.to_datetime(series, errors="coerce", format="mixed")
    invalid = int((series.notna() & coerced.isna()).sum())
    return coerced, invalid

def _parse_dates(series):
    """Return (parsed_series, format_label, warning) or (None, None, None)."""
    non_empty = series.dropna().astype(str).str.strip()
    if len(non_empty) == 0:
        return None, None, None

    for fmt, label in [
        ("%Y-%m-%dT%H:%M:%S", "iso_datetime"),
        ("%Y-%m-%d %H:%M:%S", "iso_datetime"),
        ("%Y-%m-%d", "iso_date"),
    ]:
        try:
            parsed = pd.to_datetime(non_empty, format=fmt, errors="raise")
            if parsed.notna().all():
                coerced = pd.to_datetime(series, format=fmt, errors="coerce")
                return coerced, label, None
        except Exception:
            pass

    day_ok = False
    month_ok = False

    try:
        day_parsed = pd.to_datetime(non_empty, format="%d/%m/%Y", errors="raise")
        day_ok = bool(day_parsed.notna().all())
    except Exception:
        day_ok = False

    try:
        month_parsed = pd.to_datetime(non_empty, format="%m/%d/%Y", errors="raise")
        month_ok = bool(month_parsed.notna().all())
    except Exception:
        month_ok = False

    if day_ok and not month_ok:
        coerced = pd.to_datetime(series, format="%d/%m/%Y", errors="coerce")
        return coerced, "dayfirst", None

    if month_ok and not day_ok:
        coerced = pd.to_datetime(series, format="%m/%d/%Y", errors="coerce")
        return coerced, "monthfirst", None

    if day_ok and month_ok:
        coerced = pd.to_datetime(series, format="%m/%d/%Y", errors="coerce")
        warning = (
            "Date column contains values that could be read as either day-first "
            "or month-first. Assumed month-first. Check the values match your data."
        )
        return coerced, "monthfirst_ambiguous", warning

    return None, None, None

def _case_rank(value):
    if value[:1].isupper() and value[1:].islower():
        return 0
    if value.islower():
        return 1
    if value.isupper() and len(value) > 1:
        return 2
    return 3


def _normalize_category(series):
    original = series.astype(object).where(series.notna(), None)
    text = original.map(lambda v: None if v is None else str(v).strip())
    keys = text.map(lambda v: None if v is None else v.lower())

    mapping = {}
    pairs = pd.DataFrame({"key": keys, "value": text}).dropna()
    for key, group in pairs.groupby("key")["value"]:
        counts = group.value_counts()
        ranked = sorted(
            counts.items(),
            key=lambda item: (-item[1], _case_rank(item[0]), item[0]),
        )
        mapping[key] = ranked[0][0]

    normalized = keys.map(mapping)
    changed = 0
    for before, after in zip(text, normalized):
        if before is None and (after is None or pd.isna(after)):
            continue
        if before != after:
            changed += 1

    return normalized, changed


def _safe_examples(values):
    out = []
    for value in values:
        if value is None:
            continue
        if isinstance(value, float) and pd.isna(value):
            continue
        out.append(str(value))
        if len(out) >= 3:
            break
    return out


def _load_examples(raw):
    if not raw:
        return []
    try:
        value = json.loads(raw)
        return list(value) if isinstance(value, list) else []
    except (ValueError, TypeError):
        pass
    try:
        value = ast.literal_eval(raw)
        return list(value) if isinstance(value, (list, tuple)) else []
    except (ValueError, SyntaxError):
        return []


def process_upload(file_path, original_filename, user_id, db):
    from ..models.dataset import Dataset, DatasetColumn

    fixes = []
    warnings = []

    extension = Path(original_filename).suffix.lower()

    if extension == ".csv":
        df = None
        for enc in ["utf-8", "utf-8-sig", "latin-1"]:
            try:
                df = pd.read_csv(file_path, encoding=enc, sep=None, engine="python")
                break
            except UnicodeDecodeError:
                continue
        if df is None:
            raise ValueError("Could not decode CSV file. Save it as UTF-8 and try again.")
    else:
        df = pd.read_excel(file_path)

    initial_rows = len(df)
    initial_cols = len(df.columns)

    df.dropna(how="all", inplace=True)
    df.dropna(axis=1, how="all", inplace=True)

    if len(df) < initial_rows:
        fixes.append(f"Removed {initial_rows - len(df)} completely empty rows.")
    if len(df.columns) < initial_cols:
        fixes.append(f"Removed {initial_cols - len(df.columns)} completely empty columns.")

    original_labels = [str(c).strip() for c in df.columns]
    existing_cols = set()
    df.columns = [clean_column_name(c, existing_cols) for c in original_labels]

    renamed = sum(1 for a, b in zip(original_labels, df.columns) if a != b)
    if renamed:
        fixes.append(f"Standardized {renamed} column name(s) to lowercase with underscores.")

    for col in df.select_dtypes(include=["object"]).columns:
        before = df[col].copy()
        df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)
        trimmed = int((before.fillna("<na>") != df[col].fillna("<na>")).sum())
        if trimmed:
            fixes.append(f"Trimmed whitespace in {trimmed} value(s) of '{original_labels[list(df.columns).index(col)]}'.")

    duplicate_count = int(df.duplicated().sum())

    types = {col: detect_type(df[col]) for col in df.columns}

    columns_meta = []
    for index, col in enumerate(df.columns):
        ctype = types[col]
        display_label = original_labels[index]

        if ctype == "number":
            df[col], invalid = _coerce_number(df[col])
            if invalid:
                fixes.append(
                    f"{invalid} value(s) in '{display_label}' were not valid numbers and became empty."
                )
            elif ctype == "date":
             parsed, label, format_warning = _parse_dates(df[col])
             if parsed is None:
                warnings.append(
                    f"Column '{display_label}' looked like dates but could not be parsed "
                    "with a single consistent rule. It was left as text."
                )
                ctype = "text"
             else:
                df[col] = parsed
                invalid = int((df[col].apply(lambda v: not pd.isna(v)).sum() == 0))
                if format_warning:
                    warnings.append(f"{display_label}: {format_warning}")
                parses = parsed.notna().sum()
                total = len(parsed)
                if parses < total:
                    warnings.append(
                        f"{total - parses} value(s) in '{display_label}' did not match "
                        f"the chosen format ({label}) and became empty."
                    )
        elif ctype == "category":
            df[col], changed = _normalize_category(df[col])
            if changed:
                fixes.append(
                    f"Normalized {changed} value(s) in '{display_label}' that differed only by letter case."
                )

        missing = int(df[col].isna().sum())
        unique = int(df[col].nunique())

        min_v, max_v = None, None
        if pd.api.types.is_numeric_dtype(df[col]) or pd.api.types.is_datetime64_any_dtype(df[col]):
            filled = df[col].dropna()
            if not filled.empty:
                min_v = str(filled.min())
                max_v = str(filled.max())

        examples = _safe_examples(df[col].dropna().head(5).tolist())

        columns_meta.append({
            "name": col,
            "label": display_label,
            "type": ctype,
            "missing_count": missing,
            "unique_count": unique,
            "min_value": min_v,
            "max_value": max_v,
            "examples": examples,
        })

    if duplicate_count:
        warnings.append(
            f"{duplicate_count} duplicate row(s) were kept. Remove them if they are not genuine repeats."
        )

    dataset_dir = settings.data_dir / "datasets"
    dataset_dir.mkdir(parents=True, exist_ok=True)

    db_id = uuid.uuid4().hex
    file_id = uuid.uuid4().hex
    duckdb_path = str(dataset_dir / f"{db_id}.duckdb")

    conn = duckdb.connect(duckdb_path)
    try:
        conn.execute("CREATE TABLE data AS SELECT * FROM df")
    finally:
        conn.close()

    uploads_dir = settings.data_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    raw_path = uploads_dir / f"{file_id}{extension}"
    file_path.replace(raw_path)

    display_name = Path(original_filename).name

    dataset = Dataset(
        user_id=user_id,
        name=display_name,
        original_filename=display_name,
        row_count=len(df),
        duckdb_path=duckdb_path,
        status="ready",
        fixes_json=json.dumps(fixes),
        warnings_json=json.dumps(warnings),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)

    for meta in columns_meta:
        db.add(DatasetColumn(
            dataset_id=dataset.id,
            name=meta["name"],
            label=meta["label"],
            type=meta["type"],
            missing_count=meta["missing_count"],
            unique_count=meta["unique_count"],
            min_value=meta["min_value"],
            max_value=meta["max_value"],
            examples=json.dumps(meta["examples"]),
        ))
    db.commit()

    col_dicts = [
        {"name": c.name, "label": c.label, "type": c.type, "examples": _load_examples(c.examples)}
        for c in dataset.columns
    ]

    try:
        descriptions = profiling.generate_descriptions(col_dicts)
    except Exception as exc:
        warnings.append(f"Column descriptions could not be generated: {exc}")
        descriptions = {}

    for col in dataset.columns:
        col.description = descriptions.get(col.name, "")
    db.commit()

    try:
        rag.build_index(dataset.id, col_dicts, [])
    except Exception as exc:
        warnings.append(f"Search index could not be built: {exc}")

    return {
        "dataset": dataset,
        "row_count": len(df),
        "column_count": len(df.columns),
        "duplicate_count": duplicate_count,
        "columns": columns_meta,
        "fixes": fixes,
        "warnings": warnings,
    }