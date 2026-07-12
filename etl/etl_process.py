import os
import sys
import pandas as pd
import numpy as np
import psycopg2
from psycopg2.extras import execute_values
from datetime import datetime, timedelta
from dotenv import load_dotenv

# psycopg2 cannot natively adapt the numpy scalar types pandas produces
# (e.g. numpy.int64 from itertuples()/astype(int)). Register adapters so
# INSERTs of DataFrame values work without manual per-column casting.
from psycopg2.extensions import register_adapter, AsIs
register_adapter(np.int64, lambda v: AsIs(int(v)))
register_adapter(np.float64, lambda v: AsIs(float(v)))

# Guarantee no pandas/numpy missing-value sentinel (NaT, NaN) ever reaches the DB:
# wrap execute_values so any NA scalar becomes Python None (SQL NULL) first. This is
# the reliable fix for nullable timestamp/int columns where DataFrame cleaning leaks NaN.
_raw_execute_values = execute_values
def execute_values(cur, sql, argslist, **kwargs):
    cleaned = [
        tuple(None if (not isinstance(v, str) and pd.isna(v)) else v for v in row)
        for row in argslist
    ]
    return _raw_execute_values(cur, sql, cleaned, **kwargs)

# Define project directories
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")

# Load environment variables
load_dotenv(ENV_PATH)

DB_HOST = os.getenv("POSTGRES_HOST") or os.getenv("DB_HOST")
DB_PORT = os.getenv("POSTGRES_PORT") or os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DATABASE") or os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("POSTGRES_USER") or os.getenv("DB_USER")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD") or os.getenv("DB_PASSWORD")

# Define CSV file names
CSV_FILES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translations": "product_category_name_translation.csv"
}

def get_csv_path(name):
    return os.path.join(RAW_DIR, CSV_FILES[name])

def clean_dataframe(df):
    """Replaces NaNs, NaTs, and infinite values with None for database compatibility."""
    return df.replace({np.nan: None, pd.NaT: None, np.inf: None, -np.inf: None})

def connect_db():
    print(f"Connecting to database {DB_NAME} on {DB_HOST}...")
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        sslmode="require"
    )

def main():
    conn = connect_db()
    cur = conn.cursor()
    
    # Store source row counts for the final validation report
    source_counts = {}
    
    try:
        # =====================================================================
        # STEP 1: LOAD dim_date
        # =====================================================================
        print("\n--- Processing Step 1: dim_date ---")
        orders_path = get_csv_path("orders")
        print(f"Reading orders from {orders_path} to determine date boundaries...")
        df_orders = pd.read_csv(orders_path)
        source_counts["orders"] = len(df_orders)
        
        # Parse all timestamp fields in orders to find absolute min and max date
        timestamp_cols = [
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date"
        ]
        
        all_dates = []
        for col in timestamp_cols:
            df_orders[col] = pd.to_datetime(df_orders[col], errors='coerce')
            non_null_dates = df_orders[col].dropna().dt.date
            all_dates.extend(non_null_dates.unique())
            
        if not all_dates:
            raise ValueError("No valid timestamps found in orders dataset to generate date dimension.")
            
        min_date = min(all_dates)
        max_date = max(all_dates)
        
        # Add safety margins (start of min month to end of max month)
        start_date = datetime(min_date.year, min_date.month, 1).date()
        if max_date.month == 12:
            end_date = datetime(max_date.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(max_date.year, max_date.month + 1, 1).date() - timedelta(days=1)
            
        print(f"Generating date dimension from {start_date} to {end_date}...")
        date_records = []
        current = start_date
        while current <= end_date:
            date_key = int(current.strftime("%Y%m%d"))
            quarter = (current.month - 1) // 3 + 1
            is_weekend = current.isoweekday() in (6, 7)
            
            date_records.append((
                date_key,
                current,
                current.year,
                quarter,
                f"Q{quarter}",
                current.month,
                current.strftime("%B"),
                current.strftime("%b"),
                current.day,
                current.strftime("%A"),
                current.isoweekday(),
                current.timetuple().tm_yday,
                current.isocalendar()[1],
                is_weekend
            ))
            current += timedelta(days=1)
            
        print(f"Loading {len(date_records)} rows into dim_date...")
        insert_query = """
            INSERT INTO dim_date (
                date_key, date_actual, year, quarter, quarter_name, month, month_name, 
                month_name_short, day, day_name, day_of_week, day_of_year, week_of_year, is_weekend
            ) VALUES %s
            ON CONFLICT (date_key) DO NOTHING;
        """
        execute_values(cur, insert_query, date_records, page_size=2000)
        conn.commit()
        print("dim_date loaded successfully.")

        # =====================================================================
        # STEP 2: LOAD dim_geolocation
        # =====================================================================
        print("\n--- Processing Step 2: dim_geolocation ---")
        geo_path = get_csv_path("geolocation")
        cust_path = get_csv_path("customers")
        seller_path = get_csv_path("sellers")
        
        print(f"Reading geolocation data from {geo_path}...")
        df_geo = pd.read_csv(geo_path)
        source_counts["geolocation"] = len(df_geo)
        
        # Aggregate coordinates by zip prefix
        print("Aggregating coordinates by zip prefix (mean coordinates, first city/state)...")
        df_geo_agg = df_geo.groupby("geolocation_zip_code_prefix").agg({
            "geolocation_lat": "mean",
            "geolocation_lng": "mean",
            "geolocation_city": "first",
            "geolocation_state": "first"
        }).reset_index()
        
        # Scan customers & sellers to find references missing from geolocation dataset
        print("Scanning customers and sellers for missing zip codes...")
        df_cust = pd.read_csv(cust_path)
        source_counts["customers"] = len(df_cust)
        df_sellers = pd.read_csv(seller_path)
        source_counts["sellers"] = len(df_sellers)
        
        cust_zips = set(df_cust["customer_zip_code_prefix"].unique())
        seller_zips = set(df_sellers["seller_zip_code_prefix"].unique())
        referenced_zips = cust_zips | seller_zips
        
        geo_zips = set(df_geo_agg["geolocation_zip_code_prefix"].unique())
        missing_zips = referenced_zips - geo_zips
        print(f"Found {len(missing_zips)} zip code prefixes referenced by transactions but missing in geo data.")
        
        # Generate placeholder records to avoid FK violations (zero-orphan integrity)
        placeholder_records = []
        for z in missing_zips:
            placeholder_records.append((int(z), None, None, None, None))
            
        # Prepare final aggregation records
        geo_records = list(df_geo_agg.itertuples(index=False, name=None))
        # Add placeholders to records
        all_geo_records = geo_records + placeholder_records
        
        print(f"Loading {len(all_geo_records)} rows into dim_geolocation (including placeholders)...")
        insert_query = """
            INSERT INTO dim_geolocation (
                geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state
            ) VALUES %s
            ON CONFLICT (geolocation_zip_code_prefix) DO NOTHING;
        """
        execute_values(cur, insert_query, all_geo_records, page_size=2000)
        conn.commit()
        print("dim_geolocation loaded successfully.")

        # =====================================================================
        # STEP 3: LOAD dim_customer
        # =====================================================================
        print("\n--- Processing Step 3: dim_customer ---")
        cust_records = list(df_cust[["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"]].itertuples(index=False, name=None))
        print(f"Loading {len(cust_records)} rows into dim_customer...")
        insert_query = """
            INSERT INTO dim_customer (
                customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state
            ) VALUES %s
            ON CONFLICT (customer_id) DO NOTHING;
        """
        execute_values(cur, insert_query, cust_records, page_size=2000)
        conn.commit()
        print("dim_customer loaded successfully.")

        # =====================================================================
        # STEP 4: LOAD dim_seller
        # =====================================================================
        print("\n--- Processing Step 4: dim_seller ---")
        seller_records = list(df_sellers[["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"]].itertuples(index=False, name=None))
        print(f"Loading {len(seller_records)} rows into dim_seller...")
        insert_query = """
            INSERT INTO dim_seller (
                seller_id, seller_zip_code_prefix, seller_city, seller_state
            ) VALUES %s
            ON CONFLICT (seller_id) DO NOTHING;
        """
        execute_values(cur, insert_query, seller_records, page_size=2000)
        conn.commit()
        print("dim_seller loaded successfully.")

        # =====================================================================
        # STEP 5: LOAD dim_product
        # =====================================================================
        print("\n--- Processing Step 5: dim_product ---")
        prod_path = get_csv_path("products")
        trans_path = get_csv_path("translations")
        print(f"Reading products and translations from {prod_path} and {trans_path}...")
        df_prod = pd.read_csv(prod_path)
        source_counts["products"] = len(df_prod)
        df_trans = pd.read_csv(trans_path)
        source_counts["translations"] = len(df_trans)
        
        # Merge translation to include English name
        df_prod_enriched = pd.merge(df_prod, df_trans, on="product_category_name", how="left")
        
        # Map columns exactly to schema fields (handling spelling in raw data: lenght -> length)
        # Note: product_category_name and product_category_name_english can be NULL, so replace NaNs carefully
        df_prod_enriched = df_prod_enriched.rename(columns={
            "product_name_lenght": "product_name_length",
            "product_description_lenght": "product_description_length"
        })
        
        df_prod_enriched = clean_dataframe(df_prod_enriched)
        
        prod_cols = [
            "product_id",
            "product_category_name",
            "product_category_name_english",
            "product_name_length",
            "product_description_length",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm"
        ]
        
        prod_records = list(df_prod_enriched[prod_cols].itertuples(index=False, name=None))
        print(f"Loading {len(prod_records)} rows into dim_product...")
        insert_query = """
            INSERT INTO dim_product (
                product_id, product_category_name, product_category_name_english, 
                product_name_length, product_description_length, product_photos_qty, 
                product_weight_g, product_length_cm, product_height_cm, product_width_cm
            ) VALUES %s
            ON CONFLICT (product_id) DO NOTHING;
        """
        execute_values(cur, insert_query, prod_records, page_size=2000)
        conn.commit()
        print("dim_product loaded successfully.")

        # =====================================================================
        # STEP 6: LOAD dim_order
        # =====================================================================
        print("\n--- Processing Step 6: dim_order ---")
        df_orders_cleaned = clean_dataframe(df_orders)
        
        order_cols = [
            "order_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date"
        ]
        
        # Convert timestamp fields back to strings or None for database parsing
        for col in timestamp_cols:
            df_orders_cleaned[col] = df_orders_cleaned[col].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(x) and x is not None else None)
            
        order_records = list(df_orders_cleaned[order_cols].itertuples(index=False, name=None))
        print(f"Loading {len(order_records)} rows into dim_order...")
        insert_query = """
            INSERT INTO dim_order (
                order_id, order_status, order_purchase_timestamp, order_approved_at, 
                order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date
            ) VALUES %s
            ON CONFLICT (order_id) DO NOTHING;
        """
        execute_values(cur, insert_query, order_records, page_size=2000)
        conn.commit()
        print("dim_order loaded successfully.")

        # =====================================================================
        # STEP 7: LOAD dim_order_reviews
        # =====================================================================
        print("\n--- Processing Step 7: dim_order_reviews ---")
        reviews_path = get_csv_path("reviews")
        print(f"Reading reviews from {reviews_path}...")
        df_reviews = pd.read_csv(reviews_path)
        source_counts["reviews"] = len(df_reviews)
        
        # Parse datetime columns to allow robust sorting
        df_reviews["review_creation_date"] = pd.to_datetime(df_reviews["review_creation_date"])
        df_reviews["review_answer_timestamp"] = pd.to_datetime(df_reviews["review_answer_timestamp"])
        
        # Sort so that the latest review per order is first
        df_reviews = df_reviews.sort_values(
            by=["order_id", "review_creation_date", "review_answer_timestamp"], 
            ascending=[True, False, False]
        )
        
        # Keep the most recent review per order_id
        df_reviews_dedup = df_reviews.drop_duplicates(subset=["order_id"], keep="first")
        print(f"Deduplicated reviews from {len(df_reviews)} to {len(df_reviews_dedup)} unique order reviews.")
        
        df_reviews_cleaned = clean_dataframe(df_reviews_dedup)
        
        # Re-format datetimes to strings
        df_reviews_cleaned["review_creation_date"] = df_reviews_cleaned["review_creation_date"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if x is not None else None)
        df_reviews_cleaned["review_answer_timestamp"] = df_reviews_cleaned["review_answer_timestamp"].apply(lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if x is not None else None)
        
        review_cols = [
            "order_id",
            "review_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp"
        ]
        
        review_records = list(df_reviews_cleaned[review_cols].itertuples(index=False, name=None))
        print(f"Loading {len(review_records)} rows into dim_order_reviews...")
        insert_query = """
            INSERT INTO dim_order_reviews (
                order_id, review_id, review_score, review_comment_title, 
                review_comment_message, review_creation_date, review_answer_timestamp
            ) VALUES %s
            ON CONFLICT (order_id) DO NOTHING;
        """
        execute_values(cur, insert_query, review_records, page_size=2000)
        conn.commit()
        print("dim_order_reviews loaded successfully.")

        # =====================================================================
        # STEP 8: LOAD fact_order_items
        # =====================================================================
        print("\n--- Processing Step 8: fact_order_items ---")
        items_path = get_csv_path("order_items")
        print(f"Reading order items from {items_path}...")
        df_items = pd.read_csv(items_path)
        source_counts["order_items"] = len(df_items)
        
        # Enrich fact_order_items by joining with df_orders
        print("Enriching order items with customer_id and purchase_date_key from orders...")
        df_items_enriched = pd.merge(
            df_items, 
            df_orders[["order_id", "customer_id", "order_purchase_timestamp"]], 
            on="order_id", 
            how="left"
        )
        
        # Identify and handle any bad data (missing order references)
        missing_orders_items = df_items_enriched[df_items_enriched["customer_id"].isnull()]
        if not missing_orders_items.empty:
            print(f"WARNING: Skipping {len(missing_orders_items)} order item rows that referenced non-existent orders.")
            df_items_enriched = df_items_enriched.dropna(subset=["customer_id"])
            
        # Parse timestamp and extract purchase_date_key (YYYYMMDD int)
        df_items_enriched["order_purchase_timestamp"] = pd.to_datetime(df_items_enriched["order_purchase_timestamp"])
        df_items_enriched["purchase_date_key"] = df_items_enriched["order_purchase_timestamp"].dt.strftime("%Y%m%d").astype(int)
        
        df_items_cleaned = clean_dataframe(df_items_enriched)
        
        item_cols = [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "customer_id",
            "purchase_date_key",
            "shipping_limit_date",
            "price",
            "freight_value"
        ]
        
        item_records = list(df_items_cleaned[item_cols].itertuples(index=False, name=None))
        print(f"Loading {len(item_records)} rows into fact_order_items...")
        insert_query = """
            INSERT INTO fact_order_items (
                order_id, order_item_id, product_id, seller_id, customer_id, 
                purchase_date_key, shipping_limit_date, price, freight_value
            ) VALUES %s
            ON CONFLICT (order_id, order_item_id) DO NOTHING;
        """
        execute_values(cur, insert_query, item_records, page_size=2000)
        conn.commit()
        print("fact_order_items loaded successfully.")

        # =====================================================================
        # STEP 9: LOAD fact_payments
        # =====================================================================
        print("\n--- Processing Step 9: fact_payments ---")
        pay_path = get_csv_path("payments")
        print(f"Reading payments from {pay_path}...")
        df_payments = pd.read_csv(pay_path)
        source_counts["payments"] = len(df_payments)
        
        # Enrich fact_payments by joining with df_orders
        print("Enriching payments with customer_id and purchase_date_key from orders...")
        df_payments_enriched = pd.merge(
            df_payments, 
            df_orders[["order_id", "customer_id", "order_purchase_timestamp"]], 
            on="order_id", 
            how="left"
        )
        
        # Identify and handle any bad data (missing order references)
        missing_orders_payments = df_payments_enriched[df_payments_enriched["customer_id"].isnull()]
        if not missing_orders_payments.empty:
            print(f"WARNING: Skipping {len(missing_orders_payments)} payment rows that referenced non-existent orders.")
            df_payments_enriched = df_payments_enriched.dropna(subset=["customer_id"])
            
        # Parse timestamp and extract purchase_date_key (YYYYMMDD int)
        df_payments_enriched["order_purchase_timestamp"] = pd.to_datetime(df_payments_enriched["order_purchase_timestamp"])
        df_payments_enriched["purchase_date_key"] = df_payments_enriched["order_purchase_timestamp"].dt.strftime("%Y%m%d").astype(int)
        
        df_payments_cleaned = clean_dataframe(df_payments_enriched)
        
        pay_cols = [
            "order_id",
            "payment_sequential",
            "customer_id",
            "purchase_date_key",
            "payment_type",
            "payment_installments",
            "payment_value"
        ]
        
        pay_records = list(df_payments_cleaned[pay_cols].itertuples(index=False, name=None))
        print(f"Loading {len(pay_records)} rows into fact_payments...")
        insert_query = """
            INSERT INTO fact_payments (
                order_id, payment_sequential, customer_id, purchase_date_key, 
                payment_type, payment_installments, payment_value
            ) VALUES %s
            ON CONFLICT (order_id, payment_sequential) DO NOTHING;
        """
        execute_values(cur, insert_query, pay_records, page_size=2000)
        conn.commit()
        print("fact_payments loaded successfully.")

        # =====================================================================
        # POST-ETL VERIFICATION REPORT
        # =====================================================================
        print("\n" + "=" * 60)
        print("POST-ETL DATA WAREHOUSE ROW COUNTS VS. SOURCE DATA")
        print("=" * 60)
        
        warehouse_tables = [
            "dim_date",
            "dim_geolocation",
            "dim_customer",
            "dim_seller",
            "dim_product",
            "dim_order",
            "dim_order_reviews",
            "fact_order_items",
            "fact_payments"
        ]
        
        print(f"{'Warehouse Table':<20} | {'Warehouse Row Count':<20} | {'Source CSV Row Count':<25}")
        print("-" * 72)
        
        for table in warehouse_tables:
            cur.execute(f"SELECT COUNT(*) FROM {table};")
            count = cur.fetchone()[0]
            
            # Map database table back to its main source count key
            source_key = None
            if table == "dim_customer":
                source_key = "customers"
            elif table == "dim_seller":
                source_key = "sellers"
            elif table == "dim_product":
                source_key = "products"
            elif table == "dim_order":
                source_key = "orders"
            elif table == "dim_order_reviews":
                source_key = "reviews"
            elif table == "fact_order_items":
                source_key = "order_items"
            elif table == "fact_payments":
                source_key = "payments"
            elif table == "dim_geolocation":
                source_key = "geolocation"
                
            source_count_str = str(source_counts[source_key]) if source_key else "Generated Range"
            print(f"{table:<20} | {count:<20} | {source_count_str:<25}")
            
        print("=" * 60)
        print("Expected discrepancies:")
        print("1. dim_geolocation: Source has 1,000,163 coords. Warehouse has ~19,000 unique zip code prefixes")
        print("   plus the missing placeholder prefixes.")
        print("2. dim_order_reviews: Source has 99,224 rows. Warehouse has 98,673 (deduplicated to one review per order_id).")
        print("3. fact tables: Must equal source item/payment counts.")
        print("=" * 60 + "\n")
        
    except Exception as e:
        print(f"ERROR OCCURRED IN ETL: {e}")
        conn.rollback()
        sys.exit(1)
    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    main()
