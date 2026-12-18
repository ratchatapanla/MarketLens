"""Project paths and source manifest for the ETL scaffold.

All paths are resolved from the project root, independent of the shell's
current directory. No source files are opened by importing this module.
"""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
QUARANTINE_DIR = PROJECT_ROOT / "data" / "quarantine"
LOG_DIR = PROJECT_ROOT / "data" / "logs"

OLIST_CSV_FILES = (
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
)

OLIST_EXPECTED_COLUMNS = {
    "olist_customers_dataset.csv": (
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
        "customer_city", "customer_state",
    ),
    "olist_geolocation_dataset.csv": (
        "geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng",
        "geolocation_city", "geolocation_state",
    ),
    "olist_order_items_dataset.csv": (
        "order_id", "order_item_id", "product_id", "seller_id",
        "shipping_limit_date", "price", "freight_value",
    ),
    "olist_order_payments_dataset.csv": (
        "order_id", "payment_sequential", "payment_type",
        "payment_installments", "payment_value",
    ),
    "olist_order_reviews_dataset.csv": (
        "review_id", "order_id", "review_score", "review_comment_title",
        "review_comment_message", "review_creation_date", "review_answer_timestamp",
    ),
    "olist_orders_dataset.csv": (
        "order_id", "customer_id", "order_status", "order_purchase_timestamp",
        "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ),
    "olist_products_dataset.csv": (
        "product_id", "product_category_name", "product_name_lenght",
        "product_description_lenght", "product_photos_qty", "product_weight_g",
        "product_length_cm", "product_height_cm", "product_width_cm",
    ),
    "olist_sellers_dataset.csv": (
        "seller_id", "seller_zip_code_prefix", "seller_city", "seller_state",
    ),
    "product_category_name_translation.csv": (
        "product_category_name", "product_category_name_english",
    ),
}

OLIST_STRING_COLUMNS = {
    "olist_customers_dataset.csv": (
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
    ),
    "olist_geolocation_dataset.csv": ("geolocation_zip_code_prefix",),
    "olist_order_items_dataset.csv": ("order_id", "product_id", "seller_id"),
    "olist_order_payments_dataset.csv": ("order_id",),
    "olist_order_reviews_dataset.csv": ("review_id", "order_id"),
    "olist_orders_dataset.csv": ("order_id", "customer_id"),
    "olist_products_dataset.csv": ("product_id",),
    "olist_sellers_dataset.csv": ("seller_id", "seller_zip_code_prefix"),
    "product_category_name_translation.csv": (),
}

NAGER_HOLIDAYS_URL = "https://date.nager.at/api/v3/PublicHolidays/2018/BR"
NAGER_HOLIDAYS_PATH = RAW_DATA_DIR / "holidays" / "public_holidays_2018.json"
IBGE_POPULATION_URL = "https://apisidra.ibge.gov.br/values/t/6579/n3/all/v/9324/p/2018"
IBGE_POPULATION_PATH = RAW_DATA_DIR / "ibge" / "ibge_population_2018.json"
EXTRACTION_MANIFEST_PATH = STAGING_DIR / "extraction_manifest.json"
PHASE_3_2_REPORT_PATH = PROJECT_ROOT / "documentation" / "phase_3_2_extraction_report.md"
PHASE_3_2_API_FIX_REPORT_PATH = PROJECT_ROOT / "documentation" / "phase_3_2_api_fix_report.md"
REQUEST_TIMEOUT_SECONDS = 30

