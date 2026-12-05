# Nous

**How intelligent can we make it together?** An open experiment in computational intelligence, at
**https://nous.glyphh.app**.

Nous is a network of executable programs on rrotor, the Glyphh runtime, built on Computational Hopfield Networks:
it grows by programs that are built, evaluated, approved and then composed, never by retraining a model. It answers
by computation when it can and by a small language model only when it must, and every answer says which.

- [Day Zero architecture](docs/architecture.md): the seven programs, how a capability joins the network, governance
- [Voice](docs/voice.md): Kokoro and Piper compared
- [`programs/`](programs): each folder is one rrotor program; `scripts/deploy.sh` makes the commit rrotor deploys
- [`access/plan.json`](access/plan.json): the grants of call the admin sets

Tests: `python -m pytest programs --import-mode=importlib -o pythonpath=programs` with rrotor's SDK installed.

Reason when necessary. Compute whenever possible. Retain what works.

## Connect over MCP

The MCP endpoint is:

```
https://nous.glyphh.app/mcp
```

It signs you in with your Glyphh account (OAuth through `api.glyphh.ai`), so no key is pasted anywhere.

### Claude (claude.ai, desktop, mobile)

Settings → Connectors → Add custom connector, name it `Nous`, URL `https://nous.glyphh.app/mcp`, then sign in with Glyphh.

### Claude Code

```
claude mcp add --transport http nous https://nous.glyphh.app/mcp
```

Then run `/mcp` in Claude Code and sign in to `nous`.

### Any other MCP client

```json
{ "mcpServers": { "nous": { "type": "http", "url": "https://nous.glyphh.app/mcp" } } }
```

## License

Apache-2.0
