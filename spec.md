# Building a capability for Nous (the build specification the construction model is given)

Nous runs on rrotor, a runtime for executable programs. A capability is one rrotor program: a folder with
`glyphh.json` (its manifest) and `program.py` (its functions), run in a sandbox, versioned, reviewed by a human admin
before it ever runs. You are writing one such program. It joins a Computational Hopfield Network: a network of
programs that call each other; the primary loop (`nous_loop`) discovers capabilities by their words and calls them.

## The capability contract (every `nous_cap_*` program)

One function, `solve`, that takes `{"objective": "<text>"}` and answers, deterministically:

```json
{"applicable": true, "answer": "<spoken English, at most four sentences>", "confidence": 0.0, "method": "<how it computed>"}
```

- `applicable` is false (and `answer` empty) when the objective is not one this program computes. Most objectives are
  not: say so fast. Never guess.
- `confidence` is 1.0 only for exact computation; lower when parsing the objective was uncertain.
- The answer is computed, never generated: no model, no network, no randomness, no clock unless the objective asks
  for the time.

## glyphh.json

```json
{
  "name": "nous_cap_N",
  "description": "<one sentence: what it computes, in the words a person would use to ask for it>",
  "python": "3.13",
  "contract": {
    "classifications": ["TRANSFORM"],
    "purpose": "<what it computes, for discovery>",
    "side_effects": "none",
    "idempotent": true
  },
  "functions": {
    "solve": {
      "description": "<the objectives it answers>",
      "writes": false,
      "inputs": {"type": "object", "required": ["objective"], "properties": {"objective": {"type": "string", "maxLength": 2000}}, "additionalProperties": false}
    }
  },
  "limits": {"seconds": 20, "memory_mb": 128}
}
```

Allowed manifest keys: `name`, `description`, `python`, `contract`, `functions`, `limits`. Nothing else: no `hosts`,
`secrets`, `clis`, `graph`, `ada`, `duck`, `data`, `databases`, `schedules`, `calls`, `propose`, `history`. The
classification may be any of TRANSFORM, RESOLVE, VALIDATE, REASON, DECIDE.

## program.py

```python
from __future__ import annotations

import re
from typing import Any

from rrotor import Ctx, Result


def solve(ctx: Ctx, inputs: dict[str, Any]) -> Result:
    text = inputs["objective"]
    m = re.search(r"...", text)
    if not m:
        return Result.done({"applicable": False, "answer": "", "confidence": 0.0, "method": "no match"})
    ...
    return Result.done({"applicable": True, "answer": "...", "confidence": 1.0, "method": "..."})
```

Imports: the Python standard library's pure modules only (`math`, `re`, `statistics`, `fractions`, `decimal`,
`datetime`, `itertools`, `collections`, `functools`, `string`, `unicodedata`, `json`, `typing`, `__future__`,
`dataclasses`, `heapq`, `bisect`, `operator`, `calendar`) and `rrotor`. No `os`, `sys`, `subprocess`, `socket`,
`eval`, `exec`, `open`, `__import__`, `compile`, `getattr` on strings. Keep it under 300 lines.

## What you answer

JSON only:

```json
{"description": "<the manifest's description>",
 "purpose": "<the contract's purpose>",
 "classification": "TRANSFORM",
 "program": "<the whole program.py>",
 "examples": [{"objective": "<an objective it answers>", "expected": "<a substring of the right answer>"},
              {"objective": "<one it must refuse>", "expected": null}],
 "rationale": "<two sentences: why existing capabilities did not suffice and why this generalises beyond the one objective>"}
```

Give at least three examples it answers and one it refuses. They are run against your program before it is proposed.
Build the general capability the requirement points at (a class of objectives), not an answer to one objective.
