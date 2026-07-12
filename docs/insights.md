# Hidden Insights — Olist Data Warehouse

Three non-obvious findings surfaced by querying the warehouse, each with the SQL used,
the finding, and a business recommendation. Figures are from the loaded Supabase warehouse
(orders 2016-09 to 2018-10).

---

## Insight 1 — Late delivery is the single biggest destroyer of review scores

**Hypothesis:** customers punish late deliveries in their reviews, but by how much?

```sql
SELECT CASE
         WHEN o.order_delivered_customer_date <= o.order_estimated_delivery_date THEN 'On time or early'
         WHEN o.order_delivered_customer_date <= o.order_estimated_delivery_date + INTERVAL '7 days' THEN 'Late 1-7 days'
         ELSE 'Late over 7 days'
       END AS delivery_bucket,
       COUNT(*) AS orders,
       ROUND(AVG(r.review_score), 3) AS avg_review
FROM dim_order o
JOIN dim_order_reviews r ON o.order_id = r.order_id
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
GROUP BY 1 ORDER BY 1;
```

| Delivery outcome | Orders | Avg review |
|---|---:|---:|
| On time or early | 88,163 | **4.29** |
| Late 1–7 days | 4,409 | **3.18** |
| Late > 7 days | 3,252 | **1.73** |

**Finding:** an on-time order averages **4.29 stars**; slipping just 1–7 days late drops it to
3.18, and more than a week late collapses it to **1.73** — a 2.6-star fall. Lateness, not
product quality, is the dominant negative-review driver.

**Recommendation:** set customer-facing delivery estimates conservatively (padding the promise
date is cheaper than a 1-star review) and prioritize logistics fixes on the long-tail late
shipments — they do outsized reputational damage.

---

## Insight 2 — Installment plans are a big-ticket enabler, not a convenience

**Hypothesis:** the number of payment installments correlates with order value.

```sql
SELECT payment_installments,
       COUNT(*) AS payments,
       ROUND(AVG(payment_value), 2) AS avg_payment_value
FROM fact_payments
WHERE payment_installments BETWEEN 1 AND 10
GROUP BY payment_installments ORDER BY payment_installments;
```

| Installments | Payments | Avg payment value |
|---:|---:|---:|
| 1 | 52,546 | R$ 112.42 |
| 3 | 10,461 | R$ 142.54 |
| 5 | 5,239 | R$ 183.47 |
| 8 | 4,268 | R$ 307.74 |
| 10 | 5,328 | **R$ 415.09** |

**Finding:** average order value rises almost monotonically with installments — a 10-installment
payment averages **R$415**, nearly **4×** the R$112 of a single payment. Customers reserve
installments for their most expensive baskets.

**Recommendation:** surface installment options prominently on high-value product pages and in
checkout for large carts; they are a proven lever for converting big-ticket purchases, not just
a payment preference.

---

## Insight 3 — A stark center–periphery logistics divide by state

**Hypothesis:** delivery time and freight cost vary systematically by customer geography.

```sql
WITH oc AS (SELECT DISTINCT order_id, customer_id FROM fact_order_items)
SELECT c.customer_state,
       ROUND(AVG(EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp))/86400.0), 1) AS avg_delivery_days,
       ROUND(AVG(f.freight_value), 2) AS avg_freight,
       COUNT(*) AS orders
FROM dim_order o
JOIN oc ON oc.order_id = o.order_id
JOIN dim_customer c ON c.customer_id = oc.customer_id
JOIN (SELECT order_id, AVG(freight_value) AS freight_value FROM fact_order_items GROUP BY order_id) f
     ON f.order_id = o.order_id
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
GROUP BY c.customer_state HAVING COUNT(*) >= 50
ORDER BY avg_delivery_days DESC;
```

| Extreme | State | Avg delivery days | Avg freight |
|---|---|---:|---:|
| Slowest | AP (Amapá) | 27.2 | R$ 35.14 |
| Slowest | AM (Amazonas) | 26.4 | R$ 33.36 |
| Fastest | MG (Minas Gerais) | 12.0 | R$ 20.80 |
| Fastest | **SP (São Paulo)** | **8.8** | **R$ 15.27** |

**Finding:** deliveries to São Paulo — where most sellers are based — average **8.8 days** at
**R$15** freight, while remote northern states (Amapá, Amazonas) take **~27 days** at more than
double the freight. Geography drives a 3× delivery-time gap.

**Recommendation:** the northern states are where late-delivery risk (see Insight 1) concentrates.
A regional distribution hub or partnerships with sellers in the north/northeast would cut both
delivery time and freight — directly protecting review scores in the worst-served markets.

---

*Generated from the star-schema warehouse via read-only SQL. Each query joins facts to dimensions
on declared foreign keys, per the SQL Generation Rules in AGENTS.md.*
