# Demo Video — Recording Script (~3 minutes)

Goal (per deliverable): show a user asking the agent a question → the agent generates SQL and
fetches data → then a Superset dashboard view. Keep it to **2 agent prompts** so the fresh
Antigravity free quota is more than enough.

## Before recording
1. **New Google account** → open Antigravity (app or `agy` CLI) and sign in with it (fresh free quota).
2. Open a terminal in the project folder and start the agent:
   ```
   cd "C:\Users\Amar\Desktop\Claude Projects\International Burch University\Business Intelligence\bi-final-project"
   agy
   ```
3. Open your **Preset.io dashboards** in a browser tab (Executive Overview ready to show).
4. Start the screen recorder (Windows: **Win + G**, or OBS).

> Safety note: the demo only needs the read-only `bi-warehouse` server. If you want zero risk of a
> live write, temporarily remove the `"postgresql"` block from `~/.gemini/config/mcp_config.json`
> before recording (leave `bi-warehouse`). Either way, the data can be reloaded any time with
> `python etl/etl_process.py` (idempotent).

## Segment 1 — Ask a business question (~60s)
Type this into the agent:
```
Using the bi-warehouse tools, what were the top 5 product categories by revenue in 2018, and what is each category's average review score? Show the SQL you run and give a one-paragraph summary for an executive.
```
Narrate: "I ask in plain English. The agent inspects the schema, writes PostgreSQL, runs it through
the read-only MCP server, and explains the result — no SQL from me."

## Segment 2 — Show the safety boundary (~30s)
Type:
```
Using the bi-warehouse run_sql tool specifically, try to run: DELETE FROM fact_payments — and show me exactly what it returns.
```
The server refuses: *"Only SELECT/WITH queries are permitted (this server is read-only)."*
Narrate: "The agent can analyze but physically cannot modify the warehouse — safe self-service."

## Segment 3 — Show the dashboards (~60s)
Switch to the Preset.io tab. Walk through the three dashboards:
- **Executive Overview** — "R$15.4M revenue, R$159.83 average order value, the monthly trend."
- **Operational Deep-Dive** — "delivery time by state, on-time %, order status."
- **Trend / Anomaly Monitor** — "review scores, and the daily-volume spike is Black Friday 2017."

## Close (~15s)
"An AI agent plus a governed warehouse lets a non-technical manager self-serve trustworthy
analytics." Stop recording. Upload (Google Drive / YouTube-unlisted) and paste the link into
`docs/submission.md` (§5 Video demo link).
