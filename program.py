"""nous_interact: what a visitor says, answered by the cheapest pathway that can.

    respond    {text, history?, attachments?}  1. computation: the network's own state (what Nous is, what it can do,
               what ran), arithmetic, the time; 2. discovery (nous_discover.find) names the capabilities that touch the
               words; 3. only then the generative pathway: Claude Haiku through the built-in `claude` CLI, on rrotor's
               key at the egress proxy (metered there), given the instruction and the network's actual state, inside a
               daily budget of calls this program keeps. Every reply is checked by nous_evaluate. What the visitor said
               is kept in this program's own database for 30 days (never the graph, never public), then dropped. What
               they attached (images, PDFs, text files) only the model can read, so it answers: the files go to it on
               stdin as content blocks and are never kept.
    challenge  {text, expected?}  a problem taken as an objective: a `nous_objective` node, open, for nous_loop (which
               runs when this completes).
    attempt    {objective, tried?}  the generative pathway for an objective no capability answered: an attempt, and
               the computational requirement it exposes (what a program would need to do to answer it next time).

Each step is an event on this program's stream (ctx.emit), which the public page draws as it happens."""

from __future__ import annotations

import ast
import datetime as dt
import hashlib
import json
import math
import operator
import re
import time
from pathlib import Path
from typing import Any

from rrotor import Ctx, Result
from rrotor.errors import CallError

MODEL = "claude-haiku-5-5"  # the lowest-cost suitable Haiku; set apart from the construction model (nous_construct)
DAILY_CALLS = 400  # generative calls a day, all visitors together; rrotor's own token budgets bind as well
KEEP_DAYS = 30  # what visitors said, kept this long and no longer
INSTRUCTION = (Path(__file__).parent / "instruction.md").read_text()

GREETING = re.compile(r"^\s*(hi|hello|hey|yo|hiya|greetings|good (morning|afternoon|evening))\b[\s!.,?]*$", re.I)
WHO = re.compile(r"\b(who|what)\s+(are|r)\s+(you|u|nous)\b|\bwhat is nous\b|\bintroduce yourself\b", re.I)
CAN = re.compile(r"\bwhat (can|do) you (do|know)\b|\b(your|what) (capabilities|programs|skills|abilities)\b|\bcapabilit", re.I)
COUNT = re.compile(r"\bhow many\b.*\b(programs?|runs?|calls?|capabilit\w*|executions?)\b", re.I)
TIME = re.compile(r"\bwhat(?:'s| is)? (?:the )?(time|date|day)\b|\bwhat day is it\b", re.I)
MATH = re.compile(r"^\s*(?:what(?:'s| is)\s+|calculate\s+|compute\s+)?([-+*/().\d\s^%x×÷]+)\??\s*$", re.I)
IMAGES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
ATTACHED_MAX = 900_000  # characters of base64 and text over all attachments: the CLI's stdin holds 1 MB
UNSAFE = re.compile(r"\b(api[_ ]?key|secret|password|token|credential)s?\b", re.I)

OPS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _arith(expr: str) -> float | None:
    """A plain arithmetic expression, evaluated by its syntax tree (numbers and + - * / % ^ only), or None."""
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/").replace("x", "*")
    if not re.search(r"\d\s*[-+*/%]", expr):
        return None
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError("too large")
            return OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
            return OPS[type(node.op)](ev(node.operand))
        raise ValueError("not arithmetic")

    try:
        value = ev(tree)
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _say_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.6g}"


def _db(ctx: Ctx) -> None:
    with ctx.db:
        ctx.db.execute(
            "create table if not exists turns (id integer primary key, at text, visitor text, said text, reply text,"
            " pathway text, tokens integer)"
        )
        ctx.db.execute("create table if not exists budget (day text primary key, calls integer)")
        cutoff = (dt.datetime.now(dt.UTC) - dt.timedelta(days=KEEP_DAYS)).isoformat()
        ctx.db.execute("delete from turns where at < ?", (cutoff,))


def _spend(ctx: Ctx) -> bool:
    """One generative call taken from today's budget; False once it is spent."""
    day = ctx.today()
    with ctx.db:
        row = ctx.db.execute("select calls from budget where day = ?", (day,)).fetchone()
        if row and row[0] >= DAILY_CALLS:
            return False
        ctx.db.execute(
            "insert into budget (day, calls) values (?, 1) on conflict(day) do update set calls = calls + 1", (day,)
        )
    return True


def _network(ctx: Ctx) -> dict[str, Any]:
    try:
        return ctx.call("nous_discover", "network", {})
    except CallError:
        return {"nodes": [], "edges": []}


def _facts(net: dict[str, Any]) -> dict[str, Any]:
    nodes = net.get("nodes") or []
    programs = [n for n in nodes if n.get("kind") != "cli"]
    nous = [n for n in programs if str(n.get("name", "")).startswith("nous_")]
    runs = sum(sum((n.get("runs") or {}).values()) for n in nodes)
    recent = sum(sum((n.get("runs_recent") or {}).values()) for n in nodes)
    calls = sum(e.get("runs", 0) for e in net.get("edges") or [] if e.get("kind") == "ran")
    return {
        "programs": len(programs),
        "agents": len(nodes) - len(programs),
        "nous_programs": [n["name"] for n in nous],
        "other_programs": [n["name"] for n in programs if n not in nous],
        "runs": runs,
        "runs_today": recent,
        "calls": calls,
        "capabilities": [
            {"name": n["name"], "description": (n.get("description") or "")[:160]} for n in programs[:40]
        ],
    }


def _deterministic(text: str, ctx: Ctx, steps: list[dict[str, Any]]) -> tuple[str, list[str]] | None:
    """An answer computed from the system's own state, or None when computation cannot answer."""
    m = MATH.match(text)
    if m:
        value = _arith(m.group(1))
        if value is not None:
            steps.append({"step": "compute", "how": "arithmetic by syntax tree"})
            return f"That is {_say_number(value)}. Computed, not generated.", []
    if TIME.search(text):
        now = dt.datetime.now(dt.UTC)
        steps.append({"step": "compute", "how": "the runtime clock"})
        return f"It is {now:%A, %B} {now.day}, {now:%H:%M} UTC, by this runtime's clock.", []
    if not (GREETING.match(text) or WHO.search(text) or CAN.search(text) or COUNT.search(text)):
        return None
    net = _network(ctx)
    f = _facts(net)
    steps.append({"step": "read", "how": "the network's state", "program": "nous_discover.network"})
    if COUNT.search(text):
        return (
            f"Right now the network holds {f['programs']} programs and {f['agents']} agent tools. "
            f"They have run {f['runs']:,} times, {f['runs_today']:,} in the last day, "
            f"with {f['calls']:,} calls from one program to another.",
            ["nous_discover"],
        )
    if CAN.search(text):
        names = ", ".join(n.replace("_", " ") for n in f["nous_programs"]) or "no programs yet"
        extra = f" Beside them run {len(f['other_programs'])} more." if f["other_programs"] else ""
        return (
            f"I can do what my programs can, and no more: {names}.{extra} "
            "When none of them answers, I use a small language model, and the gap becomes a requirement for a new program.",
            ["nous_discover"],
        )
    if WHO.search(text):
        return (
            f"I am Nous, an open experiment in computational intelligence: a network of {f['programs']} executable "
            "programs on rrotor that can grow. Every answer says how it was made, by computation or by generation.",
            ["nous_discover"],
        )
    return (
        f"Hello. I am Nous: {f['programs']} programs, {f['runs_today']:,} runs in the last day. Ask me something, or give me a problem.",
        ["nous_discover"],
    )


def _usage(out: dict[str, Any]) -> dict[str, int]:
    usage = out.get("usage") or {}
    return {
        "input": int(usage.get("input_tokens") or 0)
        + int(usage.get("cache_read_input_tokens") or 0)
        + int(usage.get("cache_creation_input_tokens") or 0),
        "output": int(usage.get("output_tokens") or 0),
    }


def _haiku(ctx: Ctx, prompt: str) -> tuple[str, dict[str, int]]:
    got = ctx.cli("claude", ["-p", prompt, "--model", MODEL, "--output-format", "json", "--max-turns", "1"])
    if not got.ok:
        raise RuntimeError((got.stderr or got.stdout or "the model did not answer")[-400:])
    try:
        out = json.loads(got.stdout)
    except json.JSONDecodeError:
        return got.stdout.strip()[:2000], {}
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result") or "the model answered with an error")[:400])
    return str(out.get("result") or "").strip(), _usage(out)


def _blocks(attachments: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    """What the visitor attached, as the model reads it: images and PDFs as content blocks, text files inlined."""
    if sum(len(a.get("data") or "") + len(a.get("text") or "") for a in attachments) > ATTACHED_MAX:
        raise ValueError("Those attachments are too large together: keep them under about 650 KB.")
    blocks: list[dict[str, Any]] = []
    inlined: list[str] = []
    for a in attachments:
        kind, name = str(a.get("type") or ""), str(a.get("name") or "file")
        if a.get("text") is not None:
            inlined.append(f"--- {name} ---\n{a['text']}")
        elif kind in IMAGES and a.get("data"):
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": kind, "data": a["data"]}})
        elif kind == "application/pdf" and a.get("data"):
            blocks.append({"type": "document", "source": {"type": "base64", "media_type": kind, "data": a["data"]}})
        else:
            raise ValueError(f"I read images, PDFs and text files, and {name} is none of those.")
    return blocks, "\n\n".join(inlined)


def _haiku_reads(ctx: Ctx, prompt: str, blocks: list[dict[str, Any]]) -> tuple[str, dict[str, int]]:
    """The model given what was attached: one user message on stdin (stream-json); its answer is the `result` event,
    or the text of its last message when only the head of a long output came back (64 KB)."""
    message = {"type": "user", "message": {"role": "user", "content": [*blocks, {"type": "text", "text": prompt}]}}
    args = ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
    got = ctx.cli("claude", [*args, "--model", MODEL, "--max-turns", "1"], stdin=json.dumps(message))
    if not got.ok:
        raise RuntimeError((got.stderr or got.stdout or "the model did not answer")[-400:])
    said = ""
    for line in got.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            if event.get("is_error"):
                raise RuntimeError(str(event.get("result") or "the model answered with an error")[:400])
            return str(event.get("result") or said).strip(), _usage(event)
        if event.get("type") == "assistant":
            content = (event.get("message") or {}).get("content") or []
            said = "".join(c.get("text", "") for c in content if c.get("type") == "text") or said
    if said:
        return said.strip(), {}
    raise RuntimeError("the model's answer did not come back")


def _prompt(
    facts: dict[str, Any], found: list[dict[str, Any]], history: list[dict[str, Any]], text: str, attached: str = ""
) -> str:
    state = {
        "programs": facts["programs"],
        "runs_total": facts["runs"],
        "runs_last_day": facts["runs_today"],
        "program_to_program_calls": facts["calls"],
        "capabilities": facts["capabilities"],
        "discovered_for_this_message": [
            {"name": p["name"], "description": p["description"][:200], "record": p["record"]} for p in found[:5]
        ],
        "note": "None of the discovered capabilities answered this message directly, which is why you were invoked.",
    }
    said = "\n".join(f"{t.get('who', 'visitor')}: {str(t.get('text', ''))[:600]}" for t in history[-6:])
    if attached:  # text files the visitor attached, read whole: with them the prompt goes on stdin, not as an argument
        head = (
            f"{INSTRUCTION}\n\nThe network's actual state (JSON):\n{json.dumps(state)[:4000]}\n\n"
            f"Conversation so far:\n{said or '(none)'}\n\n"
        )[:7000]
        return f"{head}The visitor attached these files:\n{attached}\n\nVisitor: {text}\n\nNous:"
    return (
        f"{INSTRUCTION}\n\nThe network's actual state (JSON):\n{json.dumps(state)[:4000]}\n\n"
        f"Conversation so far:\n{said or '(none)'}\n\nVisitor: {text}\n\nNous:"
    )[:7800]


def _read_attached(
    ctx: Ctx, text: str, history: list[dict[str, Any]], attachments: list[dict[str, Any]], steps: list[dict[str, Any]]
) -> tuple[str, str, dict[str, int]]:
    """What the visitor attached only the model can read: the generative pathway, inside the same daily budget.
    Its reply, its pathway and the tokens it took."""
    try:
        blocks, inlined = _blocks(attachments)
    except ValueError as err:
        steps.append({"step": "attachments", "why": str(err)})
        return str(err), "none", {}
    steps.append({"step": "attachments", "how": f"{len(attachments)} read by the model, never kept"})
    if not _spend(ctx):
        steps.append({"step": "budget", "how": f"{DAILY_CALLS} generative calls a day"})
        return "Today's budget for generative answers is spent, so I cannot read what you attached until tomorrow.", "none", {}
    ctx.emit("interaction", phase="inference", model=MODEL)
    steps.append({"step": "infer", "model": MODEL})
    try:
        reply, tokens = _haiku_reads(ctx, _prompt(_facts(_network(ctx)), [], history, text, inlined), blocks)
    except Exception as err:  # noqa: BLE001 - any failure of the model is said, never hidden
        steps.append({"step": "failed", "why": str(err)[:300]})
        return "My generative pathway did not answer just now, so I have no answer I can stand behind.", "none", {}
    return reply, "generative", tokens


def respond(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    started = time.monotonic()
    text = re.sub(r"\s+", " ", inputs["text"]).strip()
    history = inputs.get("history") or []
    attachments = inputs.get("attachments") or []
    visitor = hashlib.sha256(json.dumps(history[:1]).encode()).hexdigest()[:12]  # a conversation, not a person
    _db(ctx)
    steps: list[dict[str, Any]] = [{"step": "received", "chars": len(text), "attached": len(attachments)}]
    ctx.emit("interaction", phase="received", chars=len(text), attached=len(attachments))
    tokens: dict[str, int] = {}
    programs: list[str] = []
    pathway = "deterministic"

    if UNSAFE.search(text):
        reply = "I don't discuss credentials or administration here. Ask me about the network, or give me a problem."
        steps.append({"step": "guard", "how": "a pattern, not a model"})
    else:
        got = None if attachments else _deterministic(text, ctx, steps)
        if got:
            reply, programs = got
        elif attachments:
            reply, pathway, tokens = _read_attached(ctx, text, history, attachments, steps)
            programs += ["claude"] if pathway == "generative" else []
        else:
            try:
                found = ctx.call("nous_discover", "find", {"text": text, "limit": 5}).get("found", [])
            except CallError:
                found = []
            steps.append({"step": "discover", "program": "nous_discover.find", "found": [p["name"] for p in found]})
            programs.append("nous_discover")
            ctx.emit("interaction", phase="discovered", found=[p["name"] for p in found])
            if not _spend(ctx):
                pathway = "none"
                reply = "Today's budget for generative answers is spent. I can still compute: ask what I can do, or how many programs ran."
                steps.append({"step": "budget", "how": f"{DAILY_CALLS} generative calls a day"})
            else:
                pathway = "generative"
                ctx.emit("interaction", phase="inference", model=MODEL)
                steps.append({"step": "infer", "model": MODEL})
                try:
                    reply, tokens = _haiku(ctx, _prompt(_facts(_network(ctx)), found, history, text))
                except Exception as err:  # noqa: BLE001 - any failure of the model is said, never hidden
                    pathway = "none"
                    reply = "My generative pathway did not answer just now, so I have no answer I can stand behind."
                    steps.append({"step": "failed", "why": str(err)[:300]})
                programs.append("claude")

    try:
        evaluation = ctx.call(
            "nous_evaluate",
            "score",
            {
                "objective": text,
                "answer": reply,
                "pathway": pathway,
                "programs": programs,
                "inference_tokens": sum(tokens.values()),
                "source": "interaction",
            },
        )
        programs.append("nous_evaluate")
    except CallError as err:
        evaluation = {"passed": None, "error": err.code}
    ms = int((time.monotonic() - started) * 1000)
    with ctx.db:
        ctx.db.execute(
            "insert into turns (at, visitor, said, reply, pathway, tokens) values (?, ?, ?, ?, ?, ?)",
            (dt.datetime.now(dt.UTC).isoformat(), visitor, text, reply, pathway, sum(tokens.values())),
        )
    ctx.emit("interaction", phase="answered", pathway=pathway, programs=programs, tokens=tokens, ms=ms)
    return Result.done(
        {
            "reply": reply,
            "pathway": pathway,
            "steps": steps,
            "programs": programs,
            "inference": {"model": MODEL if pathway == "generative" else None, "tokens": tokens},
            "evaluation": evaluation,
            "ms": ms,
        }
    )


def challenge(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    text = re.sub(r"\s+", " ", inputs["text"]).strip()
    if UNSAFE.search(text):
        return Result.failed("guard", "A challenge may not ask about credentials or administration.")
    now = dt.datetime.now(dt.UTC)
    key = now.strftime("%Y%m%d%H%M%S") + "-" + hashlib.sha256(text.encode()).hexdigest()[:8]
    ctx.graph.upsert(
        nodes=[
            {
                "type": "nous_objective",
                "key": key,
                "title": text[:120],
                "text": text,
                "props": {
                    "status": "open",
                    "source": "public",
                    "created_at": now.isoformat(),
                    "expected": inputs.get("expected"),
                    "attempts": 0,
                },
            }
        ]
    )
    ctx.emit("objective", phase="opened", key=key, title=text[:120])
    return Result.done({"objective": key, "status": "open"})


def attempt(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    _db(ctx)
    objective = inputs["objective"]
    if not _spend(ctx):
        return Result.done({"answer": "", "requirement": None, "tokens": {}, "budget": "spent"})
    prompt = (
        f"{INSTRUCTION}\n\nAn objective reached the loop and no existing capability answered it "
        f"(tried: {', '.join(inputs.get('tried') or []) or 'none'}).\n\nObjective: {objective}\n\n"
        "Answer with JSON only, no prose around it: "
        '{"answer": "<your best answer, spoken English, at most four sentences>", '
        '"computable": <true if a deterministic program could answer objectives like this one>, '
        '"requirement": "<one sentence: what that program would take as input and compute, or empty>"}'
    )[:7800]
    ctx.emit("objective", phase="inference", model=MODEL)
    try:
        raw, tokens = _haiku(ctx, prompt)
    except Exception as err:  # noqa: BLE001
        return Result.done({"answer": "", "requirement": None, "tokens": {}, "error": str(err)[:300]})
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        got = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        got = {}
    return Result.done(
        {
            "answer": str(got.get("answer") or raw)[:2000],
            "computable": bool(got.get("computable")),
            "requirement": (str(got.get("requirement") or "").strip() or None),
            "tokens": tokens,
            "model": MODEL,
        }
    )
