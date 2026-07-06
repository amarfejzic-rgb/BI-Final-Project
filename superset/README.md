# Apache Superset setup (Phase 4)

## Run locally with Docker Desktop

```powershell
docker run -d -p 8088:8088 -e "SUPERSET_SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")" --name superset apache/superset:latest

docker exec superset superset fab create-admin --username admin --firstname Admin --lastname Admin --email admin@example.com --password admin
docker exec superset superset db upgrade
docker exec superset superset init

# psycopg2 driver for the Supabase connection
docker exec superset pip install psycopg2-binary
docker restart superset
```

Login: http://localhost:8088 (admin / admin).

## Connect Supabase

Settings → Database Connections → + Database → PostgreSQL, or use a SQLAlchemy URI:

```
postgresql+psycopg2://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
```

Under Advanced → Security, enable SSL (Supabase requires it).

## superset-mcp

Already registered in `.gemini/settings.json` (env from `.env`). Restart Gemini CLI after Superset is up, then follow Phase 4 in `docs/playbook.md`. **Dashboards are assembled manually in the UI** — the MCP only creates datasets and charts.

## Dashboards (deliverable: 3)

1. **Executive Overview** — revenue, AOV, monthly trend, top categories
2. **Operations & Logistics** — delivery times, on-time %, freight analysis, order funnel
3. **Anomalies & Customer Satisfaction** — review scores, seller quality, volume anomalies
