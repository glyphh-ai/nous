"""Shared by every program's tests: load a program.py by its folder, and seed a fake graph with program nodes as
rrotor writes them from each active version."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from rrotor.testing import FakeGraph

HERE = Path(__file__).resolve().parent


def load(program: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{program}_program", HERE / program / "program.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def program_node(name: str, description: str, kind: str = "program", **props: Any) -> dict[str, Any]:
    return {
        "title": name,
        "text": description,
        "props": {"kind": kind, "description": description, "version": 1, "functions": {"solve": {"description": description}}, **props},
    }


def graph_with(programs: dict[str, str], access: str = "read") -> FakeGraph:
    g = FakeGraph(access)
    for name, description in programs.items():
        g.nodes[("program", name)] = program_node(name, description)
    return g
