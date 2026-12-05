from __future__ import annotations

import shutil
from pathlib import Path

from conftest import HERE, load
from rrotor.testing import FakeGraph, Harness

loop = load("nous_loop")


def h(tmp_path: Path, calls: dict, graph: FakeGraph) -> Harness:
    home = tmp_path / "home"
    home.mkdir()
    shutil.copy(HERE / "nous_loop" / "glyphh.json", home / "glyphh.json")
    return Harness(loop, tmp_path, database=tmp_path / "db.sqlite3", graph=graph, home=home, calls=calls)


def objective(g: FakeGraph, key: str, text: str) -> None:
    g.nodes[("nous_objective", key)] = {"title": text, "text": text, "props": {"status": "open", "created_at": key, "attempts": 0}}


def test_a_capability_answers_without_inference(tmp_path: Path) -> None:
    g = FakeGraph("write")
    objective(g, "1", "days between 2024-02-10 and 2025-03-01")
    x = h(
        tmp_path,
        {
            "nous_discover.find": {"found": [{"name": "nous_cap_1"}]},
            "nous_cap_1.solve": {"applicable": True, "answer": "385 days.", "confidence": 1.0},
            "nous_evaluate.score": {"passed": True},
        },
        g,
    )
    got = x.call("tick", {})
    assert got.data["objectives"][0]["pathway"] == "composed"
    assert g.nodes[("nous_objective", "1")]["props"]["status"] == "solved"
    assert not any(c[0] == "nous_interact.attempt" for c in x.call_calls)


def test_generation_when_nothing_computes_and_the_gap_is_kept(tmp_path: Path) -> None:
    g = FakeGraph("write")
    objective(g, "1", "write a haiku about rivers")
    x = h(
        tmp_path,
        {
            "nous_discover.find": {"found": []},
            "nous_interact.attempt": {"answer": "Water cuts the stone.", "requirement": "A syllable counter", "tokens": {"input": 10, "output": 5}},
            "nous_evaluate.score": {"passed": True},
            "nous_construct.requirement": {"requirement": "k", "asked": 1},
        },
        g,
    )
    got = x.call("tick", {})
    assert got.data["objectives"][0]["pathway"] == "generative"
    assert ("nous_construct.requirement", {"text": "A syllable counter", "objective": "write a haiku about rivers", "source": "loop"}) in x.call_calls


def test_idle_waits(tmp_path: Path) -> None:
    x = h(tmp_path, {"nous_construct.pending": {"requirements": [], "built_today": 0, "builds_a_day": 3}}, FakeGraph("write"))
    got = x.call("tick", {})
    assert got.data["objectives"] == [] and got.data["built"] is None
