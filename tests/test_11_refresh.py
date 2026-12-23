"""Lab 27: refresh tokens and logout.

Run: pytest tests/test_11_refresh.py
"""
import time
import uuid

import jwt
import pytest
from sqlalchemy import text

from tests.conftest import PASSWORD


def peek(token: str) -> dict:
    """What is inside a JWT. Anyone can read it without the key: it is signed, not encrypted."""
    return jwt.decode(token, options={"verify_signature": False})


@pytest.fixture
def pair(client) -> dict:
    """A new user and the answer of POST /auth/token for them."""
    name = "u" + uuid.uuid4().hex[:8]
    r = client.post("/users", json={"name": name, "password": PASSWORD})
    assert r.status_code == 201, r.text
    r = client.post("/auth/token", data={"username": name, "password": PASSWORD})
    assert r.status_code == 200, r.text
    answer = r.json()
    if "refresh_token" not in answer:
        pytest.fail(f"POST /auth/token must give refresh_token too: add it to Token and to login. Got {sorted(answer)}")
    answer["name"] = name
    return answer


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def refresh(client, token: str):
    return client.post("/auth/refresh", json={"refresh_token": token})


# ---- Lesson 1: two tokens ----------------------------------------------------

def test_login_gives_two_tokens(pair):
    assert pair["access_token"] and pair["refresh_token"]
    assert pair["access_token"] != pair["refresh_token"]
    assert pair["token_type"] == "bearer"


def test_tokens_have_a_type(pair):
    access, refresh_ = peek(pair["access_token"]), peek(pair["refresh_token"])
    assert access.get("type") == "access", f'the access token needs "type": "access" in its payload. Got {access}'
    assert refresh_.get("type") == "refresh", f'the refresh token needs "type": "refresh" in its payload. Got {refresh_}'
    assert refresh_.get("jti"), 'the refresh token needs "jti": the id of its row in refresh_tokens'


def test_access_is_short_and_refresh_is_long(pair):
    now = time.time()
    access_left = peek(pair["access_token"])["exp"] - now
    refresh_left = peek(pair["refresh_token"])["exp"] - now
    assert access_left <= 60 * 60, f"the access token lives {access_left / 60:.0f} minutes: keep it short (15)"
    assert refresh_left >= 24 * 60 * 60, f"the refresh token lives {refresh_left / 3600:.1f} hours: give it days (7)"


def test_refresh_token_is_stored(pair):
    from app.database import engine

    jti = peek(pair["refresh_token"]).get("jti")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT used FROM refresh_tokens WHERE jti = :jti"), {"jti": jti}).first()
    assert row is not None, "login must add a row to refresh_tokens with the token's jti"
    assert not row[0], "a new refresh token must have used = False"


def test_refresh_token_is_not_an_access_token(client, pair):
    r = client.get("/users/me", headers=bearer(pair["refresh_token"]))
    assert r.status_code == 401, (
        f"GET /users/me with a refresh token gave {r.status_code}: read_access_token must check type == \"access\""
    )


def test_access_token_still_works(client, pair):
    r = client.get("/users/me", headers=bearer(pair["access_token"]))
    assert r.status_code == 200, r.text
    assert r.json()["name"] == pair["name"]


# ---- Lesson 1: POST /auth/refresh --------------------------------------------

def test_refresh_gives_a_new_pair(client, pair):
    r = refresh(client, pair["refresh_token"])
    assert r.status_code == 200, f"POST /auth/refresh gave {r.status_code}: {r.text}"
    new = r.json()
    assert new.get("access_token") and new.get("refresh_token"), f"refresh must answer with both tokens: {new}"
    assert new["refresh_token"] != pair["refresh_token"], "refresh must give a NEW refresh token"
    me = client.get("/users/me", headers=bearer(new["access_token"]))
    assert me.status_code == 200 and me.json()["name"] == pair["name"], "the new access token must work for the same user"


def test_access_token_cannot_refresh(client, pair):
    r = refresh(client, pair["access_token"])
    assert r.status_code == 401, f"an access token in /auth/refresh gave {r.status_code}: check type == \"refresh\""


def test_broken_refresh_token_is_401(client):
    assert refresh(client, "not-a-token").status_code == 401


def test_refresh_without_body_is_422(client):
    assert client.post("/auth/refresh", json={}).status_code == 422


# ---- Lesson 2: one use only, reuse, logout -----------------------------------

def test_refresh_token_works_once(client, pair):
    assert refresh(client, pair["refresh_token"]).status_code == 200
    r = refresh(client, pair["refresh_token"])
    assert r.status_code == 401, f"the same refresh token twice gave {r.status_code}: mark it used = True"


def test_reuse_closes_every_refresh_token(client, pair):
    """Somebody copied the old token. After it comes back, the newer one must stop working too."""
    newer = refresh(client, pair["refresh_token"]).json()["refresh_token"]
    assert refresh(client, pair["refresh_token"]).status_code == 401
    r = refresh(client, newer)
    assert r.status_code == 401, (
        "after a used refresh token came back, every refresh token of this user must be marked used"
    )


def test_logout(client, pair):
    r = client.post("/auth/logout", json={"refresh_token": pair["refresh_token"]})
    assert r.status_code == 204, f"POST /auth/logout gave {r.status_code}: {r.text}"
    assert refresh(client, pair["refresh_token"]).status_code == 401, "after logout the refresh token must not work"


def test_logout_with_broken_token_is_401(client):
    assert client.post("/auth/logout", json={"refresh_token": "not-a-token"}).status_code == 401
