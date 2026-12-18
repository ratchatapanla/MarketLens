"""Add SCD Type 2 customer history and a sales Data Mart to the warehouse.

Run from the project root with ``python -m src.warehouse.phase_3_6_dimension_mart``.
SCD effective dates are inferred from the first observed order using each
customer location. They are observation dates, not claimed address-change dates.
"""

from __future__ import annotations

from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "database" / "ecommerce_intelligence.duckdb"


def apply(con: duckdb.DuckDBPyConnection) -> dict[str, int | float]:
    """Build SCD2 customer versions, a Data Mart view, and a refreshable aggregate."""
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("""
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
            )
        """)
        # Rebuild deterministically from observed customer/order/location data.
        # A new version is created only when an observed location changes.
        con.execute("DELETE FROM dim_customer_scd2")
        con.execute("""
            INSERT INTO dim_customer_scd2
            WITH observations AS (
                SELECT c.customer_unique_id, c.postal_prefix, c.city, c.state_code,
                       CAST(d.full_date AS DATE) AS observed_on
                FROM fact_sales f
                JOIN dim_customer c USING (customer_key)
                JOIN dim_date d USING (date_key)
                WHERE c.customer_unique_id IS NOT NULL AND d.full_date IS NOT NULL
                GROUP BY ALL
            ), daily AS (
                SELECT customer_unique_id, postal_prefix, city, state_code,
                       observed_on,
                       ROW_NUMBER() OVER (
                           PARTITION BY customer_unique_id, observed_on
                           ORDER BY postal_prefix, city, state_code
                       ) AS same_day_choice
                FROM observations
            ), ordered AS (
                SELECT customer_unique_id, postal_prefix, city, state_code, observed_on,
                       ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY observed_on) AS observation_number,
                       LAG(postal_prefix) OVER (PARTITION BY customer_unique_id ORDER BY observed_on) AS prior_postal,
                       LAG(city) OVER (PARTITION BY customer_unique_id ORDER BY observed_on) AS prior_city,
                       LAG(state_code) OVER (PARTITION BY customer_unique_id ORDER BY observed_on) AS prior_state
                FROM daily WHERE same_day_choice = 1
            ), changes AS (
                SELECT *, CASE WHEN observation_number = 1
                                    OR postal_prefix IS DISTINCT FROM prior_postal
                                    OR city IS DISTINCT FROM prior_city
                                    OR state_code IS DISTINCT FROM prior_state
                               THEN 1 ELSE 0 END AS changed
                FROM ordered
            ), starts AS (
                SELECT *, SUM(changed) OVER (
                           PARTITION BY customer_unique_id ORDER BY observed_on
                           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                       ) AS version_number
                FROM changes
            ), versions AS (
                SELECT customer_unique_id, postal_prefix, city, state_code,
                       CAST(MIN(observed_on) AS DATE) AS valid_from,
                       CAST(version_number AS INTEGER) AS version_number
                FROM starts WHERE changed = 1
                GROUP BY customer_unique_id, postal_prefix, city, state_code, version_number
            ), bounded AS (
                SELECT *, LEAD(valid_from) OVER (
                           PARTITION BY customer_unique_id ORDER BY valid_from
                       ) AS next_valid_from
                FROM versions
            )
            SELECT ROW_NUMBER() OVER (ORDER BY customer_unique_id, valid_from),
                   customer_unique_id, postal_prefix, city, state_code, valid_from,
                   COALESCE(next_valid_from, DATE '9999-12-31'),
                   next_valid_from IS NULL, version_number
            FROM bounded
        """)

        con.execute("""
            CREATE OR REPLACE VIEW fact_sales_with_customer_history AS
            SELECT f.*, v.customer_version_key
            FROM fact_sales f
            JOIN dim_customer c USING (customer_key)
            JOIN dim_date d USING (date_key)
            LEFT JOIN dim_customer_scd2 v
              ON v.customer_unique_id = c.customer_unique_id
             AND d.full_date >= v.valid_from
             AND d.full_date < v.valid_to
        """)

        con.execute("""
            CREATE OR REPLACE VIEW mart_sales_detail AS
            SELECT d.full_date, d.year, d.quarter, d.month, d.month_name,
                   p.category_name, p.category_name_english,
                   g.state_code AS customer_state, st.status_code,
                   COUNT(*) AS order_item_rows,
                   COUNT(DISTINCT f.order_id) AS orders,
                   SUM(f.quantity) AS source_item_rows,
                   SUM(f.price) AS item_value,
                   SUM(f.freight_value) AS freight_value,
                   SUM(f.revenue) AS gross_revenue
            FROM fact_sales f
            JOIN dim_date d USING (date_key)
            JOIN dim_product p USING (product_key)
            JOIN dim_geography g USING (geography_key)
            JOIN dim_order_status st USING (status_key)
            WHERE d.full_date IS NOT NULL
            GROUP BY ALL
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS agg_monthly_category_sales (
                year SMALLINT NOT NULL,
                month TINYINT NOT NULL,
                category_name VARCHAR NOT NULL,
                order_item_rows BIGINT NOT NULL,
                orders BIGINT NOT NULL,
                gross_revenue DECIMAL(18,2) NOT NULL,
                refreshed_at TIMESTAMP NOT NULL,
                PRIMARY KEY (year, month, category_name)
            )
        """)
        con.execute("DELETE FROM agg_monthly_category_sales")
        con.execute("""
            INSERT INTO agg_monthly_category_sales
            SELECT d.year, d.month, p.category_name,
                   COUNT(*)::BIGINT, COUNT(DISTINCT f.order_id)::BIGINT,
                   SUM(f.revenue)::DECIMAL(18,2), CURRENT_TIMESTAMP
            FROM fact_sales f
            JOIN dim_date d USING (date_key)
            JOIN dim_product p USING (product_key)
            WHERE d.full_date IS NOT NULL
            GROUP BY d.year, d.month, p.category_name
        """)
        counts = {
            "customer_scd2_versions": con.execute("SELECT COUNT(*) FROM dim_customer_scd2").fetchone()[0],
            "customer_scd2_multi_version_entities": con.execute(
                "SELECT COUNT(*) FROM (SELECT customer_unique_id FROM dim_customer_scd2 GROUP BY 1 HAVING COUNT(*) > 1)"
            ).fetchone()[0],
            "sales_rows_without_customer_version": con.execute(
                "SELECT COUNT(*) FROM fact_sales_with_customer_history WHERE customer_version_key IS NULL"
            ).fetchone()[0],
            "mart_sales_detail_rows": con.execute("SELECT COUNT(*) FROM mart_sales_detail").fetchone()[0],
            "aggregate_rows": con.execute("SELECT COUNT(*) FROM agg_monthly_category_sales").fetchone()[0],
            "aggregate_reduction_percent": con.execute("""
                SELECT ROUND(100.0 * (1 - (SELECT COUNT(*) FROM agg_monthly_category_sales)::DOUBLE /
                                           NULLIF((SELECT COUNT(*) FROM fact_sales)::DOUBLE, 0)), 2)
            """).fetchone()[0],
        }
        reconciliation = con.execute("""
            SELECT (SELECT COUNT(*) FROM fact_sales),
                   (SELECT COUNT(*) FROM agg_monthly_category_sales),
                   (SELECT COALESCE(SUM(revenue), 0) FROM fact_sales),
                   (SELECT COALESCE(SUM(gross_revenue), 0) FROM agg_monthly_category_sales)
        """).fetchone()
        counts["fact_sales_rows"] = reconciliation[0]
        counts["fact_sales_gross_revenue"] = float(reconciliation[2])
        counts["aggregate_gross_revenue"] = float(reconciliation[3])
        counts["aggregate_revenue_delta"] = float(reconciliation[3] - reconciliation[2])
        if reconciliation[2] != reconciliation[3]:
            raise ValueError("Aggregate gross revenue does not reconcile to fact_sales.")
        con.execute("COMMIT")
        return {
            key: (float(value) if isinstance(value, (float,)) else int(value))
            for key, value in counts.items()
        }
    except Exception:
        con.execute("ROLLBACK")
        raise


def main() -> None:
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Warehouse database not found: {DB_PATH}")
    with duckdb.connect(str(DB_PATH)) as con:
        counts = apply(con)
    for name, count in counts.items():
        if isinstance(count, float):
            print(f"{name}={count:,.2f}")
        else:
            print(f"{name}={count:,}")


if __name__ == "__main__":
    main()
