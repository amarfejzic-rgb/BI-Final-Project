# Gemini CLI Prompt Playbook

Ordered prompts to run inside `gemini` (launched from the repo root, so it picks up `GEMINI.md` and `.gemini/settings.json`). One phase per session is fine. Record the Phase-2 and Phase-6 sessions — they are your video material.

> Legend: 💬 = prompt to type into Gemini CLI · 🔧 = shell/setup step you do yourself

---

## Phase 2 — Star Schema & ETL (mirrors lecture 09.01)

🔧 Put the 9 Olist CSVs in `data/raw/`. Fill in `.env` from `.env.example` with your Supabase credentials.

🔧 Install the Postgres extension for Gemini CLI:

```
gemini extensions install https://github.com/gemini-cli-extensions/postgres
```

(It reads the connection from `.env` / environment. Alternative: add a postgres MCP server entry in `.gemini/settings.json`.)

💬 **Explore the data**
> Read the CSV files in data/raw (headers + first 20 rows each, use python or read_file). Summarize each file: what entity it represents, its keys, and how the files relate to each other via foreign keys.

💬 **Design the star schema**
> Based on that analysis, propose a star schema for a data warehouse: fact_order_items (grain: one row per order item) and fact_payments as facts; dim_customer, dim_seller, dim_product (join the category name English translation), dim_date, dim_geolocation, dim_order_status, dim_order_reviews as dimensions. Write the full DDL with primary keys and foreign key constraints to sql/schema.sql. Explain your design decisions.

💬 **Create the schema in Supabase**
> Using the postgres tools, execute sql/schema.sql against the database. Verify all tables and foreign keys were created by querying information_schema.

💬 **Develop the ETL script**
> Write etl/etl_process.py following the ETL Conventions in GEMINI.md: load all CSVs from data/raw, clean and deduplicate, populate the dimensions first and then the facts, batched inserts with ON CONFLICT for idempotency, credentials from .env, progress logging, and a final row-count report comparing warehouse tables to source CSVs.

🔧 Run it: `python etl/etl_process.py` (or ask Gemini to run and debug it).

💬 **Validate**
> Query the warehouse and produce a data-quality report: row counts per table, orphaned foreign keys (should be zero), null rates on key columns, min/max order dates. Save it to docs/data_quality_report.md.

---

## Phase 3 — Custom MCP Server & Golden Queries

🔧 The custom MCP server lives in `mcp-server/` and is registered in `.gemini/settings.json`. After it exists, restart Gemini CLI and check `/mcp` lists it.

💬 **Smoke-test the MCP server**
> Using the bi-warehouse MCP tools (not the postgres extension), list all tables, describe fact_order_items, and run a query for total revenue by month.

💬 **Golden queries** (after you author the questions in `golden_queries/golden_queries.yaml`)
> For each question in golden_queries/golden_queries.yaml that has no expected_sql yet, generate the SQL, run it, and fill in expected_sql and expected_result. Then run golden_queries/evaluate.py and report the pass rate.

---

## Phase 4 — Superset Charts (mirrors lecture 09.02)

🔧 Use **Preset.io** (hosted Superset — no Docker). Create a workspace and connect Supabase as a database (SQLAlchemy URI in `superset/README.md`). Build the charts by hand from `docs/superset_charts.md` (each query is pre-validated) — no agent/MCP needed, which conserves the limited Antigravity (`agy`) quota for the demo.

💬 **Register datasets**
> Using superset-mcp, create datasets for fact_order_items, fact_payments and the dimension tables in the Supabase database connection.

💬 **Charts — Executive Overview**
> Using superset-mcp, create: (1) a big-number chart for total revenue, (2) a monthly revenue time-series line chart, (3) a bar chart of revenue by product category (top 15), (4) a big-number for average order value. Use the metric definitions from GEMINI.md.

💬 **Charts — Operations & Logistics**
> Create: (1) average delivery time by customer state (map or bar), (2) on-time delivery % trend by month, (3) freight value vs product weight scatter, (4) order status funnel/pie.

💬 **Charts — Anomalies & Customer Satisfaction**
> Create: (1) review score distribution, (2) monthly average review score line, (3) top 10 sellers by revenue with their average review score (table), (4) a table of days with abnormal order volume (>2 std dev from mean).

🔧 **Dashboards are created MANUALLY** in the Superset UI (no MCP support): assemble the charts into three dashboards — *Executive Overview*, *Operations & Logistics*, *Anomalies & Customer Satisfaction*.

---

## Phase 5 — Brave Search Enrichment (mirrors lecture 10.01)

🔧 Put `BRAVE_API_KEY` in `.env`; the brave-search MCP entry is in `.gemini/settings.json`. Restart Gemini CLI.

💬 **Expand the DW**
> I want to expand the warehouse with a table that provides web intelligence for dim_product categories. Create dim_product_intelligence with: product_category (FK-style reference to dim_product categories), search_date, and intelligence/recommendation text columns. Use the postgres tools to apply the change and save the DDL to sql/expand_schema.sql.

💬 **Gather web intelligence**
> For the top 10 selling product categories in the warehouse, do a web search using the brave-search MCP and gather market intelligence about them (trends, typical buyers, seasonality). Save the results into product_search.txt.

💬 **Load it**
> Use @product_search.txt and create etl/etl_process2.py that loads the findings into dim_product_intelligence. If data is missing for any category, do another brave search to fill the gaps. Follow the ETL Conventions in GEMINI.md.

💬 **Visualize**
> Using superset-mcp, create a virtual dataset joining dim_product_intelligence to category revenue, verify it works, then create a table chart of it (data is mainly text).

🔧 Add the chart to a dashboard manually.

---

## Phase 6 — Insights & Demo (video material)

💬 **Hidden insights**
> Acting as a BI analyst, explore the warehouse for three non-obvious insights (e.g. correlations between delivery delay and review score, payment installments and order value, geography and category preferences). For each: state the hypothesis, the SQL you ran, the finding, and the business recommendation. Save to docs/insights.md.

💬 **Demo question (record this)**
> Which product categories had the highest revenue growth in 2018, and does their average review score explain it? Show the SQL, run it, and summarize the answer for an executive.
