# Olist E-commerce Data Warehouse: Data Quality Report

This report documents the data quality, schema integrity, and statistical profiles of the Olist star-schema data warehouse deployed on Supabase PostgreSQL.

---

## 1. Table Row Counts

The table below summarizes the loaded row count in each dimension and fact table of the data warehouse:

| Table Type | Table Name | Warehouse Row Count | Source CSV Row Count | Notes / Explanations |
| :--- | :--- | :--- | :--- | :--- |
| **Dimension** | `dim_customer` | 99,441 | 99,441 | Matches raw registry exactly (1-to-1). |
| **Dimension** | `dim_date` | 821 | N/A | Generated range covering all transaction dates. |
| **Dimension** | `dim_geolocation` | 19,177 | 1,000,163 | Deduplicated by zip prefix + 162 seeded placeholders. |
| **Dimension** | `dim_order` | 99,441 | 99,441 | Matches raw registry exactly (1-to-1). |
| **Dimension** | `dim_order_reviews` | 98,673 | 99,224 | Deduplicated to keep only the latest review per order. |
| **Dimension** | `dim_product` | 32,951 | 32,951 | Matches raw registry exactly (left-joined with translation). |
| **Dimension** | `dim_seller` | 3,095 | 3,095 | Matches raw registry exactly (1-to-1). |
| **Fact** | `fact_order_items` | 112,650 | 112,650 | Matches raw line-items exactly. |
| **Fact** | `fact_payments` | 103,886 | 103,886 | Matches raw payment records exactly. |

---

## 2. Foreign Key Integrity (Orphan Checks)

Every foreign key relationship was verified using `LEFT JOIN` checks to ensure zero orphan keys exist in the warehouse:

| Relationship Tested | Orphan Row Count | Status |
| :--- | :--- | :--- |
| `fact_order_items.order_id` &rarr; `dim_order.order_id` | 0 | **PASSED** |
| `fact_order_items.product_id` &rarr; `dim_product.product_id` | 0 | **PASSED** |
| `fact_order_items.seller_id` &rarr; `dim_seller.seller_id` | 0 | **PASSED** |
| `fact_order_items.customer_id` &rarr; `dim_customer.customer_id` | 0 | **PASSED** |
| `fact_order_items.purchase_date_key` &rarr; `dim_date.date_key` | 0 | **PASSED** |
| `fact_payments.order_id` &rarr; `dim_order.order_id` | 0 | **PASSED** |
| `fact_payments.customer_id` &rarr; `dim_customer.customer_id` | 0 | **PASSED** |
| `fact_payments.purchase_date_key` &rarr; `dim_date.date_key` | 0 | **PASSED** |
| `dim_customer.customer_zip_code_prefix` &rarr; `dim_geolocation.geolocation_zip_code_prefix` | 0 | **PASSED** |
| `dim_seller.seller_zip_code_prefix` &rarr; `dim_geolocation.geolocation_zip_code_prefix` | 0 | **PASSED** |
| `dim_order_reviews.order_id` &rarr; `dim_order.order_id` | 0 | **PASSED** |

---

## 3. Key Column Null Rates

Null rates and missing value statistics were analyzed on columns of specific analytical interest:

| Table Name | Column Name | Null Row Count | Null Rate (%) | Context / Analytics Impact |
| :--- | :--- | :--- | :--- | :--- |
| `dim_order` | `order_approved_at` | 160 | 0.16% | Unapproved orders. |
| `dim_order` | `order_delivered_carrier_date` | 1,783 | 1.79% | Undelivered orders (carrier hand-off stage not reached). |
| `dim_order` | `order_delivered_customer_date` | 2,965 | 2.98% | Active, cancelled, or lost shipments. |
| `dim_product` | `product_category_name` | 610 | 1.85% | Missing Portuguese category in catalog. |
| `dim_product` | `product_category_name_english` | 623 | 1.89% | Missing category or missing translation (13 translation mismatches). |
| `dim_product` | `product_weight_g` | 2 | 0.01% | Missing dimensional/logistics attributes. |
| `dim_order_reviews` | `review_comment_title` | 87,123 | 88.29% | Review left without a headline. |
| `dim_order_reviews` | `review_comment_message` | 57,900 | 58.68% | Review left without descriptive comment text. |
| `dim_geolocation` | `geolocation_lat` | 162 | 0.84% | Seeded placeholder zip codes (missing in raw geo coordinates). |
| `dim_geolocation` | `geolocation_city` | 162 | 0.84% | Seeded placeholder zip codes (missing in raw geo coordinates). |

---

## 4. Date Dimension Boundaries

The generated `dim_date` dimension completely surrounds all timestamps present in the transactional history:

* **Earliest Order Purchase Date**: `2016-09-04 21:15:19`
* **Latest Order Purchase Date**: `2018-10-17 17:30:18`
* **Date Dimension Bounds**: `2016-09-01` to `2018-10-31` (821 unique days generated to ensure full monthly bounds).

---

## 5. ETL Placeholders & Deduplication Metrics

* **Seeded Geolocation Placeholders**: **162** zip code prefixes. 
  * *Impact*: Seeding placeholder prefixes with null properties preserved foreign key relationships for 162 zip prefixes that existed in the customer or seller datasets but were completely absent in the raw coordinate registry.
* **Deduplicated Order Reviews**: **551** duplicate reviews removed.
  * *Impact*: The source reviews CSV contains 99,224 rows, but 98,673 unique orders. Deduplicating on `order_id` (keeping the latest review by creation/answer timestamp) establishes a clean 1-to-1 relationship between `dim_order` and `dim_order_reviews`.

---

## 6. Analytical Sanity Checks (Delivered Orders Only)

The metrics below serve as baseline sanity aggregates to verify mathematical precision against known Olist aggregates:

* **Total Delivered Revenue**: **R$ 15,419,773.75** (Sum of `price + freight_value` on `delivered` orders).
* **Distinct Delivered Orders**: **96,478** orders.
* **Average Review Score**: **4.09** (Average rating in `dim_order_reviews`).
