"""Lab 29: background tasks (thumbnail, notifications) and rate limits (429).

Run: pytest tests/test_13_background_limits.py
"""
import io
import time
import uuid

import pytest

import service
from tests.conftest import ITEMS, PASSWORD, sign_up
from tests.test_12_profile import avatar_url, png

ACTIONS = service.ACTIONS


@pytest.fixture
def user(client):
    person = sign_up(client)
    assert person.headers, "POST /users or POST /auth/token does not work yet"
    return person


@pytest.fixture
def other(client):
    person = sign_up(client)
    assert person.headers, "POST /users or POST /auth/token does not work yet"
    return person


def size_of(picture: bytes) -> tuple[int, int]:
    from PIL import Image

    with Image.open(io.BytesIO(picture)) as image:
        return image.size


def notifications(client, person) -> list:
    r = client.get("/users/me/notifications", headers=person.headers)
    assert r.status_code == 200, f"GET /users/me/notifications gave {r.status_code}: {r.text}"
    return r.json()


def make_action(client, person, item_id):
    return client.post(f"{ITEMS}/{item_id}/{ACTIONS}", json=service.NEW_ACTION, headers=person.headers)


# ---- Part A: thumbnail -----------------------------------------------------------

def test_small_avatar_is_made(client, user):
    url = avatar_url(client, user, png(300, 200))
    r = client.get(url, params={"size": "small"}, headers=user.headers)
    assert r.status_code == 200, f"GET {url}?size=small gave {r.status_code}: {r.text}"
    width, height = size_of(r.content)
    assert max(width, height) == 64, f"the small avatar is {width} x {height}: use image.thumbnail((64, 64))"
    assert (width, height) == (64, 43), f"the small avatar must keep the shape of 300 x 200: got {width} x {height}"


def test_full_avatar_stays_big(client, user):
    url = avatar_url(client, user, png(300, 200))
    assert size_of(client.get(url, headers=user.headers).content) == (300, 200)


def test_bad_size_is_422(client, user):
    url = avatar_url(client, user, png())
    assert client.get(url, params={"size": "huge"}, headers=user.headers).status_code == 422


# ---- Part B: notifications ---------------------------------------------------------

def test_owner_gets_a_notification(client, user, other, make_item):
    item = make_item()
    assert notifications(client, user) == [], "a new user has no notifications"
    assert make_action(client, other, item["id"]).status_code == 201
    notes = notifications(client, user)
    assert len(notes) == 1, f"after one {service.ACTION} by another user the owner must have 1 notification: {notes}"
    assert other.name in notes[0]["text"], f"the text must say who did it ({other.name}): {notes[0]}"
    assert "id" in notes[0]


def test_own_action_gives_no_notification(client, user, make_item):
    item = make_item()
    assert make_action(client, user, item["id"]).status_code == 201
    assert notifications(client, user) == [], f"a {service.ACTION} on your own item must not notify you"


def test_notifications_newest_first(client, user, other, make_item):
    item = make_item()
    make_action(client, other, item["id"])
    make_action(client, other, item["id"])
    notes = notifications(client, user)
    assert len(notes) == 2
    assert notes[0]["id"] > notes[1]["id"], "newest first: order_by(Notification.id.desc())"


def test_notifications_are_private(client, user, other, make_item):
    item = make_item()
    make_action(client, other, item["id"])
    assert notifications(client, other) == [], "each user sees only their own notifications"


def test_notifications_need_a_token(client):
    assert client.get("/users/me/notifications").status_code == 401


# ---- Part C: RateLimiter --------------------------------------------------------------

def test_rate_limiter_window():
    try:
        from app.limits import RateLimiter
    except ImportError:
        pytest.fail("app/limits.py with class RateLimiter is missing")
    limiter = RateLimiter(2, 0.3)
    assert limiter.wait("k") == 0
    limiter.hit("k")
    limiter.hit("k")
    assert limiter.wait("k") >= 1, "after 2 hits out of 2 the key must wait"
    assert limiter.wait("other") == 0, "every key has its own count"
    time.sleep(0.35)
    assert limiter.wait("k") == 0, "after the window has passed the key may go on"


# ---- Part D: login lockout --------------------------------------------------------------

def new_name(client) -> str:
    name = "u" + uuid.uuid4().hex[:8]
    assert client.post("/users", json={"name": name, "password": PASSWORD}).status_code == 201
    return name


def login(client, name, password):
    return client.post("/auth/token", data={"username": name, "password": password})


def test_five_failed_logins_then_429(client):
    name = new_name(client)
    for attempt in range(5):
        r = login(client, name, "wrong-password")
        assert r.status_code == 401, f"failed login {attempt + 1} gave {r.status_code}: the limit is 5"
    r = login(client, name, "wrong-password")
    assert r.status_code == 429, f"the 6th failed login gave {r.status_code}"
    wait = r.headers.get("Retry-After", "")
    assert wait.isdigit() and 1 <= int(wait) <= 60, f"a 429 needs Retry-After in seconds, got {wait!r}"


def test_locked_name_cannot_log_in_even_with_right_password(client):
    name = new_name(client)
    for _ in range(5):
        login(client, name, "wrong-password")
    assert login(client, name, PASSWORD).status_code == 429, "while locked, even the right password gets 429"


def test_lock_is_per_name(client):
    locked, free = new_name(client), new_name(client)
    for _ in range(6):
        login(client, locked, "wrong-password")
    assert login(client, free, PASSWORD).status_code == 200, "another name must not be locked"


def test_good_login_clears_the_count(client):
    name = new_name(client)
    for _ in range(4):
        login(client, name, "wrong-password")
    assert login(client, name, PASSWORD).status_code == 200
    for _ in range(4):
        login(client, name, "wrong-password")
    assert login(client, name, PASSWORD).status_code == 200, "a good login must reset the count: login_limiter.reset(key)"


# ---- Part E: actions per minute -------------------------------------------------------

def test_too_many_actions_is_429(client, user, other, make_item):
    item = make_item()
    for n in range(30):
        r = make_action(client, other, item["id"])
        assert r.status_code == 201, f"{service.ACTION} {n + 1} of 30 gave {r.status_code}: {r.text}"
    r = make_action(client, other, item["id"])
    assert r.status_code == 429, f"{service.ACTION} 31 in one minute gave {r.status_code}: the limit is 30"
    assert r.headers.get("Retry-After", "").isdigit(), "a 429 needs Retry-After"
    assert make_action(client, user, item["id"]).status_code == 201, "another user must not be limited"


def test_reading_is_not_limited(client, user, make_item):
    item = make_item()
    for _ in range(35):
        assert client.get(f"{ITEMS}/{item['id']}/{ACTIONS}").status_code == 200
