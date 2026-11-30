import os
import shutil
import tempfile
from pathlib import Path

_TEST_DIR = tempfile.mkdtemp(prefix="askboard-phase0-")
os.environ["SECRET_KEY"] = "phase-zero-test-secret-key"
os.environ["ENVIRONMENT"] = "development"
os.environ["DATA_DIR"] = _TEST_DIR
os.environ["DATABASE_URL"] = (
    f"sqlite:///{(Path(_TEST_DIR) / 'test.db').as_posix()}"
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import rate_limit
from app.core.security import verify_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.user import User


def register_user(
    client: TestClient,
    email: str = "ada@example.com",
    password: str = "password123",
    name: str = "Ada Lovelace",
):
    return client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password},
    )


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limit.reset_auth_rate_limits()

    with TestClient(app) as test_client:
        yield test_client

    rate_limit.reset_auth_rate_limits()
    Base.metadata.drop_all(bind=engine)


def test_register_creates_user_sets_cookie_and_hashes_password(client):
    response = register_user(client)

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Ada Lovelace"
    assert body["email"] == "ada@example.com"
    assert "password123" not in response.text

    cookie_header = response.headers.get("set-cookie", "").lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "; secure" not in cookie_header

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "ada@example.com"))
        assert user is not None
        assert user.password_hash != "password123"
        assert verify_password("password123", user.password_hash)


def test_duplicate_email_returns_409(client):
    first = register_user(client)
    assert first.status_code == 200

    second = register_user(
        client,
        email="ADA@EXAMPLE.COM",
        name="Another Name",
    )

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "email_taken"


def test_short_password_returns_inline_error_code(client):
    response = register_user(client, password="short")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_password"


def test_wrong_password_and_unknown_email_share_generic_error(client):
    created = register_user(client)
    assert created.status_code == 200
    client.cookies.clear()

    wrong_password = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "wrongpass"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrongpass"},
    )

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["code"] == "invalid_credentials"
    assert (
        wrong_password.json()["error"]["message"]
        == "Email or password is incorrect."
    )


def test_correct_login_sets_cookie(client):
    created = register_user(client)
    assert created.status_code == 200
    client.cookies.clear()

    response = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "password123"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "ada@example.com"
    assert "askboard_session" in response.cookies


def test_me_requires_cookie_and_returns_current_user(client):
    without_cookie = client.get("/api/auth/me")
    assert without_cookie.status_code == 401
    assert without_cookie.json()["error"]["code"] == "not_authenticated"

    created = register_user(client)
    assert created.status_code == 200

    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == "ada@example.com"


def test_logout_clears_cookie(client):
    created = register_user(client)
    assert created.status_code == 200

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200

    me = client.get("/api/auth/me")
    assert me.status_code == 401


def test_page_routes_and_redirects(client):
    assert client.get("/landing", follow_redirects=False).status_code == 200
    assert client.get("/login", follow_redirects=False).status_code == 200
    assert client.get("/register", follow_redirects=False).status_code == 200

    unauth_app = client.get("/", follow_redirects=False)
    assert unauth_app.status_code == 302
    assert unauth_app.headers["location"] == "/login"

    created = register_user(client)
    assert created.status_code == 200

    login_redirect = client.get("/login", follow_redirects=False)
    register_redirect = client.get("/register", follow_redirects=False)

    assert login_redirect.status_code == 302
    assert login_redirect.headers["location"] == "/"
    assert register_redirect.status_code == 302
    assert register_redirect.headers["location"] == "/"

    app_page = client.get("/", follow_redirects=False)
    assert app_page.status_code == 200
    assert app_page.headers["cache-control"] == "no-store"

    client.post("/api/auth/logout")

    after_logout = client.get("/", follow_redirects=False)
    assert after_logout.status_code == 302
    assert after_logout.headers["location"] == "/login"


def test_eleventh_quick_login_attempt_returns_429(client):
    for _ in range(10):
        response = client.post(
            "/api/auth/login",
            json={
                "email": "locked@example.com",
                "password": "wrongpass",
            },
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={
            "email": "locked@example.com",
            "password": "wrongpass",
        },
    )

    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_attempts"


def test_cross_origin_api_write_is_rejected(client):
    response = client.post(
        "/api/auth/login",
        json={
            "email": "ada@example.com",
            "password": "password123",
        },
        headers={"origin": "http://evil.example"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "bad_origin"


def test_security_headers_and_health_endpoint(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "same-origin"


def teardown_module():
    shutil.rmtree(_TEST_DIR, ignore_errors=True)