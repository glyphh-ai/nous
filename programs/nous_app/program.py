"""nous_app: the public page of Nous at nous.glyphh.app, an interface to Nous, not Nous.

    observe    {}  what the page draws, all of it read from the runtime: the network (nous_discover.network), the
               loop's state (nous_loop.status), the evaluations by pathway (nous_evaluate.summary), the latest runs
               (ctx.history), the objectives, requirements and constructions (the graph).
    say        {text, history?}  a visitor's words to Nous (nous_interact.respond).
    speak      {text}  a reply read aloud (nous_voice.speak).
    challenge  {text, expected?}  a problem for the loop (nous_interact.challenge).

A visitor nobody signed in may call these and nothing else, at rrotor's per-address limit; their runs carry no
person. The page follows the Nous programs' events (app.streams) and draws only what they say happened."""

from __future__ import annotations

from typing import Any

from rrotor import Ctx, Result
from rrotor.errors import CallError, GraphError, HistoryError


def _called(ctx: Ctx, program: str, function: str, inputs: dict[str, Any] | None = None) -> Any:
    try:
        return ctx.call(program, function, inputs or {})
    except CallError as err:
        return {"error": err.code}


def _nodes(ctx: Ctx, type_: str, limit: int) -> list[dict[str, Any]]:
    try:
        rows = ctx.graph.nodes(type_, limit=limit)
    except GraphError:
        return []
    return [{"key": n.get("key"), "title": n.get("title"), "props": n.get("props") or {}} for n in rows]


def observe(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    try:
        runs = [
            {k: r.get(k) for k in ("program", "function", "status", "caller", "created_at", "seconds")}
            for r in ctx.history.runs(limit=60)
        ]
    except HistoryError:
        runs = []
    return Result.done(
        {
            "network": _called(ctx, "nous_discover", "network"),
            "loop": _called(ctx, "nous_loop", "status"),
            "evaluation": _called(ctx, "nous_evaluate", "summary"),
            "runs": runs,
            "objectives": _nodes(ctx, "nous_objective", 30),
            "requirements": _nodes(ctx, "nous_requirement", 30),
            "constructions": _nodes(ctx, "nous_construction", 30),
        }
    )


def say(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done(ctx.call("nous_interact", "respond", inputs))


def speak(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done(ctx.call("nous_voice", "speak", {"text": inputs["text"]}))


def challenge(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done(ctx.call("nous_interact", "challenge", inputs))
