# Nous

Nous is a public rrotor, the Glyphh runtime, at **https://nous.glyphh.app**.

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
