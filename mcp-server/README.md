# bi-warehouse — Custom MCP Server

The project's own Model Context Protocol server (requirement: *"develop an MCP server"*).
It sits between the Gemini CLI agent and the Supabase warehouse and exposes four tools.

## Tools

| Tool | Purpose |
|---|---|
| `get_schema_overview()` | Returns the star-schema map + business metric definitions (project vocabulary). |
| `list_tables()` | Lists public base tables with approximate row counts. |
| `describe_table(table_name)` | Columns + primary key + foreign keys in one call. |
| `run_sql(query, row_limit=100)` | Executes a **read-only** `SELECT`/`WITH` query and returns rows. |

## Design rationale (talking points for the presentation)

- **Read-only by construction.** `run_sql` refuses anything that isn't a single
  `SELECT`/`WITH` statement, screens for write/DDL keywords, and executes inside a
  `READ ONLY` transaction that is always rolled back. The generic postgres extension
  can mutate data; this server cannot. That safety boundary is the reason to build a
  custom server rather than rely on the extension alone.
- **Business semantics as tools.** `get_schema_overview` hands the agent the same
  metric definitions that live in `GEMINI.md`, so "revenue" and "AOV" mean the same
  thing everywhere.
- **Correct joins by default.** `describe_table` returns declared foreign keys, so the
  agent joins facts to dimensions on real keys instead of guessing column names.

## Run / smoke test

```powershell
pip install -r ../requirements.txt        # fastmcp, psycopg2-binary, python-dotenv
python server.py                          # starts on stdio; Ctrl+C to stop
```

Gemini CLI launches it automatically via the `bi-warehouse` entry in
`../.gemini/settings.json`. After it exists, restart Gemini CLI and run `/mcp` — you
should see `bi-warehouse` with its four tools. Then follow **Phase 3** in
`../docs/playbook.md`.
