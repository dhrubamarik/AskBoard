import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .database import init_db
from .routes import auth, glossary, pages,datasets,ask
from .routes import account

logger = logging.getLogger(__name__)

FRONTEND_STATIC_DIR = (
    Path(__file__).resolve().parents[2] / "frontend" / "static"
)

DEFAULT_ERROR_CODES = {
    400: "invalid_request",
    401: "not_authenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "invalid_request",
    429: "too_many_attempts",
    500: "internal_error",
}

DEFAULT_ERROR_MESSAGES = {
    400: "The request could not be completed.",
    401: "Sign in to continue.",
    403: "You do not have permission to do that.",
    404: "The requested resource was not found.",
    405: "That method is not allowed.",
    409: "The request conflicts with existing data.",
    422: "Please check the submitted fields.",
    429: "Too many attempts. Try again in a few minutes.",
    500: "Something went wrong. Please try again.",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AskBoard",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount(
    "/static",
    StaticFiles(directory=str(FRONTEND_STATIC_DIR)),
    name="static",
)


def error_content(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    is_api_write = (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and (
            request.url.path == "/api"
            or request.url.path.startswith("/api/")
        )
    )

    if is_api_write:
        origin = request.headers.get("origin")
        if origin:
            parsed_origin = urlparse(origin)
            request_host = request.headers.get("host", "")
            if (
                not parsed_origin.netloc
                or parsed_origin.netloc.lower() != request_host.lower()
            ):
                response = JSONResponse(
                    status_code=403,
                    content=error_content(
                        "bad_origin",
                        "Request origin is not allowed.",
                    ),
                )
                add_security_headers(response)
                return response

    response = await call_next(request)
    add_security_headers(response)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    if (
        isinstance(exc.detail, dict)
        and "code" in exc.detail
        and "message" in exc.detail
    ):
        code = str(exc.detail["code"])
        message = str(exc.detail["message"])
    else:
        code = DEFAULT_ERROR_CODES.get(exc.status_code, "request_failed")
        if isinstance(exc.detail, str) and exc.detail:
            message = exc.detail
        else:
            message = DEFAULT_ERROR_MESSAGES.get(
                exc.status_code,
                "The request could not be completed.",
            )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_content(code, message),
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=error_content(
            "invalid_request",
            "Please check the submitted fields.",
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception("Unhandled server error")
    return JSONResponse(
        status_code=500,
        content=error_content(
            "internal_error",
            "Something went wrong. Please try again.",
        ),
    )


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(glossary.router)
app.include_router(ask.router)
app.include_router(account.router)