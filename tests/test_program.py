from __future__ import annotations

import json
from pathlib import Path

from conftest import load
from rrotor.testing import FakeCli, FakeGraph, FakeProposals, Harness

construct = load("nous_construct")
GOOD = '''from __future__ import annotations

import datetime as dt
import re
from typing import Any

from rrotor import Ctx, Result


def solve(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    found = re.findall(r"\\d{4}-\\d{2}-\\d{2}", inputs["objective"])
    if len(found) != 2 or "days" not in inputs["objective"].lower():
        return Result.done({"applicable": False, "answer": "", "confidence": 0.0, "method": "no match"})
    a, b = (dt.date.fromisoformat(d) for d in found)
    return Result.done({"applicable": True, "answer": f"{abs((b - a).days)} days.", "confidence": 1.0, "method": "date arithmetic"})
'''
ANSWER = {
    "description": "Days between two ISO dates",
    "purpose": "Count the days between two dates",
    "classification": "TRANSFORM",
    "program": GOOD,
    "examples": [
        {"objective": "How many days between 2024-02-10 and 2025-03-01?", "expected": "385"},
        {"objective": "days from 2025-01-01 to 2025-01-31", "expected": "30"},
        {"objective": "Days between 2020-02-28 and 2020-03-01", "expected": "2"},
        {"objective": "What is the capital of France?", "expected": None},
    ],
    "rationale": "No capability does date arithmetic. It generalises to any two dates.",
}


def h(tmp_path: Path, answer: dict) -> Harness:
    out = json.dumps({"result": json.dumps(answer), "usage": {"input_tokens": 5000, "output_tokens": 900}})
    return Harness(
        construct,
        tmp_path,
        database=tmp_path / "db.sqlite3",
        graph=FakeGraph("write"),
        clis={"claude": FakeCli(out, allow=["-p *"])},
        calls={"nous_discover.find": {"found": []}},
        proposals=FakeProposals(),
    )


def test_requirement_is_counted_when_it_comes_again(tmp_path: Path) -> None:
    x = h(tmp_path, ANSWER)
    x.call("requirement", {"text": "Compute the days between two dates"})
    got = x.call("requirement", {"text": "compute the days between two dates"})
    assert got.data["asked"] == 2


def test_build_tests_in_isolation_and_proposes(tmp_path: Path) -> None:
    x = h(tmp_path, ANSWER)
    x.call("requirement", {"text": "Compute the days between two dates"})
    got = x.call("build", {})
    assert got.data["state"] == "proposed", got.data
    program, files, note = x.proposals.proposed[0]
    assert program == "nous_cap_1" and json.loads(files["glyphh.json"])["name"] == "nous_cap_1"
    assert all(r["passed"] for r in got.data["report"])


def test_an_empty_slot_node_is_free(tmp_path: Path) -> None:
    x = h(tmp_path, ANSWER)
    for n in range(1, 17):  # every slot nous_loop names as a call, none of them a program yet
        x.graph.nodes[("program", f"nous_cap_{n}")] = {"key": f"nous_cap_{n}", "title": f"nous_cap_{n}", "props": {}}
    x.call("requirement", {"text": "Compute the days between two dates"})
    assert x.call("build", {}).data["state"] == "proposed"


def test_reaching_out_is_refused_before_anything_runs(tmp_path: Path) -> None:
    bad = dict(ANSWER, program=GOOD.replace("import re", "import re\nimport socket"))
    x = h(tmp_path, bad)
    x.call("requirement", {"text": "Compute the days between two dates"})
    got = x.call("build", {})
    assert got.data["state"] == "refused" and "imports socket" in got.data["problems"]
    assert x.proposals.proposed == []
