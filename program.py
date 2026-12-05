"""nous_construct: new capabilities, built only where none exists, proposed and never approved by Nous.

    requirement  {text, objective?, source?}  an unresolved computational requirement, kept (and counted when it comes
                 again, by its words): a `nous_requirement` node in the graph, so the public sees the unresolved work.
    pending      {}  the requirements waiting to be built, the most asked first.
    build        {requirement?}  the governed construction of one requirement (the oldest most-asked when none is
                 named), at most BUILDS_A_DAY a day:
                 1. discover what exists (nous_discover.find): a capability that already answers it is reused, not built;
                 2. the next free slot, nous_cap_1 .. nous_cap_16 (the names nous_loop may call);
                 3. the construction model (MODEL, more capable than the conversation's, set apart from it) given the
                    build specification (spec.md), the requirement, the capabilities that exist and the objective,
                    answers one program and its examples;
                 4. checked here, in isolation: the manifest held to what a capability may say (no hosts, no secrets,
                    no CLIs, no data), the code to the pure standard library (its syntax tree, no names that reach out),
                    then its own examples run against it in a child process with a time limit;
                 5. proposed with ctx.propose: screened by review_guard, held to the admin's rules, waiting for the
                    admin. Nous never approves its own change. Approved, the program is in the catalogue and the loop
                    calls it by its slot.
    proposals    {}  what was built and proposed, and how each stands."""

from __future__ import annotations

import ast
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from rrotor import Ctx, Result
from rrotor.errors import CallError, ProposeError

MODEL = "claude-sonnet-5-5"  # the construction model: configurable, apart from the conversation's Haiku
BUILDS_A_DAY = 3
SLOTS = [f"nous_cap_{n}" for n in range(1, 17)]
SPEC = (Path(__file__).parent / "spec.md").read_text()
ALLOWED_KEYS = {"name", "description", "python", "contract", "functions", "limits"}
ALLOWED_IMPORTS = {
    "__future__", "math", "re", "statistics", "fractions", "decimal", "datetime", "itertools", "collections",
    "functools", "string", "unicodedata", "json", "typing", "dataclasses", "heapq", "bisect", "operator", "calendar",
    "rrotor",
}  # fmt: skip
BANNED_NAMES = {"eval", "exec", "open", "compile", "__import__", "globals", "locals", "vars", "input", "breakpoint"}
CLASSES = {"TRANSFORM", "RESOLVE", "VALIDATE", "REASON", "DECIDE"}
WORDS = re.compile(r"[a-z0-9]+")
RUNNER = """
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("cap", sys.argv[1])
cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
class Ctx:
    def log(self, *a, **k): pass
    def emit(self, *a, **k): pass
out = []
for ex in json.loads(sys.stdin.read()):
    r = cap.solve(Ctx(), {"objective": ex["objective"]})
    out.append({"status": r.status, "data": r.data})
print(json.dumps(out))
"""


def _db(ctx: Ctx) -> None:
    with ctx.db:
        ctx.db.execute(
            "create table if not exists requirements (key text primary key, text text, objective text, source text,"
            " asked integer, first_at text, last_at text, state text)"
        )
        ctx.db.execute(
            "create table if not exists builds (id integer primary key, at text, requirement text, slot text,"
            " state text, request text, detail text)"
        )


def _key(text: str) -> str:
    words = sorted(set(WORDS.findall(text.lower())) - {"a", "an", "the", "of", "to", "and", "or", "for", "in", "that"})
    return hashlib.sha256(" ".join(words[:24]).encode()).hexdigest()[:16]


def requirement(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    _db(ctx)
    text = re.sub(r"\s+", " ", inputs["text"]).strip()
    key, now = _key(text), dt.datetime.now(dt.UTC).isoformat()
    with ctx.db:
        ctx.db.execute(
            "insert into requirements (key, text, objective, source, asked, first_at, last_at, state)"
            " values (?, ?, ?, ?, 1, ?, ?, 'open') on conflict(key) do update set asked = asked + 1, last_at = ?",
            (key, text, inputs.get("objective") or "", inputs.get("source") or "loop", now, now, now),
        )
    asked, state = ctx.db.execute("select asked, state from requirements where key = ?", (key,)).fetchone()
    ctx.graph.upsert(
        nodes=[
            {
                "type": "nous_requirement",
                "key": key,
                "title": text[:120],
                "text": text,
                "props": {"asked": asked, "state": state, "last_at": now},
            }
        ]
    )
    ctx.emit("requirement", key=key, asked=asked, title=text[:120])
    return Result.done({"requirement": key, "asked": asked, "state": state})


def pending(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    _db(ctx)
    rows = ctx.db.execute(
        "select key, text, asked, last_at from requirements where state = 'open' order by asked desc, first_at limit 20"
    ).fetchall()
    built = ctx.db.execute("select count(*) from builds where at >= ?", (ctx.today(),)).fetchone()[0]
    return Result.done(
        {
            "requirements": [{"key": r[0], "text": r[1], "asked": r[2], "last_at": r[3]} for r in rows],
            "built_today": built,
            "builds_a_day": BUILDS_A_DAY,
        }
    )


def _free_slot(ctx: Ctx) -> str | None:
    # a slot node without a version is only a name nous_loop may call, not a program: it is free
    taken = {str(n.get("key")) for n in ctx.graph.nodes("program", limit=200) if (n.get("props") or {}).get("version")}
    taken |= {r[0] for r in ctx.db.execute("select slot from builds where state in ('proposed', 'active')")}
    return next((s for s in SLOTS if s not in taken), None)


def _checked(slot: str, got: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    """The files of the version, made here from what the model answered (it never writes the manifest itself), and
    what is wrong with them."""
    problems: list[str] = []
    code = str(got.get("program") or "")
    klass = str(got.get("classification") or "TRANSFORM").upper()
    if klass not in CLASSES:
        problems.append(f"classification {klass} is not one a capability may have")
    manifest = {
        "name": slot,
        "description": str(got.get("description") or "")[:600],
        "python": "3.13",
        "contract": {
            "classifications": [klass if klass in CLASSES else "TRANSFORM"],
            "purpose": str(got.get("purpose") or got.get("description") or "")[:2000],
            "side_effects": "none",
            "idempotent": True,
        },
        "functions": {
            "solve": {
                "description": str(got.get("description") or "")[:600],
                "writes": False,
                "inputs": {
                    "type": "object",
                    "required": ["objective"],
                    "properties": {"objective": {"type": "string", "maxLength": 2000}},
                    "additionalProperties": False,
                },
            }
        },
        "limits": {"seconds": 20, "memory_mb": 128},
    }
    assert set(manifest) <= ALLOWED_KEYS
    if not manifest["description"]:
        problems.append("no description")
    try:
        tree = ast.parse(code)
    except SyntaxError as err:
        return {}, [f"program.py does not parse: {err}"]
    if not any(isinstance(n, ast.FunctionDef) and n.name == "solve" for n in tree.body):
        problems.append("no solve function")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                if name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"imports {name}")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            problems.append(f"uses {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr != "__name__":
            problems.append(f"reaches {node.attr}")
    if len(code.splitlines()) > 300:
        problems.append("longer than 300 lines")
    return {"glyphh.json": json.dumps(manifest, indent=2) + "\n", "program.py": code}, sorted(set(problems))


def _tried(code: str, examples: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
    """The examples run against the program in a child process, with no network, 20 seconds at most."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "program.py"
        path.write_text(code)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONPATH": os.pathsep.join(sys.path)}
        try:
            done = subprocess.run(  # noqa: S603 - our own interpreter on a file we wrote, checked above
                [sys.executable, "-s", "-c", RUNNER, str(path)],
                input=json.dumps(examples),
                capture_output=True,
                text=True,
                timeout=20,
                env=env,
                cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return False, [{"error": "timed out"}]
    if done.returncode != 0:
        return False, [{"error": done.stderr[-600:]}]
    results = json.loads(done.stdout.strip().splitlines()[-1])
    report, ok = [], True
    for ex, res in zip(examples, results, strict=False):
        data = res.get("data") or {}
        want = ex.get("expected")
        if want is None:
            passed = not data.get("applicable")
        else:
            passed = bool(data.get("applicable")) and str(want).casefold() in str(data.get("answer", "")).casefold()
        ok = ok and passed
        report.append({"objective": ex["objective"][:200], "expected": want, "got": data, "passed": passed})
    answering = [e for e in examples if e.get("expected") is not None]
    return ok and len(answering) >= 3 and len(answering) < len(examples), report


def _construction_model(ctx: Ctx, prompt: str) -> tuple[dict[str, Any], dict[str, int]]:
    got = ctx.cli("claude", ["-p", "--model", MODEL, "--output-format", "json", "--max-turns", "1"], stdin=prompt)
    if not got.ok:
        raise RuntimeError((got.stderr or got.stdout)[-400:])
    out = json.loads(got.stdout)
    usage = out.get("usage") or {}
    tokens = {"input": int(usage.get("input_tokens") or 0), "output": int(usage.get("output_tokens") or 0)}
    m = re.search(r"\{.*\}", str(out.get("result") or ""), re.S)
    return (json.loads(m.group(0)) if m else {}), tokens


def build(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    _db(ctx)
    built = ctx.db.execute("select count(*) from builds where at >= ?", (ctx.today(),)).fetchone()[0]
    if built >= BUILDS_A_DAY:
        return Result.done({"state": "budget", "built_today": built})
    if inputs.get("requirement"):
        row = ctx.db.execute(
            "select key, text, objective from requirements where key = ? and state = 'open'", (inputs["requirement"],)
        ).fetchone()
    else:
        row = ctx.db.execute(
            "select key, text, objective from requirements where state = 'open' order by asked desc, first_at limit 1"
        ).fetchone()
    if row is None:
        return Result.done({"state": "nothing"})
    key, text, objective = row
    now = dt.datetime.now(dt.UTC).isoformat()

    def record(state: str, slot: str | None = None, request: str | None = None, detail: Any = None) -> None:
        with ctx.db:
            ctx.db.execute(
                "insert into builds (at, requirement, slot, state, request, detail) values (?, ?, ?, ?, ?, ?)",
                (now, key, slot, state, request, json.dumps(detail)[:20000]),
            )
            if state in ("proposed", "reused"):
                ctx.db.execute("update requirements set state = ? where key = ?", (state, key))
        ctx.emit("construct", requirement=key, state=state, slot=slot)

    ctx.emit("construct", requirement=key, state="discovering")
    try:
        found = ctx.call("nous_discover", "find", {"text": f"{text} {objective}", "limit": 8}).get("found", [])
    except CallError:
        found = []
    reusable = [p for p in found if str(p["name"]).startswith("nous_cap_") and p["record"] >= 0.6 and p["score"] >= 0.5]
    if reusable:
        record("reused", reusable[0]["name"], detail={"found": [p["name"] for p in found]})
        return Result.done({"state": "reused", "capability": reusable[0]["name"]})
    slot = _free_slot(ctx)
    if slot is None:
        record("no_slot")
        return Result.done({"state": "no_slot"})
    existing = [{"name": p["name"], "description": p["description"][:200]} for p in found]
    prompt = (
        f"{SPEC}\n\n---\n\nThe requirement: {text}\nThe objective that exposed it: {objective or '(none)'}\n"
        f"Capabilities that exist and touch it (none answered it): {json.dumps(existing)}\n"
        f"Your program's name: {slot}\n\nAnswer with the JSON only."
    )
    ctx.emit("construct", requirement=key, state="constructing", slot=slot, model=MODEL)
    try:
        got, tokens = _construction_model(ctx, prompt)
    except Exception as err:  # noqa: BLE001
        record("model_failed", slot, detail=str(err)[:400])
        return Result.done({"state": "model_failed", "why": str(err)[:400]})
    files, problems = _checked(slot, got)
    examples = [e for e in got.get("examples") or [] if isinstance(e, dict) and e.get("objective")][:12]
    if problems:
        record("refused", slot, detail={"problems": problems})
        return Result.done({"state": "refused", "slot": slot, "problems": problems, "tokens": tokens})
    ctx.emit("construct", requirement=key, state="testing", slot=slot, examples=len(examples))
    ok, report = _tried(files["program.py"], examples)
    if not ok:
        record("failed_tests", slot, detail={"report": report})
        return Result.done({"state": "failed_tests", "slot": slot, "report": report, "tokens": tokens})
    files["tests/examples.json"] = json.dumps(examples, indent=2) + "\n"
    note = (
        f"Built by nous_construct for the requirement: {text[:300]}\n"
        f"Why: {str(got.get('rationale') or '')[:600]}\n"
        f"Its {len(examples)} examples passed in isolation. Approving it lets nous_loop call {slot}.solve "
        "(the grant of call is already in the access plan for the slots)."
    )
    try:
        proposed = ctx.propose(slot, files, note=note)
    except ProposeError as err:
        record("propose_refused", slot, detail={"code": err.code, "why": str(err)[:400]})
        return Result.done({"state": "propose_refused", "slot": slot, "code": err.code})
    record("proposed", slot, request=str(proposed.get("request")), detail={"screening": proposed.get("screening")})
    ctx.graph.upsert(
        nodes=[
            {
                "type": "nous_construction",
                "key": f"{slot}-v{proposed.get('version')}",
                "title": f"{slot}: {got.get('description', '')[:100]}",
                "text": note,
                "props": {
                    "slot": slot,
                    "version": proposed.get("version"),
                    "state": proposed.get("state"),
                    "requirement": key,
                    "model": MODEL,
                    "tokens": tokens,
                    "at": now,
                },
            }
        ],
        edges=[
            {
                "from": {"type": "nous_construction", "key": f"{slot}-v{proposed.get('version')}"},
                "rel": "answers",
                "to": {"type": "nous_requirement", "key": key},
            }
        ],
    )
    return Result.done({"state": "proposed", "slot": slot, "proposal": proposed, "report": report, "tokens": tokens})


def proposals(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    _db(ctx)
    rows = ctx.db.execute(
        "select b.at, b.slot, b.state, b.request, r.text from builds b left join requirements r on r.key = b.requirement"
        " order by b.id desc limit 50"
    ).fetchall()
    return Result.done(
        {"builds": [{"at": r[0], "slot": r[1], "state": r[2], "request": r[3], "requirement": r[4]} for r in rows]}
    )
