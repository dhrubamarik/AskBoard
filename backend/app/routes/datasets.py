import ast
import json
import uuid
from pathlib import Path

import duckdb
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..core.deps import get_current_user
from ..database import get_db
from ..models.dataset import Dataset
from ..models.user import User
from ..schemas.dataset import ColumnHealth, DatasetResponse, HealthReport
from ..services.ingestion import process_upload


router = APIRouter(prefix="/api/datasets", tags=["datasets"])

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def _load_examples(raw) -> list[str]:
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


def _load_json_list(raw) -> list[str]:
    if not raw:
        return []
    try:
        value = json.loads(raw)
        if isinstance(value, list):
            return [str(item) for item in value]
    except (ValueError, TypeError):
        pass
    return []


@router.post("", response_model=DatasetResponse)
def upload_dataset(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dataset:
    if not file.filename:
        raise HTTPException(status_code=400, detail={"code": "invalid_file", "message": "No file provided."})

    safe_name = Path(file.filename).name
    extension = Path(safe_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_file", "message": "Only .csv, .xlsx, and .xls files are supported."},
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    temp_dir = settings.data_dir / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid.uuid4().hex}{extension}"

    try:
        written = 0
        with temp_path.open("wb") as buffer:
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=400,
                        detail={
                            "code": "file_too_large",
                            "message": f"File exceeds the {settings.max_upload_mb} MB limit.",
                        },
                    )
                buffer.write(chunk)

        result = process_upload(temp_path, safe_name, current_user.id, db)
        return result["dataset"]
    except HTTPException:
        if temp_path.exists():
            temp_path.unlink()
        raise
    except Exception as exc:
        if temp_path.exists():
            temp_path.unlink()
        raise HTTPException(status_code=400, detail={"code": "upload_failed", "message": str(exc)})


@router.get("", response_model=list[DatasetResponse])
def list_datasets(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.scalars(
        select(Dataset).where(Dataset.user_id == current_user.id).order_by(Dataset.created_at.desc())
    ).all()


@router.get("/{dataset_id}/health", response_model=HealthReport)
def get_health(dataset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    duplicate_count = 0
    try:
        conn = duckdb.connect(dataset.duckdb_path, read_only=True)
        try:
            df = conn.execute("SELECT * FROM data").df()
            duplicate_count = int(df.duplicated().sum())
        finally:
            conn.close()
    except Exception:
        duplicate_count = 0

    columns_out = [
        ColumnHealth(
            name=c.name,
            label=c.label,
            type=c.type,
            missing_count=c.missing_count,
            unique_count=c.unique_count,
            min_value=c.min_value,
            max_value=c.max_value,
            examples=_load_examples(c.examples),
        )
        for c in dataset.columns
    ]

    fixes = _load_json_list(dataset.fixes_json)
    warnings = _load_json_list(dataset.warnings_json)

    if duplicate_count and not any("duplicate" in item.lower() for item in warnings):
        warnings.append(f"{duplicate_count} duplicate row(s) found.")

    return HealthReport(
        row_count=dataset.row_count,
        column_count=len(dataset.columns),
        duplicate_count=duplicate_count,
        columns=columns_out,
        fixes=fixes,
        warnings=warnings,
    )


@router.get("/{dataset_id}/suggestions")
def get_suggestions(dataset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    buckets = {"date": [], "number": [], "category": [], "text": []}
    for column in dataset.columns:
        buckets.get(column.type, buckets["text"]).append(column)

    def human(label: str) -> str:
        return label.replace("_", " ").strip()

    suggestions = []
    date_col = buckets["date"][0] if buckets["date"] else None
    number_col = buckets["number"][0] if buckets["number"] else None
    category_col = next((c for c in buckets["category"] if c.unique_count <= 20), None)

    if number_col and category_col:
        suggestions.append(f"Total {human(number_col.label)} by {human(category_col.label)}")
    if number_col and date_col:
        suggestions.append(f"Show {human(number_col.label)} over time")
    if number_col:
        suggestions.append(f"What is the average {human(number_col.label)}?")
    if category_col:
        suggestions.append(f"How many rows for each {human(category_col.label)}?")
    if date_col:
        suggestions.append(f"Show the earliest and latest {human(date_col.label)}")

    return {"suggestions": suggestions[:5]}


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    duckdb_path = Path(dataset.duckdb_path)
    if duckdb_path.exists():
        duckdb_path.unlink()

    db.delete(dataset)
    db.commit()
    return {"ok": True}


@router.get("/{dataset_id}/schema-search")
def schema_search(
    dataset_id: int,
    q: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    from ..services import rag
    return {"query": q, "results": rag.search(dataset_id, q, k=5)}