# Superset / Preset — Chart Build Sheet

Fast path: in Superset/Preset, **SQL Lab → paste the query → Run → "Create Chart"** (or save as a
**Virtual Dataset**, then add a chart). Pick the viz type listed. Then drag the charts onto the
three dashboards named below and screenshot each.

Connection (register the Supabase database once):
`postgresql+psycopg2://<user>:<password>@<host>:5432/postgres?sslmode=require`  (SSL required)

---

## Dashboard 1 — Executive Overview

**1.1 Total Revenue** · *Big Number*
```sql
SELECT SUM(f.price + f.freight_value) AS total_revenue
FROM fact_order_items f JOIN dim_order o ON f.order_id = o.order_id
WHERE o.order_status = 'delivered'
```

**1.2 Average Order Value** · *Big Number*
```sql
SELECT SUM(f.price + f.freight_value) / COUNT(DISTINCT f.order_id) AS aov
FROM fact_order_items f JOIN dim_order o ON f.order_id = o.order_id
WHERE o.order_status = 'delivered'
```

**1.3 Monthly Revenue** · *Line chart* (X = month, Y = revenue)
```sql
SELECT make_date(d.year, d.month, 1) AS month,
       SUM(f.price + f.freight_value) AS revenue
FROM fact_order_items f
JOIN dim_date d ON f.purchase_date_key = d.date_key
JOIN dim_order o ON f.order_id = o.order_id
WHERE o.order_status = 'delivered'
GROUP BY 1 ORDER BY 1
```

**1.4 Revenue by Category (Top 15)** · *Bar chart*
```sql
SELECT p.product_category_name_english AS category,
       SUM(f.price + f.freight_value) AS revenue
FROM fact_order_items f
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_order o ON f.order_id = o.order_id
WHERE o.order_status = 'delivered' AND p.product_category_name_english IS NOT NULL
GROUP BY 1 ORDER BY revenue DESC LIMIT 15
```

---

## Dashboard 2 — Operational Deep-Dive

**2.1 Avg Delivery Days by State** · *Bar chart*
```sql
WITH oc AS (SELECT DISTINCT order_id, customer_id FROM fact_order_items)
SELECT c.customer_state AS state,
       ROUND(AVG(EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp))/86400.0), 1) AS avg_delivery_days
FROM dim_order o JOIN oc ON oc.order_id = o.order_id
JOIN dim_customer c ON c.customer_id = oc.customer_id
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
GROUP BY 1 ORDER BY avg_delivery_days DESC
```

**2.2 On-Time Delivery % by Month** · *Line chart*
```sql
SELECT date_trunc('month', o.order_purchase_timestamp) AS month,
       ROUND(100.0 * SUM((o.order_delivered_customer_date <= o.order_estimated_delivery_date)::int) / COUNT(*), 2) AS on_time_pct
FROM dim_order o
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
GROUP BY 1 ORDER BY 1
```

**2.3 Order Status Breakdown** · *Pie chart*
```sql
SELECT order_status, COUNT(*) AS orders
FROM dim_order GROUP BY 1 ORDER BY orders DESC
```

**2.4 Payment Installments vs Avg Value** · *Bar chart*
```sql
SELECT payment_installments, ROUND(AVG(payment_value), 2) AS avg_value
FROM fact_payments WHERE payment_installments BETWEEN 1 AND 12
GROUP BY 1 ORDER BY 1
```

---

## Dashboard 3 — Trend / Anomaly Monitor

**3.1 Review Score Distribution** · *Bar chart*
```sql
SELECT review_score, COUNT(*) AS reviews
FROM dim_order_reviews GROUP BY 1 ORDER BY 1
```

**3.2 Monthly Avg Review Score** · *Line chart*
```sql
SELECT date_trunc('month', r.review_creation_date) AS month,
       ROUND(AVG(r.review_score), 3) AS avg_score
FROM dim_order_reviews r
GROUP BY 1 ORDER BY 1
```

**3.3 Top 10 Sellers by Revenue (with avg review)** · *Table*
```sql
SELECT s.seller_id, s.seller_state,
       SUM(f.price + f.freight_value) AS revenue,
       ROUND(AVG(r.review_score), 2) AS avg_review
FROM fact_order_items f
JOIN dim_seller s ON f.seller_id = s.seller_id
JOIN dim_order o ON f.order_id = o.order_id AND o.order_status = 'delivered'
LEFT JOIN dim_order_reviews r ON o.order_id = r.order_id
GROUP BY s.seller_id, s.seller_state
ORDER BY revenue DESC LIMIT 10
```

**3.4 Daily Order Volume (anomaly view)** · *Line chart* (spikes = abnormal days)
```sql
SELECT o.order_purchase_timestamp::date AS day, COUNT(*) AS orders
FROM dim_order o
GROUP BY 1 ORDER BY 1
```

---

### Build tips
- Register the Supabase DB once, then all queries above work as **Virtual Datasets**.
- Money fields: format as number with 2 decimals. Dates: set the time column as temporal.
- After building, assemble into the three dashboards and screenshot each full dashboard for §4.
