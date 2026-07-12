-- ============================================================================
-- OLIST BRAZILIAN E-COMMERCE DATA WAREHOUSE SCHEMA (PostgreSQL 17)
-- Star Schema DDL Design
-- ============================================================================

-- Drop existing tables to ensure clean, idempotent setup
DROP TABLE IF EXISTS fact_order_items CASCADE;
DROP TABLE IF EXISTS fact_payments CASCADE;
DROP TABLE IF EXISTS dim_order_reviews CASCADE;
DROP TABLE IF EXISTS dim_order CASCADE;
DROP TABLE IF EXISTS dim_customer CASCADE;
DROP TABLE IF EXISTS dim_seller CASCADE;
DROP TABLE IF EXISTS dim_product CASCADE;
DROP TABLE IF EXISTS dim_geolocation CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;

-- ============================================================================
-- 1. DIMENSION TABLES
-- ============================================================================

-- dim_date
-- Grain: One row per calendar date.
CREATE TABLE dim_date (
    date_key INT PRIMARY KEY, -- YYYYMMDD surrogate key
    date_actual DATE NOT NULL UNIQUE,
    year INT NOT NULL,
    quarter INT NOT NULL,
    quarter_name CHAR(2) NOT NULL, -- Q1, Q2, etc.
    month INT NOT NULL,
    month_name VARCHAR(15) NOT NULL, -- January, February, etc.
    month_name_short CHAR(3) NOT NULL, -- Jan, Feb, etc.
    day INT NOT NULL,
    day_name VARCHAR(15) NOT NULL, -- Monday, Tuesday, etc.
    day_of_week INT NOT NULL, -- 1 = Monday, 7 = Sunday
    day_of_year INT NOT NULL,
    week_of_year INT NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

COMMENT ON TABLE dim_date IS 'Dimension table representing calendar dates. Grain: One row per calendar date.';
COMMENT ON COLUMN dim_date.date_key IS 'Surrogate key formatted as YYYYMMDD.';

-- dim_geolocation
-- Grain: One row per unique zip code prefix.
-- Note: Raw geolocation data has ~1M rows for ~19k zip codes. This dimension is deduplicated via aggregation (averaging latitude and longitude, and taking the primary city/state).
CREATE TABLE dim_geolocation (
    geolocation_zip_code_prefix INT PRIMARY KEY,
    geolocation_lat NUMERIC(10, 8), -- Nullable to allow ETL seeding of placeholder rows for missing zip codes
    geolocation_lng NUMERIC(11, 8), -- Nullable to allow ETL seeding of placeholder rows for missing zip codes
    geolocation_city VARCHAR(100),  -- Nullable to allow ETL seeding of placeholder rows for missing zip codes
    geolocation_state CHAR(2)       -- Nullable to allow ETL seeding of placeholder rows for missing zip codes
);

COMMENT ON TABLE dim_geolocation IS 'Dimension table representing geographic locations. Grain: One row per unique ZIP code prefix (aggregated coordinates). The ETL must seed missing zip prefixes with NULL coordinates/text to preserve zero-orphan integrity.';

-- dim_customer
-- Grain: One row per customer_id (representing a customer account/transaction reference).
-- Note: A customer unique entity (the real buyer) is identified by customer_unique_id.
CREATE TABLE dim_customer (
    customer_id VARCHAR(50) PRIMARY KEY,
    customer_unique_id VARCHAR(50) NOT NULL,
    customer_zip_code_prefix INT NOT NULL,
    customer_city VARCHAR(100) NOT NULL,
    customer_state CHAR(2) NOT NULL,
    CONSTRAINT fk_customer_geolocation FOREIGN KEY (customer_zip_code_prefix) 
        REFERENCES dim_geolocation (geolocation_zip_code_prefix)
);

COMMENT ON TABLE dim_customer IS 'Dimension table representing customers. Grain: One row per customer_id (transactional customer reference).';
COMMENT ON COLUMN dim_customer.customer_unique_id IS 'Natural persistent identifier for the unique customer entity.';
COMMENT ON COLUMN dim_customer.customer_zip_code_prefix IS 'Snowflake foreign key reference linking to dim_geolocation.';

-- dim_seller
-- Grain: One row per seller_id.
CREATE TABLE dim_seller (
    seller_id VARCHAR(50) PRIMARY KEY,
    seller_zip_code_prefix INT NOT NULL,
    seller_city VARCHAR(100) NOT NULL,
    seller_state CHAR(2) NOT NULL,
    CONSTRAINT fk_seller_geolocation FOREIGN KEY (seller_zip_code_prefix) 
        REFERENCES dim_geolocation (geolocation_zip_code_prefix)
);

COMMENT ON TABLE dim_seller IS 'Dimension table representing sellers. Grain: One row per seller_id.';
COMMENT ON COLUMN dim_seller.seller_zip_code_prefix IS 'Snowflake foreign key reference linking to dim_geolocation.';

-- dim_product
-- Grain: One row per product_id.
-- Note: Product category translation is denormalized directly into this dimension from the translation table.
CREATE TABLE dim_product (
    product_id VARCHAR(50) PRIMARY KEY,
    product_category_name VARCHAR(100),
    product_category_name_english VARCHAR(100),
    product_name_length INT,
    product_description_length INT,
    product_photos_qty INT,
    product_weight_g NUMERIC(10, 2),
    product_length_cm NUMERIC(10, 2),
    product_height_cm NUMERIC(10, 2),
    product_width_cm NUMERIC(10, 2)
);

COMMENT ON TABLE dim_product IS 'Dimension table representing products. Grain: One row per product_id (category translation is denormalized).';

-- dim_order
-- Grain: One row per order_id.
-- Note: Includes status and all lifecycle timestamps for measuring logistics and SLA performance.
CREATE TABLE dim_order (
    order_id VARCHAR(50) PRIMARY KEY,
    order_status VARCHAR(30) NOT NULL,
    order_purchase_timestamp TIMESTAMP NOT NULL,
    order_approved_at TIMESTAMP,
    order_delivered_carrier_date TIMESTAMP,
    order_delivered_customer_date TIMESTAMP,
    order_estimated_delivery_date TIMESTAMP NOT NULL
);

COMMENT ON TABLE dim_order IS 'Dimension table representing order metadata and lifecycle timestamps. Grain: One row per order_id.';

-- dim_order_reviews
-- Grain: One row per order_id (aggregated/deduplicated review details).
-- Note: Multiple reviews or duplicate reviews per order are resolved to a single row to keep order-level grain.
CREATE TABLE dim_order_reviews (
    order_id VARCHAR(50) PRIMARY KEY,
    review_id VARCHAR(50) NOT NULL,
    review_score INT NOT NULL,
    review_comment_title TEXT,
    review_comment_message TEXT,
    review_creation_date TIMESTAMP NOT NULL,
    review_answer_timestamp TIMESTAMP NOT NULL,
    CONSTRAINT fk_order_reviews_order FOREIGN KEY (order_id) 
        REFERENCES dim_order (order_id)
);

COMMENT ON TABLE dim_order_reviews IS 'Dimension table representing customer reviews per order. Grain: One row per order_id (deduplicated).';

-- ============================================================================
-- 2. FACT TABLES
-- ============================================================================

-- fact_order_items
-- Grain: One row per order item.
CREATE TABLE fact_order_items (
    order_id VARCHAR(50) NOT NULL,
    order_item_id INT NOT NULL,
    product_id VARCHAR(50) NOT NULL,
    seller_id VARCHAR(50) NOT NULL,
    customer_id VARCHAR(50) NOT NULL, -- Sourced by joining to orders table during ETL (not in order_items CSV)
    purchase_date_key INT NOT NULL, -- Sourced by joining to orders table during ETL (not in order_items CSV; FK to dim_date)
    shipping_limit_date TIMESTAMP NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    freight_value NUMERIC(10, 2) NOT NULL,
    
    -- Composite primary key representing the grain
    CONSTRAINT pk_fact_order_items PRIMARY KEY (order_id, order_item_id),
    
    -- Foreign keys
    CONSTRAINT fk_fact_order_items_order FOREIGN KEY (order_id) 
        REFERENCES dim_order (order_id),
    CONSTRAINT fk_fact_order_items_product FOREIGN KEY (product_id) 
        REFERENCES dim_product (product_id),
    CONSTRAINT fk_fact_order_items_seller FOREIGN KEY (seller_id) 
        REFERENCES dim_seller (seller_id),
    CONSTRAINT fk_fact_order_items_customer FOREIGN KEY (customer_id) 
        REFERENCES dim_customer (customer_id),
    CONSTRAINT fk_fact_order_items_date FOREIGN KEY (purchase_date_key) 
        REFERENCES dim_date (date_key)
);

COMMENT ON TABLE fact_order_items IS 'Fact table containing transactions at the line-item level. Grain: One row per order item.';

-- fact_payments
-- Grain: One row per payment transaction.
CREATE TABLE fact_payments (
    order_id VARCHAR(50) NOT NULL,
    payment_sequential INT NOT NULL,
    customer_id VARCHAR(50) NOT NULL, -- Sourced by joining to orders table during ETL (not in payments CSV)
    purchase_date_key INT NOT NULL, -- Sourced by joining to orders table during ETL (not in payments CSV; FK to dim_date)
    payment_type VARCHAR(30) NOT NULL,
    payment_installments INT NOT NULL,
    payment_value NUMERIC(10, 2) NOT NULL,
    
    -- Composite primary key representing the grain
    CONSTRAINT pk_fact_payments PRIMARY KEY (order_id, payment_sequential),
    
    -- Foreign keys
    CONSTRAINT fk_fact_payments_order FOREIGN KEY (order_id) 
        REFERENCES dim_order (order_id),
    CONSTRAINT fk_fact_payments_customer FOREIGN KEY (customer_id) 
        REFERENCES dim_customer (customer_id),
    CONSTRAINT fk_fact_payments_date FOREIGN KEY (purchase_date_key) 
        REFERENCES dim_date (date_key)
);

COMMENT ON TABLE fact_payments IS 'Fact table containing payment details. Grain: One row per order payment transaction.';
