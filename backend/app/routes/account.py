"""Account settings: display name, password change, account deletion."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..core.deps import get_current_user
from ..core.security import SESSION_COOKIE_NAME, hash_password, verify_password
from ..database import get_db
from ..models.conversation import Conversation, Message, QueryLog
from ..models.dataset import Dataset
from ..models.user import User


router = APIRouter(prefix="/api/account", tags=["account"])

MIN_PASSWORD = 8
MAX_PASSWORD = 128
MAX_NAME = 80


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


@router.patch("/profile")
def update_profile(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    name = str(payload.get("name") or "").strip()
    if not name or len(name) > MAX_NAME:
        raise _error(400, "invalid_name", "Enter a name of 80 characters or fewer.")

    current_user.name = name
    db.commit()
    return {"id": current_user.id, "name": current_user.name, "email": current_user.email}


@router.post("/password")
def change_password(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    current = str(payload.get("current_password") or "")
    new = str(payload.get("new_password") or "")

    if not verify_password(current, current_user.password_hash):
        raise _error(400, "invalid_password", "Your current password is incorrect.")
    if len(new) < MIN_PASSWORD or len(new) > MAX_PASSWORD:
        raise _error(
            400, "invalid_password", "Password must be between 8 and 128 characters."
        )
    if new == current:
        raise _error(
            400, "invalid_password", "Choose a password different from your current one."
        )

    current_user.password_hash = hash_password(new)
    db.commit()
    return {"ok": True}


@router.post("/delete")
def delete_account(
    payload: dict,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    password = str(payload.get("password") or "")
    if not verify_password(password, current_user.password_hash):
        raise _error(400, "invalid_password", "Password is incorrect.")

    datasets = db.scalars(
        select(Dataset).where(Dataset.user_id == current_user.id)
    ).all()

    paths: list[Path] = []
    for dataset in datasets:
        for attribute in ("duckdb_path", "file_path"):
            value = getattr(dataset, attribute, None)
            if value:
                paths.append(Path(str(value)))

    conversation_ids = db.scalars(
        select(Conversation.id).where(Conversation.user_id == current_user.id)
    ).all()

    if conversation_ids:
        db.query(Message).filter(
            Message.conversation_id.in_(conversation_ids)
        ).delete(synchronize_session=False)
        db.query(Conversation).filter(
            Conversation.id.in_(conversation_ids)
        ).delete(synchronize_session=False)

    db.query(QueryLog).filter(
        QueryLog.user_id == current_user.id
    ).delete(synchronize_session=False)

    for dataset in datasets:
        db.delete(dataset)

    db.delete(current_user)
    db.commit()

    root = settings.data_dir.resolve()
    for path in paths:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved == root or root not in resolved.parents:
            continue
        try:
            if resolved.exists():
                resolved.unlink()
        except OSError:
            pass

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=settings.environment == "production",
    )
    return {"ok": True}