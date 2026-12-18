-- Phase 3.4 DuckDB Star Schema. Unknown dimension members use key 0.
CREATE TABLE dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date DATE UNIQUE,
    year SMALLINT,
    quarter TINYINT,
    month TINYINT,
    month_name VARCHAR,
    day_of_month TINYINT,
    day_of_week VARCHAR,
    is_weekend BOOLEAN,
    is_public_holiday BOOLEAN,
    holiday_name VARCHAR
);

CREATE TABLE dim_product (
    product_key BIGINT PRIMARY KEY,
    product_id VARCHAR UNIQUE,
    category_name VARCHAR,
    category_name_english VARCHAR,
    name_length INTEGER,
    description_length INTEGER,
    photos_qty INTEGER,
    weight_g INTEGER,
    length_cm INTEGER,
    height_cm INTEGER,
    width_cm INTEGER
);

CREATE TABLE dim_customer (
    customer_key BIGINT PRIMARY KEY,
    customer_id VARCHAR UNIQUE,
    customer_unique_id VARCHAR,
    postal_prefix VARCHAR,
    city VARCHAR,
    state_code VARCHAR
);

CREATE TABLE dim_seller (
    seller_key BIGINT PRIMARY KEY,
    seller_id VARCHAR UNIQUE,
    postal_prefix VARCHAR,
    city VARCHAR,
    state_code VARCHAR
);

CREATE TABLE dim_geography (
    geography_key BIGINT PRIMARY KEY,
    postal_prefix VARCHAR UNIQUE,
    city VARCHAR,
    state_code VARCHAR,
    latitude DOUBLE,
    longitude DOUBLE
);

CREATE TABLE dim_order_status (
    status_key BIGINT PRIMARY KEY,
    status_code VARCHAR UNIQUE,
    status_label VARCHAR
);

CREATE TABLE fact_sales (
    sales_key BIGINT PRIMARY KEY,
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    product_key BIGINT NOT NULL REFERENCES dim_product(product_key),
    customer_key BIGINT NOT NULL REFERENCES dim_customer(customer_key),
    seller_key BIGINT NOT NULL REFERENCES dim_seller(seller_key),
    geography_key BIGINT NOT NULL REFERENCES dim_geography(geography_key),
    status_key BIGINT NOT NULL REFERENCES dim_order_status(status_key),
    order_id VARCHAR NOT NULL,
    order_item_id INTEGER NOT NULL,
    quantity SMALLINT NOT NULL CHECK (quantity = 1),
    price DECIMAL(12,2) NOT NULL,
    freight_value DECIMAL(12,2) NOT NULL,
    revenue DECIMAL(12,2) NOT NULL,
    UNIQUE (order_id, order_item_id)
);

CREATE TABLE fact_payment (
    payment_key BIGINT PRIMARY KEY,
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    customer_key BIGINT NOT NULL REFERENCES dim_customer(customer_key),
    status_key BIGINT NOT NULL REFERENCES dim_order_status(status_key),
    order_id VARCHAR NOT NULL,
    payment_sequential INTEGER NOT NULL,
    payment_type VARCHAR,
    payment_installments INTEGER,
    payment_value DECIMAL(12,2),
    UNIQUE (order_id, payment_sequential)
);

CREATE TABLE fact_review (
    review_key BIGINT PRIMARY KEY,
    review_date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    customer_key BIGINT NOT NULL REFERENCES dim_customer(customer_key),
    status_key BIGINT NOT NULL REFERENCES dim_order_status(status_key),
    review_id VARCHAR,
    order_id VARCHAR NOT NULL,
    review_score TINYINT NOT NULL CHECK (review_score BETWEEN 1 AND 5),
    review_comment_title VARCHAR,
    review_comment_message VARCHAR
);

-- Supplemental lineage and coverage; IBGE state observations are deliberately
-- not loaded into a city/postal-level dimension or joined to customer rows.
CREATE TABLE warehouse_metadata (
    metadata_key VARCHAR PRIMARY KEY,
    metadata_value VARCHAR NOT NULL
);
