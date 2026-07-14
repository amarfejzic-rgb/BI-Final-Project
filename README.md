# Olist E-commerce BI Agent — IT 501 Final Project

An end-to-end AI-powered Business Intelligence system: **Gemini CLI** acts as the BI agent that designs and runs ETL pipelines, loads the **Olist Brazilian E-commerce** dataset (plus web intelligence from **Brave Search**) into a **star-schema data warehouse on Supabase PostgreSQL**, answers business questions through **MCP**, and drives **Apache Superset** dashboards.

## Architecture

```
Kaggle CSVs ──► ETL (etl_process.py) ──► Supabase PostgreSQL (star schema)
Brave Search MCP ──► product_search.txt ──► ETL 2 ──────┘        │
                                                                 ▼
        Gemini CLI ◄── MCP (postgres ext + custom bi server)   Apache Superset
        (agent: SQL generation, ETL authoring, insights)      (3 dashboards, via superset-mcp)
```

## Repository layout

| Path | Purpose |
|---|---|
| `data/raw/` | Olist CSVs (gitignored — download from [Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)) |
| `sql/` | Star-schema DDL and FK definitions |
| `etl/` | Python ETL scripts (pandas + psycopg2, idempotent loads) |
| `mcp-server/` | Custom MCP server exposing the warehouse schema to the agent |
| `golden_queries/` | Golden-query evaluation suite (questions + expected SQL) |
| `superset/` | Superset Docker setup and connection notes |
| `docs/` | Insights, data-quality report, diagrams, submission & presentation |
| `GEMINI.md` | System instructions governing the agent's SQL generation |
| `.gemini/settings.json` | MCP server registrations (brave-search, superset-mcp, bi-warehouse) |

## Setup

1. `pip install -r requirements.txt`
2. Copy `.env.example` → `.env`, fill in Supabase credentials and Brave API key
3. Download the Olist dataset into `data/raw/`
4. Install the Antigravity CLI (`agy`) and run it from the repo root; the agent reads `AGENTS.md` and uses the MCP servers to build and query the warehouse

## Deliverable mapping

- **Technical setup & data architecture (20%)** → `sql/schema.sql`, Supabase warehouse, FK constraints
- **AI agent implementation (30%)** → `GEMINI.md`, `mcp-server/`, `.gemini/settings.json`, `golden_queries/`
- **BI dashboarding (25%)** → `superset/`, three dashboards (Executive Overview · Operations & Logistics · Anomalies & Customer Satisfaction)
- **Presentation & demo (25%)** → `docs/insights.md`, presentation deck, demo video

Course: IT 501 Business Intelligence, International Burch University — based on the [bi-agent](https://github.com/dinokeco/bi-agent) reference architecture.
