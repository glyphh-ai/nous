"""nous_loop: Nous's primary loop, a program within the network, not an orchestrator above it.

    tick    one bounded pass, run by its schedule (every twenty minutes) and when a challenge is taken
            (nous_interact.challenge completed), never by a browser:
            1. its state: what it did before (its database), which outlives restarts;
            2. the open objectives (`nous_objective` nodes), the oldest first, OBJECTIVES_A_TICK at most;
            3. for each: discover (nous_discover.find) the capabilities built for the loop (nous_cap_*) that answer its
               words, and call the ones it may call (its manifest's `calls`) until one is applicable: the composed,
               deterministic pathway;
            4. only when none answers: the generative pathway (nous_interact.attempt), which also names the
               computational requirement the objective exposed;
            5. evaluate (nous_evaluate.score), write the outcome on the objective's node, and keep the requirement
               (nous_construct.requirement) when generation was needed;
            6. when there was no objective: build one requirement asked at least twice (nous_construct.build, its own
               daily budget), else wait: an idle tick reads its state and ends, no inference.
    status  {}  its state and its last ticks, for the page.

Bounded by rrotor, outside its reach: each tick a run (its seconds and memory), the chain of calls (depth, runs and
seconds), the schedule (paused by the admin alone), the access plan (a slot it may call is granted by the admin)."""

from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path
from typing import Any

from rrotor import Ctx, Result
from rrotor.errors import CallError

OBJECTIVES_A_TICK = 3
MAX_ATTEMPTS = 2
BUILD_AFTER = 2  # a requirement asked this many times is built


def _callable(ctx: Ctx) -> set[str]:
    """The capabilities this version may call: its own manifest's calls of `solve`."""
    manifest = json.loads((Path(ctx.home) / "glyphh.json").read_text())
    calls = manifest["functions"]["tick"].get("calls") or []
    return {c.split(".")[0] for c in calls if c.endswith(".solve")}


def _db(ctx: Ctx) -> None:
    with ctx.db:
        ctx.db.execute(
            "create table if not exists ticks (id integer primary key, at text, caller text, objectives integer,"
            " solved integer, generative integer, built text, ms integer, note text)"
        )


def _composed(ctx: Ctx, text: str, allowed: set[str], steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    try:
        found = ctx.call("nous_discover", "find", {"text": text, "limit": 6, "prefix": "nous_cap_"}).get("found", [])
    except CallError:
        found = []
    steps.append({"step": "discover", "found": [p["name"] for p in found]})
    for cap in found:
        name = cap["name"]
        if name not in allowed:
            steps.append({"step": "skip", "program": name, "why": "not in this version's calls"})
            continue
        try:
            got = ctx.call(name, "solve", {"objective": text})
        except CallError as err:
            steps.append({"step": "call", "program": name, "failed": err.code})
            continue
        steps.append({"step": "call", "program": name, "applicable": bool(got.get("applicable"))})
        if got.get("applicable") and float(got.get("confidence") or 0) >= 0.6 and got.get("answer"):
            return {"answer": str(got["answer"]), "program": name, "method": got.get("method")}
    return None


def tick(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    started = time.monotonic()
    _db(ctx)
    allowed = _callable(ctx)
    open_ = sorted(
        ctx.graph.nodes("nous_objective", where={"status": "open"}, limit=50),
        key=lambda n: (n.get("props") or {}).get("created_at") or "",
    )[:OBJECTIVES_A_TICK]
    ctx.emit("loop", phase="tick", objectives=len(open_), caller=ctx.caller)
    solved = generative = 0
    outcomes = []
    for node in open_:
        props, text, key = node.get("props") or {}, node.get("text") or node.get("title") or "", node["key"]
        steps: list[dict[str, Any]] = []
        ctx.emit("loop", phase="objective", key=key, title=(node.get("title") or "")[:120])
        hit = _composed(ctx, text, allowed, steps)
        tokens: dict[str, int] = {}
        requirement, failure = None, None
        if hit:
            pathway, answer, programs = "composed", hit["answer"], [hit["program"]]
        else:
            try:
                got = ctx.call("nous_interact", "attempt", {"objective": text, "tried": [s.get("program", "") for s in steps if s.get("program")]})
            except CallError as err:
                got = {"answer": "", "error": err.code}
            answer, tokens, requirement = str(got.get("answer") or ""), got.get("tokens") or {}, got.get("requirement")
            pathway = "generative" if answer else "none"
            if not answer:
                failure = got.get("error") or ("the daily budget of model calls is spent" if got.get("budget") else "no answer came back")
            programs = ["nous_interact"]
            generative += 1
            steps.append({"step": "infer", "program": "nous_interact.attempt", "computable": got.get("computable")})
        try:
            evaluation = ctx.call(
                "nous_evaluate",
                "score",
                {
                    "objective": text,
                    "answer": answer or "(none)",
                    "pathway": pathway,
                    "expected": props.get("expected"),
                    "programs": programs,
                    "inference_tokens": sum(tokens.values()),
                    "source": "objective",
                },
            )
        except CallError as err:
            evaluation = {"passed": False, "error": err.code}
        attempts = int(props.get("attempts") or 0) + 1
        passed = bool(evaluation.get("passed"))
        status = "solved" if passed else ("open" if attempts < MAX_ATTEMPTS and pathway == "none" else "unresolved")
        solved += passed
        ctx.graph.upsert(
            nodes=[
                {
                    "type": "nous_objective",
                    "key": key,
                    "props": {
                        **props,
                        "status": status,
                        "attempts": attempts,
                        "answer": answer[:2000],
                        "pathway": pathway,
                        "programs": programs,
                        "evaluation": evaluation,
                        "inference_tokens": sum(tokens.values()),
                        "steps": steps[-12:],
                        "failure": str(failure)[:300] if failure else None,
                        "answered_at": dt.datetime.now(dt.UTC).isoformat(),
                    },
                }
            ]
        )
        if requirement:
            try:
                ctx.call("nous_construct", "requirement", {"text": requirement, "objective": text[:1000], "source": "loop"})
            except CallError:
                pass
        ctx.emit("loop", phase="outcome", key=key, pathway=pathway, status=status, programs=programs, passed=passed)
        outcomes.append({"objective": key, "status": status, "pathway": pathway, "programs": programs})

    built = None
    if not open_:
        try:
            waiting = ctx.call("nous_construct", "pending", {})
        except CallError:
            waiting = {}
        ready = [r for r in waiting.get("requirements") or [] if r["asked"] >= BUILD_AFTER]
        if ready and waiting.get("built_today", 0) < waiting.get("builds_a_day", 0):
            ctx.emit("loop", phase="construct", requirement=ready[0]["key"])
            try:
                built = ctx.call("nous_construct", "build", {"requirement": ready[0]["key"]}).get("state")
            except CallError as err:
                built = err.code
        else:
            ctx.emit("loop", phase="idle")
    ms = int((time.monotonic() - started) * 1000)
    with ctx.db:
        ctx.db.execute(
            "insert into ticks (at, caller, objectives, solved, generative, built, ms, note) values (?, ?, ?, ?, ?, ?, ?, ?)",
            (dt.datetime.now(dt.UTC).isoformat(), ctx.caller, len(open_), solved, generative, built, ms, None),
        )
        ctx.db.execute("delete from ticks where id not in (select id from ticks order by id desc limit 5000)")
    return Result.done({"objectives": outcomes, "built": built, "ms": ms, "callable": sorted(allowed)})


def status(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    _db(ctx)
    rows = ctx.db.execute(
        "select at, caller, objectives, solved, generative, built, ms from ticks order by id desc limit 20"
    ).fetchall()
    totals = ctx.db.execute(
        "select count(*), coalesce(sum(objectives),0), coalesce(sum(solved),0), coalesce(sum(generative),0) from ticks"
    ).fetchone()
    return Result.done(
        {
            "ticks": [
                {"at": r[0], "caller": r[1], "objectives": r[2], "solved": r[3], "generative": r[4], "built": r[5], "ms": r[6]}
                for r in rows
            ],
            "totals": {"ticks": totals[0], "objectives": totals[1], "solved": totals[2], "generative": totals[3]},
            "callable": sorted(_callable(ctx)),
        }
    )
