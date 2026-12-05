from __future__ import annotations

from pathlib import Path

from conftest import load
from rrotor.testing import Harness

evaluate = load("nous_evaluate")


def h(tmp_path: Path) -> Harness:
    return Harness(evaluate, tmp_path, database=tmp_path / "db.sqlite3")


def test_expected_number_matches(tmp_path: Path) -> None:
    got = h(tmp_path).call("score", {"objective": "6*7", "answer": "That is 42.", "pathway": "deterministic", "expected": "42"})
    assert got.data["passed"] and got.data["checks"]["expected"] is True


def test_wrong_answer_and_unsupported_claim_fail(tmp_path: Path) -> None:
    e = h(tmp_path)
    assert not e.call("score", {"objective": "6*7", "answer": "41", "pathway": "generative", "expected": 42}).data["passed"]
    got = e.call("score", {"objective": "hi", "answer": "I feel happy to see you.", "pathway": "generative"})
    assert got.data["checks"]["honest"] is False and not got.data["passed"]
    summary = e.call("summary", {}).data
    assert summary["pathways"]["generative"]["count"] == 2
