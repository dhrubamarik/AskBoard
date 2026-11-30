from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..core.deps import get_current_user
from ..core.rate_limit import consume_auth_attempt
from ..core.security import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    create_token,
    hash_password,
    run_dummy_verify,
    verify_password,
)
from ..database import get_db
from ..models.user import User
from ..schemas.auth import LoginRequest, RegisterRequest, UserResponse


router = APIRouter(prefix="/api/auth", tags=["auth"])


def auth_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


def set_session_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_token(user_id),
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
        path="/",
    )


@router.post("/register", response_model=UserResponse)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    email = str(payload.email).strip().lower()

    if not consume_auth_attempt("register", request, email):
        raise auth_error(
            429,
            "too_many_attempts",
            "Too many attempts. Try again in a few minutes.",
        )

    name = payload.name.strip()
    if not name or len(name) > 80:
        raise auth_error(
            400,
            "invalid_name",
            "Enter a name of 80 characters or fewer.",
        )

    password = payload.password
    if len(password) < 8 or len(password) > 128:
        raise auth_error(
            400,
            "invalid_password",
            "Password must be between 8 and 128 characters.",
        )

    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise auth_error(
            409,
            "email_taken",
            "An account with this email already exists.",
        )

    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
    )
    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise auth_error(
            409,
            "email_taken",
            "An account with this email already exists.",
        )

    db.refresh(user)
    set_session_cookie(response, user.id)
    return user


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    email = str(payload.email).strip().lower()

    if not consume_auth_attempt("login", request, email):
        raise auth_error(
            429,
            "too_many_attempts",
            "Too many attempts. Try again in a few minutes.",
        )

    user = db.scalar(select(User).where(User.email == email))

    if user is None:
        run_dummy_verify(payload.password)
        raise auth_error(
            401,
            "invalid_credentials",
            "Email or password is incorrect.",
        )

    if not verify_password(payload.password, user.password_hash):
        raise auth_error(
            401,
            "invalid_credentials",
            "Email or password is incorrect.",
        )

    set_session_cookie(response, user.id)
    return user


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=settings.environment == "production",
    )
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user