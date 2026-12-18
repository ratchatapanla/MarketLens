-- Executed by src/warehouse/phase_3_6_dimension_mart.py.
-- SCD2 dates mark observed order-date intervals for location snapshots.
-- mart_sales_detail is a grouped view; agg_monthly_category_sales is persisted.

CREATE TABLE IF NOT EXISTS dim_customer_scd2 (
    customer_version_key BIGINT PRIMARY KEY,
    customer_unique_id VARCHAR NOT NULL,
    postal_prefix VARCHAR,
    city VARCHAR,
    state_code VARCHAR,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    is_current BOOLEAN NOT NULL,
    version_number INTEGER NOT NULL,
    UNIQUE (customer_unique_id, version_number)
);

CREATE TABLE IF NOT EXISTS agg_monthly_category_sales (
    year SMALLINT NOT NULL,
    month TINYINT NOT NULL,
    category_name VARCHAR NOT NULL,
    order_item_rows BIGINT NOT NULL,
    orders BIGINT NOT NULL,
    gross_revenue DECIMAL(18,2) NOT NULL,
    refreshed_at TIMESTAMP NOT NULL,
    PRIMARY KEY (year, month, category_name)
);
