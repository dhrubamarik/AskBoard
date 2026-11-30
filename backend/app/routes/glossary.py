from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.deps import get_current_user
from ..database import get_db
from ..models.dataset import Dataset, GlossaryTerm
from ..models.user import User
from ..schemas.dataset import GlossaryTermCreate, GlossaryTermResponse
from ..services import rag

router = APIRouter(prefix="/api/glossary", tags=["glossary"])

@router.post("", response_model=GlossaryTermResponse)
def add_glossary_term(
    payload: GlossaryTermCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # For simplicity, we assume the dataset_id is passed in the body
    # In a real app, you might pass it in the URL.
    dataset_id = getattr(payload, "dataset_id", None)
    if not dataset_id:
        raise HTTPException(status_code=400, detail={"code": "invalid_request", "message": "dataset_id is required."})
        
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    term = GlossaryTerm(
        dataset_id=dataset_id,
        term=payload.term,
        definition=payload.definition,
    )
    db.add(term)
    db.commit()
    db.refresh(term)

    # Rebuild RAG index
    _rebuild_dataset_index(dataset_id, db)
    return term

@router.get("/{dataset_id}", response_model=list[GlossaryTermResponse])
def get_glossary(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})
    
    return dataset.glossary_terms

@router.delete("/{term_id}")
def delete_glossary_term(
    term_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    term = db.scalar(select(GlossaryTerm).where(GlossaryTerm.id == term_id))
    if not term:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Term not found."})
        
    dataset = db.scalar(select(Dataset).where(Dataset.id == term.dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    db.delete(term)
    db.commit()
    _rebuild_dataset_index(dataset.id, db)
    return {"ok": True}

def _rebuild_dataset_index(dataset_id: int, db: Session):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id))
    if not dataset:
        return
    columns = [
        {
            "name": c.name, "label": c.label, "type": c.type, 
            "examples": eval(c.examples) if c.examples else [], 
            "description": c.description
        } for c in dataset.columns
    ]
    terms = [{"term": t.term, "definition": t.definition} for t in dataset.glossary_terms]
    rag.build_index(dataset.id, columns, terms)