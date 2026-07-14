# Apache Superset setup (Phase 4)

We use **Preset.io** — managed/hosted Apache Superset — so there is no local install or Docker
requirement. (Self-hosting via Docker is documented at the bottom as an optional alternative.)

## Option A (used): Preset.io — hosted Superset

1. Sign up free at https://preset.io and create a workspace.
2. **Settings → Database Connections → + Database → PostgreSQL**, and connect Supabase with the
   SQLAlchemy URI:
   ```
   postgresql+psycopg2://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```
   (SSL is required by Supabase. Take the values from the repo `.env`: change `DATABASE_URL`'s
   `postgresql://` to `postgresql+psycopg2://` and append `?sslmode=require`.)
3. Build the charts from `docs/superset_charts.md` (SQL Lab → paste query → Run → Create Chart),
   then assemble them into the three dashboards and screenshot each for the submission.

## Dashboards (deliverable: 3)

1. **Executive Overview** — total revenue, AOV, monthly revenue trend, revenue by top category.
2. **Operational Deep-Dive** — delivery time by state, on-time % trend, order-status mix, installments.
3. **Trend / Anomaly Monitor** — review-score distribution, monthly avg review, top sellers, daily
   order volume (spikes = anomalies).

Chart queries (all pre-validated against the warehouse) are in `docs/superset_charts.md`.

---

## Option B (alternative): self-host with Docker Desktop

Only if you prefer local hosting (needs Docker Desktop + WSL2 on Windows):

```powershell
docker run -d -p 8088:8088 --name superset apache/superset:latest
docker exec superset superset fab create-admin --username admin --firstname Admin --lastname Admin --email admin@example.com --password admin
docker exec superset superset db upgrade
docker exec superset superset init
docker exec superset pip install psycopg2-binary
docker restart superset
```
Then log in at http://localhost:8088 (admin/admin) and connect Supabase with the same URI above.

> Note: dashboards are assembled manually in the UI in both options.
