"""nous_app: the public page of Nous at nous.glyphh.app, an interface to Nous, not Nous.

    observe    {}  what the page draws, all of it read from the runtime: the network (nous_discover.network), the
               loop's state (nous_loop.status), the evaluations by pathway (nous_evaluate.summary), the latest runs
               (ctx.history), the objectives, requirements and constructions (the graph). One snapshot serves every
               visitor: it is read again at most every FRESH seconds, by one run at a time (a lease in this program's
               database); while it is being read, everyone else gets the last one, marked with its age.
               Each fresh read is also published as `snapshot` state, which the page reads first with no run at all.
    refresh    {}  observe on a schedule (every two minutes), so the published snapshot is never older than that.
    say        {text, history?}  a visitor's words to Nous (nous_interact.respond).
    speak      {text}  a reply read aloud (nous_voice.speak).
    challenge  {text, expected?}  a problem for the loop (nous_interact.challenge).

A visitor nobody signed in may call these and nothing else, at rrotor's per-address limit; their runs carry no
person. The page follows the Nous programs' events (app.streams) and draws only what they say happened."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from rrotor import Ctx, Result
from rrotor.errors import CallError, GraphError, HistoryError

FRESH = 120  # seconds a snapshot is served before it is read again (a read is four runs: the CPU is shared and small)
SNAPSHOT = "snapshot"  # the published state the page reads first: `GET state/snapshot`, served from memory, no run
STATE_MAX = 900_000  # bytes, under rrotor's 1 MB for a state with room for its wrapper
LEASE = 120  # seconds one run may hold the read before another may take it over (a run that died holding it)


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


def _read(ctx: Ctx) -> dict[str, Any]:
    """Everything the page draws, read now."""
    try:
        runs = [
            {k: r.get(k) for k in ("program", "function", "status", "caller", "created_at", "seconds")}
            for r in ctx.history.runs(limit=60)
        ]
    except HistoryError:
        runs = []
    return {
        "network": _called(ctx, "nous_discover", "network"),
        "loop": _called(ctx, "nous_loop", "status"),
        "evaluation": _called(ctx, "nous_evaluate", "summary"),
        "runs": runs,
        "objectives": _nodes(ctx, "nous_objective", 30),
        "requirements": _nodes(ctx, "nous_requirement", 30),
        "constructions": _nodes(ctx, "nous_construction", 30),
    }


def _schema(ctx: Ctx) -> None:
    with ctx.db:
        ctx.db.execute("create table if not exists snapshot (id integer primary key check (id = 1), at real, body text)")
        ctx.db.execute("create table if not exists lease (id integer primary key check (id = 1), holder text, until real)")
        ctx.db.execute("insert or ignore into lease (id, holder, until) values (1, null, 0)")


def _last(ctx: Ctx) -> tuple[float, dict[str, Any]] | None:
    row = ctx.db.execute("select at, body from snapshot where id = 1").fetchone()
    return (float(row[0]), json.loads(row[1])) if row else None


def _take(ctx: Ctx, holder: str, now: float) -> bool:
    """The read for this run alone, unless another run holds it and is still within its lease."""
    with ctx.db:
        taken = ctx.db.execute(
            "update lease set holder = ?, until = ? where id = 1 and until < ?", (holder, now + LEASE, now)
        ).rowcount
    return taken == 1


def _served(body: dict[str, Any], at: float, now: float) -> Result:
    return Result.done({**body, "read_at": at, "age": round(now - at, 1)})


def observe(ctx: Ctx, inputs: dict[str, Any], fresh: float = FRESH) -> Result:
    _schema(ctx)
    now = time.time()
    last = _last(ctx)
    if last and now - last[0] < fresh:
        return _served(last[1], last[0], now)
    holder = uuid.uuid4().hex
    if not _take(ctx, holder, now):
        # another run is reading it: the last snapshot, however old, rather than a second read of everything
        return _served(last[1], last[0], now) if last else Result.done({"warming": True})
    try:
        body = _read(ctx)
        at = time.time()
        with ctx.db:
            ctx.db.execute("insert or replace into snapshot (id, at, body) values (1, ?, ?)", (at, json.dumps(body)))
        published = {**body, "read_at": at}
        if len(json.dumps(published)) < STATE_MAX:  # a state is 1 MB at most: past it the page calls observe instead
            ctx.publish(SNAPSHOT, published, seconds=30)
    finally:
        with ctx.db:
            ctx.db.execute("update lease set holder = null, until = 0 where id = 1 and holder = ?", (holder,))
    return _served(body, at, time.time())


def refresh(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    """The snapshot read again on a schedule and published (`state/snapshot`), so the page reads it with no run."""
    data = dict(observe(ctx, inputs, fresh=30).data or {})
    return Result.done({"read_at": data.get("read_at"), "age": data.get("age")})


def say(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done(ctx.call("nous_interact", "respond", inputs))


def speak(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done(ctx.call("nous_voice", "speak", {"text": inputs["text"]}))


def challenge(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    return Result.done(ctx.call("nous_interact", "challenge", inputs))
