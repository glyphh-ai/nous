from __future__ import annotations

from pathlib import Path

from conftest import graph_with, load
from rrotor.testing import FakeHistory, Harness

discover = load("nous_discover")
RUNS = [
    {"id": f"r{i}", "program": "nous_cap_1", "function": "solve", "status": "done", "caller": "program", "created_at": "2026-12-05T00:00:00Z", "by": None}
    for i in range(4)
] + [{"id": "f1", "program": "nous_cap_2", "function": "solve", "status": "failed", "caller": "program", "created_at": "2026-12-05T00:00:00Z", "by": None}]


def harness(tmp_path: Path) -> Harness:
    g = graph_with({"nous_cap_1": "days between two dates", "nous_cap_2": "days of the week for dates", "nous_voice": "text to speech"})
    return Harness(discover, tmp_path, graph=g, history=FakeHistory(RUNS))


def test_find_ranks_by_words_and_record(tmp_path: Path) -> None:
    got = harness(tmp_path).call("find", {"text": "how many days between these dates", "prefix": "nous_cap_"})
    assert got.status == "done"
    names = [p["name"] for p in got.data["found"]]
    assert names[0] == "nous_cap_1" and "nous_voice" not in names
    assert got.data["found"][0]["runs"] == {"done": 4}


def test_network_reads_every_program(tmp_path: Path) -> None:
    g = graph_with({"nous_cap_1": "days between two dates", "nous_cap_2": "days of the week", "nous_voice": "speech"})
    g.nodes[("program", "nous_cap_9")] = {"title": "nous_cap_9", "props": {}}  # a slot another program names, no program
    got = Harness(discover, tmp_path, graph=g, history=FakeHistory(RUNS)).call("network", {})
    assert {n["name"] for n in got.data["nodes"]} == {"nous_cap_1", "nous_cap_2", "nous_voice"}
