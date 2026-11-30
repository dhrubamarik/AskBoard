from pathlib import Path

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse, RedirectResponse

from ..core.deps import get_current_user_optional
from ..models.user import User


PAGES_DIR = Path(__file__).resolve().parents[3] / "frontend" / "pages"


router = APIRouter()


def page_file(name: str) -> Path:
    return PAGES_DIR / name


def signed_in_page(name: str) -> Response:
    response = FileResponse(page_file(name))
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/landing", include_in_schema=False)
def landing_page() -> FileResponse:
    return FileResponse(page_file("landing.html"))


@router.get("/login", include_in_schema=False)
def login_page(
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    if current_user is not None:
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(page_file("login.html"))


@router.get("/register", include_in_schema=False)
def register_page(
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    if current_user is not None:
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(page_file("register.html"))


@router.get("/", include_in_schema=False)
def app_page(
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    if current_user is None:
        return RedirectResponse(url="/login", status_code=302)

    return signed_in_page("app.html")

@router.get("/profile", include_in_schema=False)
def profile_page(
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    if current_user is None:
        return RedirectResponse(url="/login", status_code=302)

    return signed_in_page("profile.html")

@router.get("/settings", include_in_schema=False)
def settings_page(
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    if current_user is None:
        return RedirectResponse(url="/login", status_code=302)

    return signed_in_page("settings.html")