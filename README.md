# Live auction API

REST и WebSocket сервис живого аукциона: пользователи выставляют лоты и делают ставки, участники видят новые ставки в реальном времени.

## How to run

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head
fastapi dev app/main.py
pytest
```

Docs: `/docs`. API addresses start with `/api/v1`; the old ones without the prefix still work. Logs are JSON lines, each with a `request_id` (level: `LOG_LEVEL`).

<!-- lab 31 instructions below -->

---

# Lab 31: API documentation and logs

Homework. Deadline: **Fri 11.12, 23:59** (labs 32 and 33 too). Start from your lab 29 code.

Someone who has never seen your code opens `/docs` and understands the API: what it is for, what to send, what errors come back. And when something breaks on the server, the log says what happened and which request it was.

## 0. Bring your lab 29 code here (5 min)

- [ ] Clone this repository.
- [ ] Copy from your lab 29 folder: `app/`, `docs/`, `migrations/`, `alembic.ini`, `service.py`, `ARCHITECTURE.md`, `requirements.txt`, `pytest.ini`, `.env.example`, `.env`.
- [ ] Do not copy `tests/`, `bench.py`, `conftest.py`, `make_admin.py`, `.gitignore`, `uploads/`, `.git`, `.venv` or `.db` files.
- [ ] Copy the top part of your lab 29 README over the first 3 lines of this one.
- [ ] `git add .`, `git commit -m "Lab 29 code"`, `git push`. Then `git switch -c docs-logs`.

The examples below are for the auction. Use your own words: your service, your items, your actions.

## Part A. Say what the API is (20 min)

- [ ] In `app/main.py`, give the app a version, a description and tags:

```python
DESCRIPTION = """
Live auction: users open lots, others bid, and everyone watching a lot sees new bids at once.

**How to start:** `POST /api/v1/users` to sign up, then the **Authorize** button (or `POST /api/v1/auth/token`).
Access tokens live 15 minutes; get a new pair with `POST /api/v1/auth/refresh`.

Live bids: WebSocket `/api/v1/ws/lots/{lot_id}?token=<access token>`.
"""

TAGS = [
    {"name": "users", "description": "Sign up, your profile, password, avatar and notifications. Admins see all users."},
    {"name": "auth", "description": "Log in, get a new token pair, log out."},
    {"name": "lots", "description": "Lots for sale and the bids on them. Only the owner may change a lot."},
    {"name": "health", "description": "Is the server alive?"},
]

app = FastAPI(title=settings.app_name, version="1.0.0", description=DESCRIPTION, openapi_tags=TAGS)
```

Give `/health` the tag too: `@app.get("/health", tags=["health"])`.

- [ ] Write a docstring for **every** route. FastAPI shows it in `/docs` under the route:

```python
@router.get("/{lot_id}", response_model=LotOut)
def get_lot(lot_id: int, session: SessionDep):
    """One lot."""
    ...


@router.patch("/{lot_id}", response_model=LotOut)
def change_lot(lot_id: int, payload: LotPatch, session: SessionDep, user: CurrentUser):
    """Change the title or the start price. Owner only; send only the fields that change."""
    ...
```

- [ ] `pytest tests/test_14_docs_logs.py -k "version or tags or every_route"`: 3 passed. The third test lists every route that still has no docstring.

> **Что писать в docstring.** Одно-два предложения для человека, который будет вызывать маршрут: что он делает и кому можно. Не «функция получает лот из базы», а «Один лот». Как он устроен внутри, клиенту неважно.

## Part B. Examples and errors (20 min)

- [ ] In `app/schemas.py`, give the bodies an example. Swagger puts it into «Try it out», so nobody has to guess the fields:

```python
class UserIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",                             # a body with "role" gets 422
        json_schema_extra={"examples": [{"name": "aida", "password": "kilc-2026-pass", "display_name": "Aida"}]},
    )
    ...


class LotIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"title": "Old bike", "start_price": 5000}]})
    ...


class BidIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"amount": 6000}]})
    ...
```

The example for your item must have the same fields as `NEW_ITEM` in `service.py`.

- [ ] List the errors each route can give, with `responses=`. 422 and 200 are there by themselves; the rest you add:

```python
@router.get("/{lot_id}", response_model=LotOut, responses={404: {"description": "No lot with this id"}})

@router.patch(
    "/{lot_id}", response_model=LotOut,
    responses={403: {"description": "Not your lot"}, 404: {"description": "No lot with this id"}},
)
```

At least: 404 on get, patch and delete of an item; 403 on patch and delete; 409 on `POST /users`; 401 and 429 on `POST /auth/token`. More is better: 413 and 415 on the avatar, 403 on admin routes.

- [ ] `?offset=` was replaced by `?after=` in lab 25. Mark it old: `offset: Annotated[int, Query(ge=0, deprecated=True)] = 0`. Swagger crosses it out.

- [ ] `pytest tests/test_14_docs_logs.py -k "example or described"`: 8 passed (after part C; the tests look for `/api/v1` addresses)

## Part C. /api/v1 (15 min)

One day you will change the API in a way that breaks old clients: rename a field, remove a route. Then the new version lives at `/api/v2`, and `/api/v1` keeps working for the apps nobody has updated yet. For that, the version has to be in the address from the start.

- [ ] In `app/main.py`, replace the four `include_router` lines:

```python
API = "/api/v1"

for router in (users.router, auth.router, lots.router, ws.router):
    app.include_router(router, prefix=API)
    app.include_router(router, include_in_schema=False)      # old addresses keep working for old clients
```

- [ ] In `app/deps.py`: `OAuth2PasswordBearer(tokenUrl="api/v1/auth/token")`, or the Authorize button calls the old address.

- [ ] `pytest tests/test_14_docs_logs.py -k "v1 or old_addresses or Authorize or example or described"`: 12 passed

> **Почему старые адреса остались.** Ваш Bruno, тесты прошлых лаб и чужие клиенты ходят на `/lots`. Если их убрать, всё это сломается в один день. Правило: новое добавляем рядом, старое помечаем и убираем потом, когда им никто не пользуется. `include_in_schema=False` прячет старые адреса из `/docs`, но они работают.

## Part D. Logs (30 min)

- [ ] In `app/config.py`: `log_level: str = "INFO"`, and `LOG_LEVEL=INFO` in `.env.example`.

- [ ] Make a new file `app/logs.py`:

```python
"""Logs as JSON lines: one line per event, each with the id of its request."""
import json
import logging
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="-")
log = logging.getLogger("app")


class AddRequestId(logging.Filter):
    """Writes the id of the current request into every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        if record.exc_info:
            data["error"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


def setup_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    log.handlers = [handler]
    log.filters = [AddRequestId()]
    log.setLevel(level)
```

- [ ] In `app/main.py`, turn it on before `app = FastAPI(...)`, and add a middleware after it. A middleware runs around every request:

```python
import time
from uuid import uuid4

from app.logs import log, request_id, setup_logging

setup_logging(settings.log_level)

...

@app.middleware("http")
async def log_requests(request: Request, call_next):
    rid = request.headers.get("X-Request-ID", "")
    if not rid or len(rid) > 64:
        rid = uuid4().hex
    request_id.set(rid)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error in %s %s", request.method, request.url.path)
        response = JSONResponse(status_code=500, content={"detail": "Internal server error", "request_id": rid})
    ms = round((time.perf_counter() - start) * 1000)
    log.info("%s %s %s %d ms", request.method, request.url.path, response.status_code, ms)
    response.headers["X-Request-ID"] = rid
    return response
```

- [ ] In `app/routers/auth.py`, a failed login is a warning. The name only:

```python
        log.warning("failed login for %s", form.username)        # the name, never the password
```

- [ ] `pytest tests/test_14_docs_logs.py`: 22 passed
- [ ] `pytest`: everything passes

> **Что такое request_id.** Сервер обслуживает сотни запросов одновременно, и их строки в логе перемешаны. У всех строк одного запроса одинаковый `request_id`, поэтому их легко найти. Пользователь, получивший 500, присылает вам свой `request_id`, и вы находите в логе ошибку с полным traceback.
>
> **Зачем JSON.** Строку `{"level": "WARNING", "message": ...}` читает и человек, и программа. Render, Grafana и другие сервисы умеют искать по полям: все `ERROR` за час, все строки одного запроса.
>
> **Чего нет в логе.** Паролей, токенов, содержимого `.env`. Лог читают многие, иногда хранят годами. Тест `test_tokens_are_not_logged` это проверяет.

## Try it (10 min)

- [ ] `fastapi dev app/main.py` and open `/docs`. Read it as if it were someone else's API: is it clear?
- [ ] Watch the terminal while you click in `/docs`: one JSON line per request.
- [ ] Log in with a wrong password and find the `WARNING` line.
- [ ] Your API is on Render? Push this lab to the branch Render deploys, open **Logs** in the Render dashboard, and find your requests there.

## Hand in by Fri 11.12, 23:59

- [ ] `REPORT.md` filled in
- [ ] `pytest`: everything passes
- [ ] Commit, push, open a PR from `docs-logs`, read your own **Files changed**, merge
