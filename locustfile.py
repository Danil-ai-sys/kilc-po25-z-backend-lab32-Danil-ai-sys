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


class Forgetful(HttpUser):
    """A bad client: logs in again before every request instead of keeping the token."""

    wait_time = between(1, 3)

    def on_start(self):
        self.name, _ = sign_up(self.client)

    @task
    def login_then_read(self):
        r = self.client.post(f"{API}/auth/token", data={"username": self.name, "password": PASSWORD})
        self.client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
