"""Lab 31: API documentation, /api/v1, logs with request_id.

Run: pytest tests/test_14_docs_logs.py
"""
import json
import logging
import uuid

import pytest
from fastapi.testclient import TestClient

import service
from tests.conftest import ITEMS, PASSWORD

API = "/api/v1"


@pytest.fixture(scope="module")
def schema(client) -> dict:
    r = client.get("/openapi.json")
    assert r.status_code == 200, r.text
    return r.json()


def operations(schema: dict):
    """Every (method, path, operation) in the schema."""
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            yield method, path, operation


def op(schema: dict, path: str, method: str) -> dict:
    if method not in schema["paths"].get(path, {}):
        pytest.fail(f"{method.upper()} {path} is not in /docs yet: include the routers with prefix={API!r}")
    return schema["paths"][path][method]


def body_schema(schema: dict, path: str, method: str = "post") -> dict:
    operation = op(schema, path, method)
    ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    return schema["components"]["schemas"][ref.rsplit("/", 1)[1]]


# ---- Part A: what the API is ----------------------------------------------------

def test_version_and_description(schema):
    info = schema["info"]
    assert info["version"] != "0.1.0", "FastAPI(version=...) is still the default 0.1.0: give your API a version, 1.0.0"
    assert len(info.get("description", "")) >= 40, "FastAPI(description=...) must say what the API does and how to start"


def test_tags_have_descriptions(schema):
    tags = {tag["name"]: tag.get("description", "") for tag in schema.get("tags", [])}
    for name in ("users", "auth", ITEMS.strip("/")):
        assert tags.get(name), f"openapi_tags needs a description for the tag {name!r}: {tags}"


def test_every_route_has_a_description(schema):
    missing = [f"{m.upper()} {p}" for m, p, op in operations(schema) if not op.get("description")]
    assert not missing, f"write a docstring for: {', '.join(missing)}"


# ---- Part B: examples and errors -------------------------------------------------

def test_sign_up_has_an_example(schema):
    user_in = body_schema(schema, f"{API}/users")
    assert user_in.get("examples"), "UserIn needs json_schema_extra={'examples': [...]}"


def test_new_item_has_an_example(schema):
    item_in = body_schema(schema, f"{API}{ITEMS}")
    assert item_in.get("examples"), f"the schema of POST {ITEMS} needs examples"
    assert item_in["examples"][0].keys() == service.NEW_ITEM.keys(), "the example must have the same fields as a real body"


def test_new_action_has_an_example(schema):
    item_id = next(iter(path_ids(schema)), None)
    assert item_id, f"no {API}{ITEMS}/{{id}} in the schema yet"
    action_in = body_schema(schema, f"{API}{ITEMS}/{{{item_id}}}/{service.ACTIONS}")
    assert action_in.get("examples"), f"the schema of POST .../{service.ACTIONS} needs examples"


def path_ids(schema):
    """The name of the id in /items/{...}: lot_id, poll_id, ..."""
    for path in schema["paths"]:
        if path.startswith(f"{API}{ITEMS}/{{") and path.count("/") == 4:
            yield path.split("{")[1].split("}")[0]


@pytest.mark.parametrize("method, tail, codes", [
    ("get", "", {"404"}),
    ("patch", "", {"403", "404"}),
    ("delete", "", {"403", "404"}),
])
def test_item_errors_are_described(schema, method, tail, codes):
    item_id = next(iter(path_ids(schema)), None)
    assert item_id, f"no {API}{ITEMS}/{{id}} in the schema yet"
    responses = op(schema, f"{API}{ITEMS}/{{{item_id}}}{tail}", method)["responses"]
    assert codes <= responses.keys(), f"{method.upper()} {ITEMS}/{{id}} must list {sorted(codes)} in responses=: has {sorted(responses)}"


def test_sign_up_409_is_described(schema):
    assert "409" in op(schema, f"{API}/users", "post")["responses"], "POST /users must list 409 (name taken)"


def test_login_errors_are_described(schema):
    responses = op(schema, f"{API}/auth/token", "post")["responses"]
    assert {"401", "429"} <= responses.keys(), f"POST /auth/token must list 401 and 429: has {sorted(responses)}"


# ---- Part C: /api/v1 ---------------------------------------------------------------

def test_schema_has_only_v1_paths(schema):
    other = [p for p in schema["paths"] if not p.startswith(API) and p != "/health"]
    assert not other, f"only {API}/... and /health go into /docs, found: {other[:5]}"


def test_v1_works(client):
    name = "u" + uuid.uuid4().hex[:8]
    assert client.post(f"{API}/users", json={"name": name, "password": PASSWORD}).status_code == 201
    r = client.post(f"{API}/auth/token", data={"username": name, "password": PASSWORD})
    assert r.status_code == 200, r.text
    me = client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["name"] == name


def test_old_addresses_still_work(client):
    assert client.get(ITEMS).status_code == 200, f"old clients still call {ITEMS}: keep the old routes, out of /docs"


def test_authorize_button_uses_v1(schema):
    flows = [s.get("flows", {}).get("password", {}) for s in schema["components"]["securitySchemes"].values()]
    urls = [flow.get("tokenUrl", "") for flow in flows]
    assert any("api/v1/auth/token" in url for url in urls), f"OAuth2PasswordBearer(tokenUrl=...) must point to api/v1/auth/token: {urls}"


# ---- Part D: logs -------------------------------------------------------------------

def app_records(caplog):
    return [r for r in caplog.records if r.name == "app"]


def test_response_has_request_id(client):
    first = client.get("/health").headers.get("X-Request-ID")
    second = client.get("/health").headers.get("X-Request-ID")
    assert first and second, "every response needs an X-Request-ID header"
    assert first != second, "every request needs a new id"


def test_request_id_from_client_is_kept(client):
    r = client.get("/health", headers={"X-Request-ID": "kilc-test-42"})
    assert r.headers.get("X-Request-ID") == "kilc-test-42", "if the client sends X-Request-ID, use it"


def test_every_request_is_logged(client, caplog):
    caplog.set_level(logging.INFO, logger="app")
    r = client.get("/health", headers={"X-Request-ID": "kilc-log-1"})
    lines = [rec for rec in app_records(caplog) if "GET /health 200" in rec.getMessage()]
    assert lines, f"log one line per request like 'GET /health 200 3 ms': got {[x.getMessage() for x in app_records(caplog)]}"
    assert lines[0].getMessage().endswith("ms"), "the line ends with the time in ms"
    assert getattr(lines[0], "request_id", None) == "kilc-log-1", "every record needs request_id (the AddRequestId filter)"


def test_failed_login_is_a_warning_without_the_password(client, caplog):
    caplog.set_level(logging.INFO, logger="app")
    name = "u" + uuid.uuid4().hex[:8]
    client.post("/users", json={"name": name, "password": PASSWORD})
    client.post(f"{API}/auth/token", data={"username": name, "password": "my-secret-guess-77"})
    warnings = [r for r in app_records(caplog) if r.levelno == logging.WARNING]
    assert any(name in r.getMessage() for r in warnings), "a failed login needs a WARNING with the user name"
    assert "my-secret-guess-77" not in caplog.text, "never write a password into the log"


def test_tokens_are_not_logged(client, caplog):
    caplog.set_level(logging.DEBUG, logger="app")
    name = "u" + uuid.uuid4().hex[:8]
    client.post("/users", json={"name": name, "password": PASSWORD})
    token = client.post(f"{API}/auth/token", data={"username": name, "password": PASSWORD}).json()["access_token"]
    client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token}"})
    assert token not in caplog.text and PASSWORD not in caplog.text, "no tokens or passwords in the log"


def test_crash_gives_500_with_request_id(client, caplog):
    from app.main import app

    def boom():
        raise RuntimeError("test crash")

    if not any(getattr(route, "path", "") == "/test-crash" for route in app.routes):
        app.add_api_route("/test-crash", boom, include_in_schema=False)
    caplog.set_level(logging.INFO, logger="app")
    plain = TestClient(app, raise_server_exceptions=False)      # like a real server: no Python error in the test
    r = plain.get("/test-crash", headers={"X-Request-ID": "kilc-crash-1"})
    assert r.status_code == 500, f"an error in a route must give 500, got {r.status_code}"
    answer = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    assert answer.get("request_id") == "kilc-crash-1", f"the 500 answer needs request_id as JSON, so the user can report it: {r.text}"
    errors = [rec for rec in app_records(caplog) if rec.levelno == logging.ERROR]
    assert errors and errors[0].exc_info, "log the crash with log.exception(...): level ERROR with the traceback"
    assert getattr(errors[0], "request_id", None) == "kilc-crash-1"


def test_json_formatter():
    try:
        from app.logs import JsonFormatter
    except ImportError:
        pytest.fail("app/logs.py with JsonFormatter is missing")
    record = logging.LogRecord("app", logging.INFO, __file__, 1, "GET %s %s", ("/health", 200), None)
    record.request_id = "abc"
    line = JsonFormatter().format(record)
    data = json.loads(line)
    assert data.get("message") == "GET /health 200" and data.get("level") == "INFO" and data.get("request_id") == "abc", data
    assert "time" in data
