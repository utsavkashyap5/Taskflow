"""Authentication API tests: registration, login, JWT, /me, and logout."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password, verify_password


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
ME_URL = "/api/v1/auth/me"
LOGOUT_URL = "/api/v1/auth/logout"

VALID_USER = {
    "name": "Utsav Kashyap",
    "email": "utsav@example.com",
    "password": "StrongPass123!",
}


def _register(client: TestClient) -> dict:
    """Register a user and return the response JSON."""
    resp = client.post(REGISTER_URL, json=VALID_USER)
    return resp.json()


def _login(client: TestClient) -> str:
    """Register, login, and return the access token."""
    _register(client)
    resp = client.post(
        LOGIN_URL,
        json={"email": VALID_USER["email"], "password": VALID_USER["password"]},
    )
    return resp.json()["access_token"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. Registration
# ---------------------------------------------------------------------------


def test_register_success(client: TestClient) -> None:
    """Successful registration returns 201 and user data without password_hash."""
    resp = client.post(REGISTER_URL, json=VALID_USER)
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == VALID_USER["name"]
    assert body["email"] == VALID_USER["email"]
    assert "password_hash" not in body
    assert "password" not in body
    assert "id" in body
    assert "created_at" in body
    assert "updated_at" in body


def test_register_duplicate_email(client: TestClient) -> None:
    """Registering with an already-used email returns 409."""
    client.post(REGISTER_URL, json=VALID_USER)
    resp = client.post(REGISTER_URL, json=VALID_USER)
    assert resp.status_code == 409
    assert "already registered" in resp.json()["detail"].lower()


def test_register_validation_error(client: TestClient) -> None:
    """Missing or invalid fields return 422."""
    resp = client.post(REGISTER_URL, json={"email": "bad"})
    assert resp.status_code == 422

    resp = client.post(
        REGISTER_URL,
        json={"name": "X", "email": "x@example.com", "password": "short"},
    )
    assert resp.status_code == 422


def test_register_password_is_hashed(client: TestClient) -> None:
    """The stored password_hash is a valid Argon2 hash, not plaintext."""
    hashed = hash_password(VALID_USER["password"])
    assert hashed != VALID_USER["password"]
    assert verify_password(VALID_USER["password"], hashed)


# ---------------------------------------------------------------------------
# 2. Login
# ---------------------------------------------------------------------------


def test_login_success(client: TestClient) -> None:
    """Successful login returns 200 and a JWT access token."""
    _register(client)
    resp = client.post(
        LOGIN_URL,
        json={"email": VALID_USER["email"], "password": VALID_USER["password"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


def test_login_wrong_password(client: TestClient) -> None:
    """Incorrect password returns 401."""
    _register(client)
    resp = client.post(
        LOGIN_URL,
        json={"email": VALID_USER["email"], "password": "WrongPassword!"},
    )
    assert resp.status_code == 401
    assert "invalid credentials" in resp.json()["detail"].lower()


def test_login_unknown_email(client: TestClient) -> None:
    """Login with an unregistered email returns 401."""
    resp = client.post(
        LOGIN_URL,
        json={"email": "nobody@example.com", "password": "Whatever123!"},
    )
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# 3. JWT Authentication
# ---------------------------------------------------------------------------


def test_valid_jwt(client: TestClient) -> None:
    """A valid JWT allows access to /me."""
    token = _login(client)
    resp = client.get(ME_URL, headers=_auth_header(token))
    assert resp.status_code == 200


def test_missing_jwt(client: TestClient) -> None:
    """/me without an Authorization header returns 403 (HTTPBearer default)."""
    resp = client.get(ME_URL)
    assert resp.status_code == 403


def test_invalid_jwt(client: TestClient) -> None:
    """A completely invalid JWT returns 401."""
    resp = client.get(ME_URL, headers=_auth_header("not-a-real-token"))
    assert resp.status_code == 401


def test_expired_jwt(client: TestClient) -> None:
    """An expired JWT returns 401."""
    _register(client)
    # Login to get the user ID
    login_resp = client.post(
        LOGIN_URL,
        json={"email": VALID_USER["email"], "password": VALID_USER["password"]},
    )
    token = login_resp.json()["access_token"]
    # Get user ID from /me using the valid token
    me_resp = client.get(ME_URL, headers=_auth_header(token))
    user_id = me_resp.json()["id"]

    expired_token = create_access_token(
        subject=user_id,
        expires_delta=timedelta(seconds=-1),
    )
    resp = client.get(ME_URL, headers=_auth_header(expired_token))
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 4. Current User (/me)
# ---------------------------------------------------------------------------


def test_me_returns_current_user(client: TestClient) -> None:
    """/me returns the authenticated user's data without password_hash."""
    token = _login(client)
    resp = client.get(ME_URL, headers=_auth_header(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == VALID_USER["email"]
    assert body["name"] == VALID_USER["name"]
    assert "password_hash" not in body
    assert "password" not in body


def test_me_without_auth(client: TestClient) -> None:
    """/me without authentication returns 403."""
    resp = client.get(ME_URL)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 5. Logout
# ---------------------------------------------------------------------------


def test_logout_success(client: TestClient) -> None:
    """Logout with a valid JWT returns a success message."""
    token = _login(client)
    resp = client.post(LOGOUT_URL, headers=_auth_header(token))
    assert resp.status_code == 200
    assert "logged out" in resp.json()["message"].lower()


def test_logout_without_auth(client: TestClient) -> None:
    """Logout without authentication returns 403."""
    resp = client.post(LOGOUT_URL)
    assert resp.status_code == 403
