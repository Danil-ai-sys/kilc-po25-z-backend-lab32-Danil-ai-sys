"""Lab 32: load testing with Locust.

These tests do not run Locust. They read locustfile.py and the CSV files that
your four runs wrote to results/.

Run: pytest tests/test_15_load.py
"""
import ast
import csv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCUSTFILE = ROOT / "locustfile.py"
RUNS = {
    "a": "Visitor, 50 users, 1 worker",
    "b": "Forgetful, 50 users, 1 worker",
    "c": "Forgetful, 200 users, 1 worker",
    "d": "Forgetful, 200 users, --workers 4",
}


@pytest.fixture(scope="module")
def tree() -> ast.Module:
    if not LOCUSTFILE.exists():
        pytest.fail("locustfile.py is missing: make it in the folder of this README")
    return ast.parse(LOCUSTFILE.read_text(encoding="utf-8"))


def user_class(tree: ast.Module, name: str) -> ast.ClassDef:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            bases = [ast.unparse(base) for base in node.bases]
            assert "HttpUser" in bases, f"class {name} must be an HttpUser: class {name}(HttpUser)"
            return node
    pytest.fail(f"locustfile.py has no class {name}")


def tasks(cls: ast.ClassDef) -> list[ast.FunctionDef]:
    return [
        f for f in cls.body
        if isinstance(f, ast.FunctionDef) and any("task" in ast.unparse(d) for d in f.decorator_list)
    ]


def has_wait_time(cls: ast.ClassDef) -> bool:
    return any(isinstance(n, ast.Assign) and any(ast.unparse(t) == "wait_time" for t in n.targets) for n in cls.body)


def test_visitor(tree):
    visitor = user_class(tree, "Visitor")
    assert has_wait_time(visitor), "Visitor needs wait_time = between(1, 3): real people pause between clicks"
    assert len(tasks(visitor)) >= 4, "Visitor needs at least 4 @task methods: list, one item, actions, make an action"
    source = ast.unparse(visitor)
    assert "on_start" in source, "Visitor logs in once, in on_start"
    assert "Authorization" in source, "Visitor keeps the token in self.client.headers['Authorization']"


def test_visitor_reads_more_than_it_writes(tree):
    visitor = user_class(tree, "Visitor")
    weight = {}
    for f in tasks(visitor):
        deco = next(ast.unparse(d) for d in f.decorator_list if "task" in ast.unparse(d))
        weight[f.name] = int(deco.split("(")[1].rstrip(")")) if "(" in deco else 1
        weight[f.name] *= -1 if ".post(" in ast.unparse(f) else 1
    reads = sum(w for w in weight.values() if w > 0)
    writes = -sum(w for w in weight.values() if w < 0)
    assert reads > writes, f"most real requests are reads: give the GET tasks bigger weights, @task(5). Now {weight}"


def test_forgetful(tree):
    forgetful = user_class(tree, "Forgetful")
    assert has_wait_time(forgetful), "Forgetful needs wait_time too"
    body = " ".join(ast.unparse(f) for f in tasks(forgetful))
    assert "auth/token" in body, "Forgetful logs in inside its task, before every request"


def test_uses_api_v1(tree):
    assert "/api/v1" in LOCUSTFILE.read_text(encoding="utf-8"), "call the /api/v1 addresses from lab 31"


def aggregated(run: str) -> dict:
    path = ROOT / "results" / f"{run}_stats.csv"
    if not path.exists():
        pytest.fail(f"results/{run}_stats.csv is missing: do run {run.upper()} ({RUNS[run]}) with --csv results/{run}")
    rows = [row for row in csv.DictReader(path.open(encoding="utf-8")) if row["Name"] == "Aggregated"]
    assert rows, f"results/{run}_stats.csv has no Aggregated row: did the run finish?"
    return rows[0]


@pytest.mark.parametrize("run", RUNS)
def test_run_was_made(run):
    row = aggregated(run)
    assert int(row["Request Count"]) >= 100, f"run {run.upper()} made only {row['Request Count']} requests: run it for 60 s"


def test_visitor_run_has_no_failures():
    row = aggregated("a")
    failed = int(row["Failure Count"]) / max(int(row["Request Count"]), 1)
    assert failed < 0.05, f"run A failed on {failed:.0%} of requests: check the server log before you measure"


def test_runs_have_the_right_users():
    for run in RUNS:
        aggregated(run)
        names = {row["Name"] for row in csv.DictReader((ROOT / "results" / f"{run}_stats.csv").open(encoding="utf-8"))}
        visitor_like = any("/users/me" not in n and "auth" not in n and n != "Aggregated" and "/users" not in n for n in names)
        if run == "a":
            assert visitor_like, "run A must be Visitor: locust -f locustfile.py Visitor ..."
        else:
            assert not visitor_like, f"run {run.upper()} must be Forgetful only: locust -f locustfile.py Forgetful ..."
