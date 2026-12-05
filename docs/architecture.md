# Nous, Day Zero

Nous is an implementation of rrotor, not an extension of it: seven programs on the rrotor at `nous.glyphh.app`, no
backend of its own, no agent framework, no memory service. What it knows is rrotor's graph and the programs'
databases; what it can do is the programs in rrotor's catalogue; what governs it is rrotor's.

```mermaid
flowchart LR
  V["visitor"] --> APP["nous_app<br/>(public page)"]
  APP -- say --> INT["nous_interact"]
  APP -- speak --> VOICE["nous_voice<br/>(Kokoro)"]
  APP -- challenge --> INT
  INT -. completed .-> LOOP["nous_loop<br/>(schedule + trigger)"]
  INT --> DISC["nous_discover"]
  INT --> EVAL["nous_evaluate"]
  INT -- only when nothing computes --> HAIKU["claude CLI<br/>Haiku 5.5, metered"]
  LOOP --> DISC
  LOOP --> CAP["nous_cap_1..16<br/>(built, approved)"]
  LOOP -- only when no capability answers --> INT
  LOOP --> EVAL
  LOOP --> CON["nous_construct"]
  CON --> DISC
  CON -- construction model --> SONNET["claude CLI<br/>Sonnet 5.5, metered"]
  CON -- ctx.propose --> ADMIN["the admin<br/>(review_guard screens first)"]
  ADMIN -. approves .-> CAP
```

| Program | Pathway | What it is |
|---|---|---|
| `nous_loop` | compose, decide | The primary loop, a program of the network. Every twenty minutes and when a challenge is taken: open objectives → discover → call capabilities → generate only if none answers → evaluate → record → keep the requirement. Idle: one read, no inference. |
| `nous_interact` | reason, present | Conversation: arithmetic, the clock and the network's own state computed; discovery; Haiku only when nothing computes, inside a daily budget of calls. |
| `nous_voice` | present | Kokoro TTS in Nous's own blended voice ([voice](voice.md)). |
| `nous_discover` | resolve | Capabilities by the graph's search over rrotor's program nodes, re-ranked by their record of runs; the network as rrotor records it. |
| `nous_construct` | compose, act | Requirements kept and counted; a requirement asked twice is built: reuse first, else the construction model writes one program, checked (manifest, imports, names) and run on its own examples in isolation, then proposed. |
| `nous_evaluate` | validate | Deterministic checks of every outcome, kept by pathway. |
| `nous_app` | present | The page. |

## How a capability joins the network

`nous_loop` may call `nous_cap_1` … `nous_cap_16`, each `solve({objective})`, declared in its `calls` and granted in
[the access plan](../access/plan.json). A slot is only a name until a program of that name exists, and a program
exists only once the admin approves it. `nous_construct` proposes into the next free slot; the admin's approval is
the activation. From then the loop discovers it by its words and calls it before it ever asks a model: what was
generative becomes computed (H2), and every call is a run on record.

## What the page shows

Only what the runtime says: the network is rrotor's program nodes and its call counts; a node flashes cyan when that
program emits an event, a pulse travels a curve when an event names the programs a call reached. The slow turn, the
breathing and the dust are ambient and drawn in purple only, and the legend says so.

## Governance, outside Nous's reach

Each tick is a run with its seconds and memory; calls are bounded by rrotor's depth, run and second budgets; a
visitor's calls by the per-address limit; inference by rrotor's token budgets at the proxy and `nous_interact`'s daily
calls; construction by three builds a day; everything new by the admin's approval. Nous holds no key: the model key
is set on the `claude` CLI and used at the egress proxy. Pause is the admin's (`schedule_pause`), as are rollback,
revoke and the rules over proposals.

## Not yet (Phase 2 and 3)

The Day Zero snapshot and the three baselines; scoped keys for external agents; contributor attribution on the page;
Ada models for pathway selection (an opportunity, not built). Results, good and bad, will be published here.
