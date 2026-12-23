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

<!-- lab 32 instructions below -->

---

# Lab 32: Load testing with Locust

Homework. Deadline: **Fri 11.12, 23:59**. Do lab 31 first: this lab calls `/api/v1` and reads the JSON logs.

Your tests say the API is correct for one user. Now 50 and 200 people use it at once. How fast does it answer, and what breaks first? Locust plays those people: each one is a small Python class that clicks through your API.

You do 4 runs. Each one writes its numbers to `results/`, and you commit them.

| Run | Users | Server | Command ends with |
|---|---|---|---|
| A | `Visitor`, 50 | 1 process | `--csv results/a` |
| B | `Forgetful`, 50 | 1 process | `--csv results/b` |
| C | `Forgetful`, 200 | 1 process | `--csv results/c` |
| D | `Forgetful`, 200 | 4 processes | `--csv results/d` |

## 0. Bring your lab 31 code here (5 min)

- [ ] Clone this repository.
- [ ] Copy from your lab 31 folder: `app/`, `docs/`, `migrations/`, `alembic.ini`, `service.py`, `ARCHITECTURE.md`, `requirements.txt`, `pytest.ini`, `.env.example`, `.env`.
- [ ] Do not copy `tests/`, `bench.py`, `conftest.py`, `make_admin.py`, `.gitignore`, `uploads/`, `.git`, `.venv` or `.db` files.
- [ ] Copy the top part of your lab 31 README over the first 3 lines of this one.
- [ ] `pip install locust`. Do **not** add it to `requirements.txt`: the server does not need it, only your computer does.
- [ ] `git add .`, `git commit -m "Lab 31 code"`, `git push`. Then `git switch -c load`.

## Part A. The normal user (20 min)

- [ ] Make `locustfile.py` next to `service.py`:

```python
"""Load test for the API.

Start the server in one terminal (no --reload):   uvicorn app.main:app --port 8000
Then in another:  locust -f locustfile.py Visitor --headless -u 50 -r 10 -t 60s --host http://127.0.0.1:8000 --csv results/a
"""
import uuid

from locust import HttpUser, between, task

import service

API = "/api/v1"
ITEMS = f"{API}/{service.ITEMS}"
PASSWORD = "load-test-2026"


def sign_up(client) -> tuple[str, str]:
    """A new user. Gives the name and an access token."""
    name = "load" + uuid.uuid4().hex[:8]
    client.post(f"{API}/users", json={"name": name, "password": PASSWORD})
    r = client.post(f"{API}/auth/token", data={"username": name, "password": PASSWORD})
    return name, r.json()["access_token"]


class Visitor(HttpUser):
    """A normal client: logs in once, keeps the token, mostly reads, sometimes makes an action."""

    wait_time = between(1, 3)

    def on_start(self):
        self.name, token = sign_up(self.client)
        self.client.headers["Authorization"] = f"Bearer {token}"
        self.item_id = self.client.post(ITEMS, json=service.NEW_ITEM).json()["id"]

    @task(5)
    def list_items(self):
        self.client.get(ITEMS, params={"limit": 20})

    @task(3)
    def one_item(self):
        self.client.get(f"{ITEMS}/{self.item_id}", name=f"{ITEMS}/[id]")

    @task(2)
    def actions(self):
        self.client.get(f"{ITEMS}/{self.item_id}/{service.ACTIONS}", name=f"{ITEMS}/[id]/{service.ACTIONS}")

    @task(1)
    def make_action(self):
        self.client.post(
            f"{ITEMS}/{self.item_id}/{service.ACTIONS}", json=service.NEW_ACTION, name=f"{ITEMS}/[id]/{service.ACTIONS}"
        )

    @task(1)
    def me(self):
        self.client.get(f"{API}/users/me")
```

- [ ] Terminal 1: `uvicorn app.main:app --port 8000`. Not `fastapi dev`: its reloader watches files and makes the numbers worse.
- [ ] Terminal 2: run A (the command from the top of the file). It takes 60 s and prints a table at the end.
- [ ] Write the numbers of the **Aggregated** row into `REPORT.md`: requests per second, 50 % (median), 95 %, failures.

> **Как читать таблицу.** `50%` (медиана): половина запросов была быстрее этого числа. `95%`: 95 запросов из 100 были быстрее, а 5 медленнее. Среднее врёт: один запрос на 30 секунд портит среднее, но медиану почти не трогает. Поэтому смотрят на 50 % и 95 %.
>
> **Зачем `name=`.** Без него каждый лот попадёт в таблицу отдельной строкой: `/lots/1`, `/lots/2`... С `name` все они одна строка `/lots/[id]`.
>
> **Зачем `wait_time`.** Живой человек не кликает 1000 раз в секунду. `between(1, 3)` значит: после каждого действия пауза от 1 до 3 секунд.

## Part B. The bad client (15 min)

Some apps log in again before every request instead of keeping the token.

- [ ] Add a second class at the end of `locustfile.py`:

```python
class Forgetful(HttpUser):
    """A bad client: logs in again before every request instead of keeping the token."""

    wait_time = between(1, 3)

    def on_start(self):
        self.name, _ = sign_up(self.client)

    @task
    def login_then_read(self):
        r = self.client.post(f"{API}/auth/token", data={"username": self.name, "password": PASSWORD})
        self.client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
```

- [ ] Run B: the same command, but `Forgetful` instead of `Visitor` and `--csv results/b`.
- [ ] Compare `/auth/token` with `/users/me` in the table. Which one is slower, and how many times?

> **Почему вход такой медленный.** Argon2 специально считает долго и берёт много памяти: так перебирать пароли дорого. Один вход в секунду для человека незаметен. Сотня входов в секунду для сервера уже тяжёлая работа.

## Part C. Find what breaks (20 min)

- [ ] Restart the server so it starts clean. Run C: `Forgetful`, `-u 200 -r 20`, `--csv results/c`.
- [ ] Watch terminal 1. Do `ERROR` lines appear? If not, try `-u 300`, and write in the report where it started to break.
- [ ] Find one `ERROR` line in the log and read the last line of its `"error"`. Copy it into `REPORT.md`.

> **Что вы, скорее всего, увидите.** `QueuePool limit of size 5 overflow 10 reached, connection timed out`. У SQLAlchemy 15 соединений с базой. Каждый запрос держит соединение, пока считается Argon2. Двести человек ждут свободное соединение, ждут 30 секунд и получают 500. Узкое место не в базе и не в сети: процессор занят хешами, а пока он занят, соединения не освобождаются.

## Part D. More processes (15 min)

- [ ] Stop the server. Start it with 4 processes: `uvicorn app.main:app --port 8000 --workers 4`.
- [ ] Run D: the same as C, `--csv results/d`.
- [ ] Compare C and D in `REPORT.md`: requests per second, 95 %, failures.

> **Почему стало лучше.** Python в одном процессе считает хеши на одном ядре. Четыре процесса используют четыре ядра. Но у каждого процесса своя память: свой `login_limiter`, свой `action_limiter`, свой список WebSocket-подключений. С 4 процессами бот получает не 5 попыток входа в минуту, а до 20. Как сделать память общей для всех процессов, разбирает lab 33.
>
> **Настоящее лекарство.** Не держать хеш на сервере дольше нужного, а клиенту не входить заново: ваш `Visitor` и refresh-токены из lab 27 как раз для этого.

## Hand in by Fri 11.12, 23:59

- [ ] `results/` has `a_stats.csv`, `b_stats.csv`, `c_stats.csv`, `d_stats.csv` (and the other files Locust wrote)
- [ ] `pytest tests/test_15_load.py`: 10 passed
- [ ] `pytest`: everything passes
- [ ] `REPORT.md` filled in
- [ ] Commit, push, open a PR from `load`, read your own **Files changed**, merge
