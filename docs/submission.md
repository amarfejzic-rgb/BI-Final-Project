# Olist BI Agent — Submission Documentation

**Course:** IT 501 Business Intelligence · International Burch University · Prof. Dino Kečo
**Author:** Amar Fejzić
**Stack:** Supabase PostgreSQL · Antigravity CLI (agent) + custom MCP server · Apache Superset

---

## 1. Executive Summary

**Objective.** Give a non-technical decision-maker a way to ask business questions of the
Olist Brazilian e-commerce dataset in plain language and get trustworthy, SQL-backed answers
and dashboards — without writing SQL themselves. An AI agent translates questions into governed,
read-only SQL against a star-schema data warehouse and drives the visualizations.

**Key outcome.** The system loads ~1.5M source rows into a nine-table star schema on Supabase
with full referential integrity, and answers business questions through a custom MCP server that
enforces read-only safety — validated by a 6/6 golden-query benchmark. It turns a raw Kaggle
dump into an interrogable, dashboard-ready warehouse and an agent that a manager can query directly.

---

## 2. Technical Setup and Data Architecture (20%)

**Dataset source.** Olist Brazilian E-Commerce Public Dataset —
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (9 CSVs, ~100K orders).

### Schema design (ERD)

Star schema: two fact tables at different grains, seven dimensions. GitHub renders the diagram
below; to export a PNG, paste `docs/erd.mmd` into https://mermaid.live and download.

```mermaid
erDiagram
    dim_geolocation ||--o{ dim_customer : "zip prefix"
    dim_geolocation ||--o{ dim_seller : "zip prefix"
    dim_order ||--o| dim_order_reviews : "order_id"
    dim_order ||--o{ fact_order_items : "order_id"
    dim_product ||--o{ fact_order_items : "product_id"
    dim_seller ||--o{ fact_order_items : "seller_id"
    dim_customer ||--o{ fact_order_items : "customer_id"
    dim_date ||--o{ fact_order_items : "purchase_date_key"
    dim_order ||--o{ fact_payments : "order_id"
    dim_customer ||--o{ fact_payments : "customer_id"
    dim_date ||--o{ fact_payments : "purchase_date_key"

    fact_order_items {
        varchar order_id PK "FK dim_order"
        int order_item_id PK
        varchar product_id FK
        varchar seller_id FK
        varchar customer_id FK
        int purchase_date_key FK
        numeric price
        numeric freight_value
    }
    fact_payments {
        varchar order_id PK "FK dim_order"
        int payment_sequential PK
        varchar customer_id FK
        int purchase_date_key FK
        varchar payment_type
        int payment_installments
        numeric payment_value
    }
    dim_order {
        varchar order_id PK
        varchar order_status
        timestamp order_purchase_timestamp
        timestamp order_estimated_delivery_date
    }
    dim_customer {
        varchar customer_id PK
        varchar customer_unique_id
        int customer_zip_code_prefix FK
        varchar customer_state
    }
    dim_product {
        varchar product_id PK
        varchar product_category_name_english
    }
    dim_seller {
        varchar seller_id PK
        int seller_zip_code_prefix FK
        varchar seller_state
    }
    dim_date {
        int date_key PK
        date date_actual
        int year
        int month
    }
    dim_geolocation {
        int geolocation_zip_code_prefix PK
        numeric geolocation_lat
        numeric geolocation_lng
    }
    dim_order_reviews {
        varchar order_id PK "FK dim_order"
        int review_score
        timestamp review_creation_date
    }
```

### Normalization strategy (Fact vs Dimension)

We used **dimensional (Kimball) modelling**, not full 3NF, because the warehouse is for analytics.

- **Facts** hold the measurable events at their natural grain:
  `fact_order_items` = **one row per order item** (price, freight); `fact_payments` = **one row
  per payment** (type, installments, value). Two separate facts because these are different grains —
  merging them would fan out and double-count payment values across a multi-item order.
- **Dimensions** hold the descriptive context, deduplicated: customer, seller, product (with the
  English category translation folded in), a generated date dimension, geolocation (aggregated
  from ~1M raw rows to ~19K zip prefixes), order (status + lifecycle timestamps), and reviews
  (deduplicated to one per order).

### Data integrity — Primary and Foreign Keys

**Primary keys (9):**

| Table | Primary key |
|---|---|
| dim_date | `date_key` |
| dim_geolocation | `geolocation_zip_code_prefix` |
| dim_customer | `customer_id` |
| dim_seller | `seller_id` |
| dim_product | `product_id` |
| dim_order | `order_id` |
| dim_order_reviews | `order_id` |
| fact_order_items | `(order_id, order_item_id)` |
| fact_payments | `(order_id, payment_sequential)` |

**Foreign keys (11):**

| Source | Column | → References |
|---|---|---|
| fact_order_items | order_id | dim_order(order_id) |
| fact_order_items | product_id | dim_product(product_id) |
| fact_order_items | seller_id | dim_seller(seller_id) |
| fact_order_items | customer_id | dim_customer(customer_id) |
| fact_order_items | purchase_date_key | dim_date(date_key) |
| fact_payments | order_id | dim_order(order_id) |
| fact_payments | customer_id | dim_customer(customer_id) |
| fact_payments | purchase_date_key | dim_date(date_key) |
| dim_customer | customer_zip_code_prefix | dim_geolocation(geolocation_zip_code_prefix) |
| dim_seller | seller_zip_code_prefix | dim_geolocation(geolocation_zip_code_prefix) |
| dim_order_reviews | order_id | dim_order(order_id) |

Post-load verification confirmed **zero orphaned foreign keys** across all 11 relationships.

### Environment setup

Supabase (managed PostgreSQL 17, EU region) · Python 3.12 (pandas + psycopg2) for ETL ·
Antigravity CLI (`agy`, the AI agent) · custom FastMCP server + the Postgres MCP toolbox ·
Apache Superset (hosted via Preset.io) for dashboards · Git/GitHub for version control.

---

## 3. AI Agent Implementation (30%)

**GitHub repository:** https://github.com/amarfejzic-rgb/BIFinalproject

### Agent architecture

```mermaid
flowchart LR
    U[User: plain-English question] --> A[Antigravity CLI agent]
    A -- reads --> G[AGENTS.md system prompt]
    A -- tool call --> M[bi-warehouse MCP server]
    M -- READ ONLY SQL --> DB[(Supabase<br/>star schema)]
    DB -- rows --> M --> A --> U
    A -- write DDL/ETL --> P[Postgres MCP toolbox] --> DB
    A -. creates charts .-> S[Apache Superset] --> DB
```

The agent reads `AGENTS.md` for its rules, calls the **read-only `bi-warehouse` MCP server** for
analysis, uses the write-capable **Postgres MCP toolbox** only for building/loading, and drives
**Superset** for visuals. Analysis and mutation are separated at the tool boundary.

### System prompting

The core system prompt lives in `AGENTS.md` (full text in the repo). Its governing rules:
generate PostgreSQL-17 only; **read-only by default** (no DML/DDL unless explicitly building the
warehouse); confirm column names via `describe_table` before querying (never guess); always join
facts to dimensions on declared FKs and ban `SELECT *`; compute business terms from fixed metric
definitions; explain each query before running and summarize after. It also embeds the star-schema
map and the metric definitions so the agent speaks the project's vocabulary.

### MCP configuration

The custom **`bi-warehouse`** server (Python/FastMCP, `mcp-server/server.py`) exposes the schema
through four tools: `get_schema_overview` (star-schema map + metric definitions),
`list_tables`, `describe_table` (columns + PK + FKs in one call), and `run_sql`. Every query in
`run_sql` is screened to be a single `SELECT`/`WITH` statement and executed inside a `READ ONLY`
transaction that is always rolled back — so the agent physically cannot mutate data during analysis.
This is the reason for a custom server rather than only the off-the-shelf Postgres MCP.

### Error handling — a real failure and its correction

While generating the golden queries, the agent produced a query that joined the **order dimension**
to fetch the customer, assuming `dim_order` carried `customer_id`:

```sql
-- FAILED
... FROM dim_customer c JOIN dim_order o ON o.customer_id = c.customer_id ...
```

**Error returned:**

```
psycopg2.errors.UndefinedColumn: column o.customer_id does not exist
HINT: Perhaps you meant to reference the column "c.customer_id".
```

**Root cause & correction.** We deliberately kept `customer_id` out of `dim_order` to avoid
snowflaking; in Olist a `customer_id` is 1:1 with an order, so orders-per-buyer is simply the count
of `customer_id`s per `customer_unique_id` — no join to the order table needed:

```sql
-- CORRECTED
WITH cust AS (
    SELECT customer_unique_id, MIN(customer_state) AS state, COUNT(*) AS orders
    FROM dim_customer GROUP BY customer_unique_id
)
SELECT state, ROUND(100.0*SUM((orders>1)::int)/COUNT(*),2) AS repeat_rate_pct
FROM cust GROUP BY state HAVING COUNT(*)>=100 ORDER BY repeat_rate_pct DESC LIMIT 5;
```

The corrected query runs cleanly and is one of the 6 golden queries that pass `evaluate.py` at 100%.

---

## 4. BI Dashboarding (Superset) (25%)

**Connectivity.** Apache Superset (hosted on **Preset.io**, so no local infrastructure) connects to
Supabase via a SQLAlchemy URI:
`postgresql+psycopg2://<user>:<password>@<host>:5432/postgres?sslmode=require` (SSL required by
Supabase). The database is registered once, then datasets are created over the warehouse tables.

**KPIs / metric definitions:**

| KPI | Definition |
|---|---|
| Total Revenue | `SUM(price + freight_value)` over delivered order items |
| Average Order Value (AOV) | Revenue ÷ `COUNT(DISTINCT order_id)` |
| Month-over-Month Revenue | Revenue by `date_trunc('month', purchase)` |
| On-Time Delivery % | delivered ≤ estimated ÷ delivered orders |
| Repeat-Customer Rate | `customer_unique_id` with >1 order ÷ all customers |
| Avg Review Score | `AVG(review_score)` |

**Visualizations — three dashboards** (screenshots to be inserted):

1. **Executive Overview** — big-number Total Revenue, monthly revenue line, revenue by top-15
   category (bar), big-number AOV.
2. **Operational Deep-Dive** — avg delivery days by state, on-time % trend by month, freight vs
   product weight (scatter), order-status breakdown.
3. **Trend / Anomaly Monitor** — review-score distribution, monthly avg review line, top-10 sellers
   by revenue with avg score (table), days with abnormal order volume (>2 std dev).

**Dashboard 1 — Executive Overview**
![Executive Overview](../dashboards_screenshots/executive_overview.png)
*Total revenue (R\$15.4M), average order value (R\$159.83), monthly revenue trend, and revenue by top product category.*

**Dashboard 2 — Operational Deep-Dive**
![Operational Deep-Dive](../dashboards_screenshots/operational_deep_dive.png)
*Average delivery days by state (SP ~9 days → RR ~30), on-time delivery % by month (~90%), order-status breakdown, and payment installments vs. average value.*

**Dashboard 3 — Trend / Anomaly Monitor**
![Trend / Anomaly Monitor](../dashboards_screenshots/trend_anomaly_monitor.png)
*Review-score distribution, monthly average review score, top 10 sellers by revenue with their average review, and daily order volume — where the ~1,200-order spike flags the November 2017 Black Friday anomaly.*

---

## 5. Final Presentation and Demo (25%)

**Business value analysis.** The agent lets a **non-technical manager** self-serve analytics:
ask "which categories are growing and are customers happy with them?" and get governed SQL + an
answer in seconds, instead of waiting on a data analyst. The read-only boundary means they can
explore freely with no risk to the warehouse.

**Architectural overview — why this stack.**
- **Supabase (PostgreSQL):** managed relational store giving real PK/FK integrity — essential for a
  trustworthy star schema, and free-tier friendly.
- **MCP for LLM access:** a standard protocol that exposes exactly the tools we choose, with a
  read-only guarantee baked into the server — secure, auditable LLM-to-database access instead of
  handing the model raw credentials.
- **Superset (hosted via Preset.io):** open-source BI that connects directly to Supabase and needs
  no data copy or local infrastructure.
- **MCP portability** also let us migrate agents (Gemini CLI → Antigravity CLI) with only a config
  change — the server, schema, and queries were untouched.

**Video demo link:** `<INSERT VIDEO LINK>`
**Presentation:** `docs/presentation.pptx` (in this repository)

**Reflection on a major technical challenge.** Mid-project, Google **discontinued Gemini CLI**
(the required agent tool; its free tier ended before our deadline). Because the whole system was
built on the **open MCP protocol** rather than tool-specific glue, we migrated to its successor
**Antigravity CLI** by porting one config file (`GEMINI.md`→`AGENTS.md`, MCP registration) — the
custom server, warehouse, and queries all worked unchanged. A separate data-quality challenge:
~280 customer/seller zip prefixes were missing from the geolocation source, which would have
broken the foreign keys on load; we solved it by making the geolocation attributes nullable and
**seeding placeholder rows** for the missing prefixes, preserving zero-orphan integrity.
```
