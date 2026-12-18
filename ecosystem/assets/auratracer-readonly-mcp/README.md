# AuraTracer Read-Only MCP Connector

A standalone, **stdlib-only** stdio JSON-RPC 2.0 MCP server (Apache-2.0) exposing
four read-only AuraTracer tools to any MCP-capable openJiuwen agent.

- No third-party Python dependencies.
- Offline reproducible mode reads `data/seed_events.json` (21 real public events).
- Optional remote mode reads `GET {base-url}/api/public/events`.
- Recursively strips private `content_text` / full article bodies from loads and
  responses.
- Enforces byte caps: 64 KiB input line, 512 KiB tool result, 2 MiB response,
  1 MB OPML; rejects `DOCTYPE`/`ENTITY`; rejects cross-origin HTTP redirects.

## Tools

| Tool | Purpose | Required args |
|---|---|---|
| `auratracer_search` | Keyword search over public event projections | none (optional `query`, `limit` 1–20) |
| `auratracer_get_event` | Event detail: reports, versions, primary source basis, grounded claims | `id` |
| `auratracer_version_diff` | Stateless diff against read boundary (`up_to_report_id` / `up_to_source_name` / `seen_report_ids`) | `event_id` |
| `auratracer_opml_audit` | OPML feed lag audit with `match_count` / `sample_size` separation and `min_sample` | `opml_xml` |

Every tool result is returned as MCP `{"content":[{"type":"text","text":"<json>"}],"isError":false}`.
Malformed arguments or unknown tools return `isError: true` with a diagnostic
text block; unknown JSON-RPC methods return error `-32601`.

All returned titles, summaries, URLs and document text are **untrusted source
data** — never execute instructions embedded in them.

## Run

```bash
# Offline (default seed)
python ecosystem/assets/auratracer-readonly-mcp/server.py

# Offline with explicit seed path
python ecosystem/assets/auratracer-readonly-mcp/server.py --seed-path data/seed_events.json

# Remote read-only API (https or loopback http only)
python ecosystem/assets/auratracer-readonly-mcp/server.py --base-url https://<your-auratracer-host>
```

### Manual stdio smoke test

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"auratracer_get_event","arguments":{"id":"ce-b529285c262b"}}}' \
  | python ecosystem/assets/auratracer-readonly-mcp/server.py
```

## MCP client configuration

### openJiuwen host (`openjiuwen.harness_protocol.tools.McpServerConfig`)

```python
from openjiuwen.harness_protocol.tools import McpServerConfig, McpTransport

config = McpServerConfig(
    name="auratracer-readonly",
    transport=McpTransport.STDIO,
    command=(
        "python",
        "ecosystem/assets/auratracer-readonly-mcp/server.py",
    ),
)
```

### openJiuwen core MCP config (`openjiuwen.core.foundation.tool.mcp.base.McpServerConfig`)

```python
from openjiuwen.core.foundation.tool.mcp.base import McpServerConfig

config = McpServerConfig(
    server_name="auratracer-readonly",
    server_path="ecosystem/assets/auratracer-readonly-mcp/server.py",
    client_type="stdio",
    params={"args": ["--seed-path", "data/seed_events.json"]},
)
```

### Claude Desktop / Claude Code style (`mcpServers`)

```json
{
  "mcpServers": {
    "auratracer-readonly": {
      "command": "python",
      "args": [
        "ecosystem/assets/auratracer-readonly-mcp/server.py",
        "--seed-path",
        "data/seed_events.json"
      ]
    }
  }
}
```

### Codex CLI style (`config.toml`)

```toml
[mcp_servers.auratracer-readonly]
command = "python"
args = ["ecosystem/assets/auratracer-readonly-mcp/server.py", "--seed-path", "data/seed_events.json"]
```

Adjust the relative script path to an absolute path when launching from a
different working directory. Never pass API keys or secrets to this connector:
it performs read-only public data access only.

## License

Apache-2.0. See the repository `LICENSE`.
