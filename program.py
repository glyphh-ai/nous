"""nous_discover: what Nous can do, read from rrotor itself, never from a list of its own.

    find     {text, limit?, prefix?}   the programs whose words answer the need (the graph's BM25 over the program
             nodes rrotor writes from each active version), each re-ranked by how its runs have ended: a program that
             has answered before ranks above one that has only failed. `prefix` keeps the names that start with it
             (nous_cap_: the capabilities built for the loop).
    network  {since?}                  every program node, the calls between them (from the manifests, and as run),
             and each one's runs by status: what the public page draws. Nothing here is decorative.

Computation only: no model is asked, nothing is written."""

from __future__ import annotations

import datetime as dt
from typing import Any

from rrotor import Ctx, Result

DAY = dt.timedelta(days=1)


def _runs(counts: dict[str, Any], program: str) -> dict[str, int]:
    """A program's runs by status, all functions together."""
    out: dict[str, int] = {}
    for by_status in (counts.get("programs") or {}).get(program, {}).values():
        for status, n in by_status.items():
            out[status] = out.get(status, 0) + int(n)
    return out


def _record(runs: dict[str, int]) -> float:
    """How a program's runs have ended, 0 to 1, with a prior of one done and one failed (a new program is 0.5)."""
    done, failed = runs.get("done", 0), runs.get("failed", 0)
    return (done + 1) / (done + failed + 2)


def _program(node: dict[str, Any], runs: dict[str, int]) -> dict[str, Any]:
    props = node.get("props") or {}
    functions = props.get("functions") or {}
    return {
        "name": node.get("key"),
        "kind": props.get("kind") or "program",
        "description": props.get("description") or node.get("title") or "",
        "version": props.get("version"),
        "functions": {
            name: {"description": (f or {}).get("description") or "", "inputs": (f or {}).get("inputs")}
            for name, f in functions.items()
        }
        if isinstance(functions, dict)
        else {},
        "contract": props.get("contract"),
        "runs": runs,
        "record": round(_record(runs), 3),
    }


def find(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    text, limit, prefix = inputs["text"], int(inputs.get("limit") or 8), inputs.get("prefix") or ""
    hits = ctx.graph.search(text, types=["program"], limit=max(limit * 3, 20))
    counts = ctx.history.counts()
    found = []
    for rank, hit in enumerate(hits):
        if prefix and not str(hit.get("key", "")).startswith(prefix):
            continue
        p = _program(hit, _runs(counts, str(hit.get("key"))))
        # the search's order first, then the record: a program that answers the words and has answered before
        p["score"] = round((1.0 / (1 + rank)) * (0.5 + p["record"]), 4)
        p["passage"] = hit.get("snippet") or hit.get("passage") or ""
        found.append(p)
    found.sort(key=lambda p: p["score"], reverse=True)
    ctx.emit("discover", text=text[:200], found=[p["name"] for p in found[:limit]])
    return Result.done({"text": text, "found": found[:limit], "searched": len(hits)})


def network(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    since = inputs.get("since") or (dt.datetime.now(dt.UTC) - DAY).isoformat()
    total = ctx.history.counts()
    today = ctx.history.counts(since=since)
    nodes, edges = [], []
    for node in ctx.graph.nodes("program", limit=200):
        name = str(node.get("key"))
        if not (node.get("props") or {}).get("version"):
            continue  # only a name another program may call (an empty nous_cap_* slot), not a program
        p = _program(node, _runs(total, name))
        p["runs_recent"] = _runs(today, name)
        nodes.append(p)
        whole = ctx.graph.node("program", name) or {}
        for edge in whole.get("out") or []:
            if edge.get("rel") == "calls" and edge.get("type") == "program":
                edges.append({"from": name, "to": edge.get("key"), "kind": "declared", "props": edge.get("edge")})
    for call in total.get("calls") or []:
        edges.append(
            {
                "from": str(call["from"]).split(".")[0],
                "to": str(call["to"]).split(".")[0],
                "via": call.get("via"),
                "runs": call.get("runs", 0),
                "kind": "ran",
                "functions": [call["from"], call["to"]],
            }
        )
    return Result.done({"at": dt.datetime.now(dt.UTC).isoformat(), "since": since, "nodes": nodes, "edges": edges})
