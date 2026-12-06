from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from conftest import graph_with, load
from rrotor.testing import FakeHistory, Harness

app = load("nous_app")
CALLS = {
    "nous_discover.network": {"nodes": [], "edges": []},
    "nous_loop.status": {"ticks": [], "totals": {}},
    "nous_evaluate.summary": {"pathways": {}},
}


def visit(tmp_path: Path) -> tuple[Harness, dict]:
    """One visitor's observe: a run of its own (a Harness keeps a run's calls), on the program's one database."""
    h = Harness(
        app, tmp_path, database=tmp_path / "db.sqlite3", graph=graph_with({}), history=FakeHistory(), calls=CALLS
    )
    got = h.call("observe", {})
    assert got.status == "done"
    return h, got.data


def reads(*harnesses: Harness) -> int:
    return sum(len(h.call_calls) for h in harnesses)


def db(tmp_path: Path, *statements: tuple) -> None:
    with sqlite3.connect(tmp_path / "db.sqlite3") as c:
        for s in statements:
            c.execute(*s)


def test_one_read_serves_every_visitor_while_fresh(tmp_path: Path) -> None:
    visits = [visit(tmp_path) for _ in range(5)]
    assert all(data["network"] == {"nodes": [], "edges": []} for _, data in visits)
    assert reads(*(h for h, _ in visits)) == 3  # the three programs read once, not once per visitor


def test_a_stale_snapshot_is_read_again(tmp_path: Path) -> None:
    first, _ = visit(tmp_path)
    db(tmp_path, ("update snapshot set at = ?", (time.time() - app.FRESH - 1,)))
    second, data = visit(tmp_path)
    assert reads(first, second) == 6 and data["age"] < app.FRESH


def test_while_another_run_reads_the_last_snapshot_is_served(tmp_path: Path) -> None:
    visit(tmp_path)
    db(
        tmp_path,
        ("update snapshot set at = ?", (time.time() - 300,)),
        ("update lease set holder = 'other', until = ?", (time.time() + 60,)),
    )
    h, data = visit(tmp_path)
    assert data["age"] >= 300 and reads(h) == 0


def test_nothing_read_yet_and_another_run_reading_says_warming(tmp_path: Path) -> None:
    db(
        tmp_path,
        ("create table lease (id integer primary key check (id = 1), holder text, until real)",),
        ("insert into lease values (1, 'other', ?)", (time.time() + 60,)),
    )
    h, data = visit(tmp_path)
    assert data == {"warming": True} and reads(h) == 0


def test_a_lease_left_by_a_dead_run_is_taken_over(tmp_path: Path) -> None:
    visit(tmp_path)
    db(tmp_path, ("update snapshot set at = 0",), ("update lease set holder = 'dead', until = ?", (time.time() - 1,)))
    h, data = visit(tmp_path)
    assert reads(h) == 3 and data["age"] < app.FRESH


def test_a_fresh_read_is_published_for_the_page_and_refresh_reads_again(tmp_path: Path) -> None:
    h, data = visit(tmp_path)
    assert h.published["snapshot"]["network"] == data["network"] and "read_at" in h.published["snapshot"]
    again = Harness(
        app, tmp_path, database=tmp_path / "db.sqlite3", graph=graph_with({}), history=FakeHistory(), calls=CALLS
    )
    db(tmp_path, ("update snapshot set at = ?", (time.time() - 60,)))
    assert again.call("refresh", {}).status == "done" and "snapshot" in again.published
