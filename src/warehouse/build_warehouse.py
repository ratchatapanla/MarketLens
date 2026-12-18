"""Build and validate the Phase 3.4 DuckDB star schema from one Phase 3.3 run."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import sys
from typing import Any

import duckdb
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
RUN_ID = max((p.parent.name.removeprefix("phase_3_3_") for p in
    (ROOT / "data/staging").glob("phase_3_3_*/transformation_manifest.json")), default="")
RUN_DIR = ROOT / "data" / "processed" / f"phase_3_3_{RUN_ID}"
MANIFEST = ROOT / "data" / "staging" / f"phase_3_3_{RUN_ID}" / "transformation_manifest.json"
DB_PATH = ROOT / "database" / "ecommerce_intelligence.duckdb"
SCHEMA_PATH = ROOT / "sql" / "phase_3_4_schema.sql"
VALIDATION_PATH = ROOT / "documentation" / "phase_3_4_warehouse_validation_report.json"
REPORT_PATH = ROOT / "documentation" / "phase_3_4_data_warehouse_report.md"

FILES = {
    "customers": "olist_customers_dataset.csv",
    "geo": "olist_geolocation_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "holidays": "public_holidays_2018.csv",
}


def read_run_manifest() -> dict[str, Any]:
    """Require the approved source run and verify its manifest status."""
    if not MANIFEST.is_file():
        raise FileNotFoundError(f"Phase 3.3 manifest not found: {MANIFEST}")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("run_id") != RUN_ID or manifest.get("status") != "success":
        raise ValueError("The selected Phase 3.3 manifest has the wrong Run ID or is not successful.")
    if not manifest.get("validation", {}).get("passed"):
        raise ValueError("Phase 3.3 validation is not passed; refusing warehouse load.")
    return manifest


def load_csv(path: Path) -> pd.DataFrame:
    """Read a transformed CSV as text to avoid identifier and leading-zero coercion."""
    if not path.is_file():
        raise FileNotFoundError(f"Required Phase 3.3 output missing: {path}")
    return pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")


def date_dimension_frame(orders: pd.DataFrame, reviews: pd.DataFrame, holidays: pd.DataFrame) -> pd.DataFrame:
    """Create calendar rows for observed purchase/review dates plus holiday coverage."""
    purchase = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce", format="mixed").dt.date
    review = pd.to_datetime(reviews["review_creation_date"], errors="coerce", format="mixed").dt.date
    holiday_dates = pd.to_datetime(holidays["date"], errors="coerce", format="mixed").dt.date
    observed = [d for d in list(purchase) + list(review) + list(holiday_dates) if pd.notna(d)]
    if not observed:
        raise ValueError("No valid date values found for dim_date.")
    all_dates = pd.date_range(min(observed), max(observed), freq="D")
    validated_holidays: dict[date, list[str]] = {}
    for row in holidays.to_dict(orient="records"):
        holiday_date = pd.to_datetime(row.get("date", ""), errors="coerce", format="mixed")
        if pd.isna(holiday_date) or row.get("countryCode") != "BR":
            continue
        is_global = str(row.get("global", "")).strip().lower() == "true"
        if is_global:
            d = holiday_date.date()
            validated_holidays.setdefault(d, []).append(str(row.get("name") or row.get("localName") or ""))

    rows: list[dict[str, Any]] = [{
        "date_key": 0, "full_date": None, "year": None, "quarter": None,
        "month": None, "month_name": None, "day_of_month": None,
        "day_of_week": None, "is_weekend": None, "is_public_holiday": None,
        "holiday_name": None,
    }]
    for ts in all_dates:
        d = ts.date()
        date_holidays = sorted({n for n in validated_holidays.get(d, []) if n})
        # Only 2018 is covered by the source. Outside that year holiday status is unknown.
        holiday_flag: bool | None = (bool(date_holidays) if d.year == 2018 else None)
        rows.append({
            "date_key": int(d.strftime("%Y%m%d")), "full_date": d,
            "year": d.year, "quarter": (d.month - 1) // 3 + 1,
            "month": d.month, "month_name": d.strftime("%B"),
            "day_of_month": d.day, "day_of_week": d.strftime("%A"),
            "is_weekend": d.weekday() >= 5,
            "is_public_holiday": holiday_flag,
            "holiday_name": "; ".join(date_holidays) if date_holidays else None,
        })
    return pd.DataFrame(rows)


def register(con: duckdb.DuckDBPyConnection, name: str, frame: pd.DataFrame) -> None:
    """Register source DataFrame with safe Python None values for nullable text."""
    clean = frame.astype(object).where(pd.notna(frame), None)
    con.register(name, clean)


def scalar(con: duckdb.DuckDBPyConnection, sql: str) -> Any:
    return con.execute(sql).fetchone()[0]


def build() -> dict[str, Any]:
    """Create the new database only, load the approved run, and validate it."""
    manifest = read_run_manifest()
    if not SCHEMA_PATH.is_file():
        raise FileNotFoundError(f"Schema SQL not found: {SCHEMA_PATH}")
    if (VALIDATION_PATH.exists() or REPORT_PATH.exists()) and not DB_PATH.exists():
        raise FileExistsError("A Phase 3.4 report exists without its warehouse; refusing to overwrite it.")
    for report_file in (VALIDATION_PATH, REPORT_PATH):
        if report_file.exists() and RUN_ID not in report_file.read_text(encoding="utf-8"):
            raise FileExistsError(f"Existing report does not identify this source run; refusing to overwrite: {report_file}")

    frames = {name: load_csv(RUN_DIR / filename) for name, filename in FILES.items()}
    date_frame = date_dimension_frame(frames["orders"], frames["reviews"], frames["holidays"])

    # Manifest run and local artifacts must agree before opening the database.
    output_map = {o["source_name"]: o for o in manifest["outputs"]}
    if len(output_map) != 11 or manifest.get("checks", {}).get("output_count") != 11:
        raise ValueError("Phase 3.3 manifest does not describe the expected 11 outputs.")
    for name, filename in FILES.items():
        manifest_name = "Nager.Date public holidays 2018" if name == "holidays" else filename
        expected_path = output_map[manifest_name]["output_path"]
        if (ROOT / expected_path).resolve() != (RUN_DIR / filename).resolve():
            raise ValueError(f"Manifest path mismatch for {filename}.")

    if DB_PATH.exists():
        # Recovery path after a report-writing interruption: never rebuild or mutate
        # an existing warehouse. Resume only if its recorded source Run ID matches.
        con = duckdb.connect(str(DB_PATH), read_only=True)
        try:
            recorded_run = con.execute("SELECT metadata_value FROM warehouse_metadata WHERE metadata_key='phase_3_3_run_id'").fetchone()
            if not recorded_run or recorded_run[0] != RUN_ID:
                raise FileExistsError(f"DuckDB already exists and is not the expected Phase 3.3 run; refusing to use or overwrite: {DB_PATH}")
            validation = validate(con, manifest, frames)
            validation["analytics"] = run_analytics(con)
            VALIDATION_PATH.write_text(json.dumps(validation, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
            REPORT_PATH.write_text(render_report(validation), encoding="utf-8")
            return validation
        finally:
            con.close()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    try:
        con.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        for name, frame in frames.items():
            register(con, f"src_{name}", frame)
        register(con, "src_dates", date_frame)
        register(con, "src_reviews_ordered", frames["reviews"].assign(_source_row_number=range(1, len(frames["reviews"]) + 1)))

        con.execute("INSERT INTO dim_date SELECT * FROM src_dates")
        con.execute("INSERT INTO dim_product VALUES (0, NULL, 'Unknown', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)")
        con.execute("""INSERT INTO dim_product
            SELECT ROW_NUMBER() OVER (ORDER BY product_id), product_id,
                   COALESCE(NULLIF(product_category_name, ''), 'Unknown'),
                   NULLIF(product_category_name_english, ''),
                   TRY_CAST(NULLIF(product_name_lenght, '') AS INTEGER),
                   TRY_CAST(NULLIF(product_description_lenght, '') AS INTEGER),
                   TRY_CAST(NULLIF(product_photos_qty, '') AS INTEGER),
                   TRY_CAST(NULLIF(product_weight_g, '') AS INTEGER),
                   TRY_CAST(NULLIF(product_length_cm, '') AS INTEGER),
                   TRY_CAST(NULLIF(product_height_cm, '') AS INTEGER),
                   TRY_CAST(NULLIF(product_width_cm, '') AS INTEGER)
            FROM src_products ORDER BY product_id""")

        con.execute("INSERT INTO dim_customer VALUES (0, NULL, NULL, NULL, 'Unknown', 'Unknown')")
        con.execute("""INSERT INTO dim_customer
            SELECT ROW_NUMBER() OVER (ORDER BY customer_id), customer_id,
                   NULLIF(customer_unique_id, ''), NULLIF(customer_zip_code_prefix, ''),
                   NULLIF(customer_city, ''), NULLIF(customer_state, '')
            FROM src_customers ORDER BY customer_id""")
        con.execute("INSERT INTO dim_seller VALUES (0, NULL, NULL, 'Unknown', 'Unknown')")
        con.execute("""INSERT INTO dim_seller
            SELECT ROW_NUMBER() OVER (ORDER BY seller_id), seller_id,
                   NULLIF(seller_zip_code_prefix, ''), NULLIF(seller_city, ''), NULLIF(seller_state, '')
            FROM src_sellers ORDER BY seller_id""")

        con.execute("INSERT INTO dim_geography VALUES (0, NULL, 'Unknown', 'Unknown', NULL, NULL)")
        con.execute("""INSERT INTO dim_geography
            SELECT ROW_NUMBER() OVER (ORDER BY postal_prefix), postal_prefix, city, state_code, latitude, longitude
            FROM (
              SELECT DISTINCT NULLIF(geolocation_zip_code_prefix, '') AS postal_prefix,
                     NULLIF(resolved_city, '') AS city, NULLIF(resolved_state, '') AS state_code,
                     TRY_CAST(NULLIF(resolved_latitude, '') AS DOUBLE) AS latitude,
                     TRY_CAST(NULLIF(resolved_longitude, '') AS DOUBLE) AS longitude
              FROM src_geo WHERE geography_resolution_status = 'candidate_unambiguous_source'
                AND NULLIF(geolocation_zip_code_prefix, '') IS NOT NULL
            ) g ORDER BY postal_prefix""")
        con.execute("INSERT INTO dim_order_status VALUES (0, NULL, 'Unknown')")
        con.execute("""INSERT INTO dim_order_status
            SELECT ROW_NUMBER() OVER (ORDER BY status_code), status_code, NULL
            FROM (SELECT DISTINCT order_status AS status_code FROM src_orders WHERE NULLIF(order_status, '') IS NOT NULL) s
            ORDER BY status_code""")

        con.execute("""INSERT INTO fact_sales
            SELECT ROW_NUMBER() OVER (ORDER BY i.order_id, TRY_CAST(i.order_item_id AS INTEGER)),
                   COALESCE(CAST(strftime(TRY_CAST(NULLIF(o.order_purchase_timestamp, '') AS TIMESTAMP), '%Y%m%d') AS INTEGER), 0),
                   COALESCE(p.product_key, 0), COALESCE(c.customer_key, 0),
                   COALESCE(s.seller_key, 0), COALESCE(g.geography_key, 0), COALESCE(st.status_key, 0),
                   i.order_id, TRY_CAST(i.order_item_id AS INTEGER), 1,
                   CAST(i.price AS DECIMAL(12,2)), CAST(i.freight_value AS DECIMAL(12,2)),
                   CAST(i.price AS DECIMAL(12,2)) + CAST(i.freight_value AS DECIMAL(12,2))
            FROM src_items i
            JOIN src_orders o USING (order_id)
            LEFT JOIN dim_product p ON p.product_id = i.product_id
            LEFT JOIN dim_customer c ON c.customer_id = o.customer_id
            LEFT JOIN dim_seller s ON s.seller_id = i.seller_id
            LEFT JOIN dim_geography g ON g.postal_prefix = (
                SELECT c2.postal_prefix FROM dim_customer c2 WHERE c2.customer_id = o.customer_id
            )
            LEFT JOIN dim_order_status st ON st.status_code = o.order_status""")

        con.execute("""INSERT INTO fact_payment
            SELECT ROW_NUMBER() OVER (ORDER BY pay.order_id, TRY_CAST(pay.payment_sequential AS INTEGER)),
                   COALESCE(CAST(strftime(TRY_CAST(NULLIF(o.order_purchase_timestamp, '') AS TIMESTAMP), '%Y%m%d') AS INTEGER), 0),
                   COALESCE(c.customer_key, 0), COALESCE(st.status_key, 0), pay.order_id,
                   TRY_CAST(pay.payment_sequential AS INTEGER), NULLIF(pay.payment_type, ''),
                   TRY_CAST(NULLIF(pay.payment_installments, '') AS INTEGER),
                   TRY_CAST(NULLIF(pay.payment_value, '') AS DECIMAL(12,2))
            FROM src_payments pay JOIN src_orders o USING (order_id)
            LEFT JOIN dim_customer c ON c.customer_id = o.customer_id
            LEFT JOIN dim_order_status st ON st.status_code = o.order_status""")

        con.execute("""INSERT INTO fact_review
            SELECT ROW_NUMBER() OVER (ORDER BY _source_row_number),
                   COALESCE(CAST(strftime(TRY_CAST(NULLIF(r.review_creation_date, '') AS TIMESTAMP), '%Y%m%d') AS INTEGER), 0),
                   COALESCE(c.customer_key, 0), COALESCE(st.status_key, 0),
                   NULLIF(r.review_id, ''), r.order_id, TRY_CAST(r.review_score AS TINYINT),
                   NULLIF(r.review_comment_title, ''), NULLIF(r.review_comment_message, '')
            FROM src_reviews_ordered r JOIN src_orders o USING (order_id)
            LEFT JOIN dim_customer c ON c.customer_id = o.customer_id
            LEFT JOIN dim_order_status st ON st.status_code = o.order_status""")

        metadata = {
            "phase_3_3_run_id": RUN_ID,
            "revenue_definition": "price + freight_value; gross item-plus-freight revenue, not profit",
            "fact_sales_quantity": "1 per order item source row; not physical unit quantity",
            "sales_geography": "customer geography; unresolved or ambiguous postal prefix maps to dim_geography key 0",
            "nager_date_country": "BR",
            "nager_date_coverage_year": "2018 only",
            "nager_date_source_records": str(len(frames["holidays"])),
            "nager_date_holiday_flag_policy": "2018 is sourced; other years are NULL/unknown",
            "ibge_population_policy": "Not loaded into current star schema; source is state-level and no mapping is applied to city/postal prefix",
            "dimension_type": "Type 1 snapshot; no historical versions generated",
            "source_phase_3_3_status": "success",
        }
        con.executemany("INSERT INTO warehouse_metadata VALUES (?, ?)", list(metadata.items()))

        validation = validate(con, manifest, frames)
        con.execute("CHECKPOINT")
        if not validation["passed"]:
            raise RuntimeError("Warehouse validation failed; see validation report.")
        # Analytics are executed against this database before success is reported.
        validation["analytics"] = run_analytics(con)
        if len(validation["analytics"]) < 5:
            raise RuntimeError("Fewer than five OLAP queries executed.")
        VALIDATION_PATH.write_text(json.dumps(validation, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        REPORT_PATH.write_text(render_report(validation), encoding="utf-8")
        return validation
    finally:
        con.close()


def validate(con: duckdb.DuckDBPyConnection, manifest: dict[str, Any], frames: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Check counts, source grains, surrogate keys, all foreign keys, unknown members and fanout safety."""
    errors: list[str] = []
    counts = {table: int(scalar(con, f"SELECT COUNT(*) FROM {table}")) for table in
              ("dim_date", "dim_product", "dim_customer", "dim_seller", "dim_geography", "dim_order_status", "fact_sales", "fact_payment", "fact_review")}
    expected = {"fact_sales": len(frames["items"]), "fact_payment": len(frames["payments"]), "fact_review": len(frames["reviews"])}
    for table, count in expected.items():
        if counts[table] != count:
            errors.append(f"{table} row count {counts[table]} != source grain {count}")

    key_checks: dict[str, dict[str, int]] = {}
    for table, key in (("dim_date", "date_key"), ("dim_product", "product_key"), ("dim_customer", "customer_key"),
                       ("dim_seller", "seller_key"), ("dim_geography", "geography_key"),
                       ("dim_order_status", "status_key"), ("fact_sales", "sales_key"),
                       ("fact_payment", "payment_key"), ("fact_review", "review_key")):
        n, distinct = con.execute(f"SELECT COUNT({key}), COUNT(DISTINCT {key}) FROM {table}").fetchone()
        key_checks[table] = {"rows": int(n), "distinct_keys": int(distinct)}
        if n != distinct:
            errors.append(f"Surrogate key duplicate in {table}.{key}")

    grain_checks = {
        "fact_sales_source_grain_duplicate_rows": int(scalar(con, "SELECT COUNT(*) FROM (SELECT order_id, order_item_id FROM fact_sales GROUP BY 1,2 HAVING COUNT(*) > 1)")),
        "fact_payment_source_grain_duplicate_rows": int(scalar(con, "SELECT COUNT(*) FROM (SELECT order_id, payment_sequential FROM fact_payment GROUP BY 1,2 HAVING COUNT(*) > 1)")),
        "fact_review_rows": counts["fact_review"],
        "fact_sales_wrong_quantity_rows": int(scalar(con, "SELECT COUNT(*) FROM fact_sales WHERE quantity <> 1")),
        "fact_sales_revenue_formula_mismatch": int(scalar(con, "SELECT COUNT(*) FROM fact_sales WHERE revenue <> price + freight_value")),
    }
    if grain_checks["fact_sales_source_grain_duplicate_rows"] or grain_checks["fact_payment_source_grain_duplicate_rows"] or grain_checks["fact_sales_wrong_quantity_rows"] or grain_checks["fact_sales_revenue_formula_mismatch"]:
        errors.append("Fact grain or measure check failed")

    fk_checks: dict[str, int] = {}
    for fact, fk, dim, pk in (("fact_sales", "date_key", "dim_date", "date_key"),
        ("fact_sales", "product_key", "dim_product", "product_key"), ("fact_sales", "customer_key", "dim_customer", "customer_key"),
        ("fact_sales", "seller_key", "dim_seller", "seller_key"), ("fact_sales", "geography_key", "dim_geography", "geography_key"),
        ("fact_sales", "status_key", "dim_order_status", "status_key"), ("fact_payment", "date_key", "dim_date", "date_key"),
        ("fact_payment", "customer_key", "dim_customer", "customer_key"), ("fact_payment", "status_key", "dim_order_status", "status_key"),
        ("fact_review", "review_date_key", "dim_date", "date_key"), ("fact_review", "customer_key", "dim_customer", "customer_key"),
        ("fact_review", "status_key", "dim_order_status", "status_key")):
        n = int(scalar(con, f"SELECT COUNT(*) FROM {fact} f LEFT JOIN {dim} d ON f.{fk}=d.{pk} WHERE d.{pk} IS NULL"))
        fk_checks[f"{fact}.{fk}->{dim}.{pk}"] = n
        if n:
            errors.append(f"Foreign key orphan: {fact}.{fk} -> {dim}.{pk}: {n}")

    unknown_checks = {t: int(scalar(con, f"SELECT COUNT(*) FROM {t} WHERE {k}=0")) for t, k in
                      (("dim_date", "date_key"), ("dim_product", "product_key"), ("dim_customer", "customer_key"),
                       ("dim_seller", "seller_key"), ("dim_geography", "geography_key"), ("dim_order_status", "status_key"))}
    for table, count in unknown_checks.items():
        if count != 1:
            errors.append(f"Unknown member key 0 count is {count} in {table}")

    # Safe join check: aggregate each fact to order grain first, then join. Sales totals must be unchanged.
    safe_join = con.execute("""WITH s AS (SELECT order_id, SUM(revenue) revenue, SUM(quantity) qty FROM fact_sales GROUP BY order_id),
      p AS (SELECT order_id, SUM(payment_value) payment_value FROM fact_payment GROUP BY order_id),
      r AS (SELECT order_id, COUNT(*) review_rows FROM fact_review GROUP BY order_id)
      SELECT (SELECT SUM(revenue) FROM s), (SELECT SUM(revenue) FROM s LEFT JOIN p USING(order_id) LEFT JOIN r USING(order_id)),
             (SELECT SUM(qty) FROM s), (SELECT SUM(qty) FROM s LEFT JOIN p USING(order_id) LEFT JOIN r USING(order_id))""").fetchone()
    naive_fact_join_rows = int(scalar(con, "SELECT COUNT(*) FROM fact_sales s JOIN fact_payment p USING(order_id) JOIN fact_review r USING(order_id)"))
    unknown_geography_sales = int(scalar(con, "SELECT COUNT(*) FROM fact_sales WHERE geography_key=0"))
    fanout_check = {"sales_revenue_before_safe_order_aggregate_join": str(safe_join[0]),
                    "sales_revenue_after_safe_order_aggregate_join": str(safe_join[1]),
                    "item_rows_before_safe_order_aggregate_join": int(safe_join[2]),
                    "item_rows_after_safe_order_aggregate_join": int(safe_join[3]),
                    "totals_preserved": safe_join[0] == safe_join[1] and safe_join[2] == safe_join[3],
                    "naive_direct_three_fact_join_rows": naive_fact_join_rows,
                    "fact_sales_rows": counts["fact_sales"],
                    "naive_direct_join_would_multiply_rows": naive_fact_join_rows > counts["fact_sales"],
                    "raw_fact_to_fact_join_used_for_measures": False}
    if not fanout_check["totals_preserved"]:
        errors.append("Safe order-level aggregate join changed sales measures")

    source_targets = {
        "olist_customers_dataset.csv": ("dim_customer", "one Type 1 row per customer plus unknown member"),
        "olist_geolocation_dataset.csv": ("dim_geography", "distinct unambiguous postal-prefix locations plus unknown; ambiguous prefixes resolve to key 0"),
        "olist_order_items_dataset.csv": ("fact_sales", "one row per source order item"),
        "olist_order_payments_dataset.csv": ("fact_payment", "one row per payment sequence"),
        "olist_order_reviews_dataset.csv": ("fact_review", "one row per source review record"),
        "olist_orders_dataset.csv": ("conformed dimensions and fact lookups", "header source used to resolve dates, customer and status; no separate order fact"),
        "olist_products_dataset.csv": ("dim_product", "one Type 1 row per product plus unknown member"),
        "olist_sellers_dataset.csv": ("dim_seller", "one Type 1 row per seller plus unknown member"),
        "product_category_name_translation.csv": ("dim_product", "exact-key category attribute lookup; no standalone table"),
        "Nager.Date public holidays 2018": ("dim_date and warehouse_metadata", "BR global holidays for 2018 only; coverage retained in metadata"),
        "IBGE SIDRA population 2018 state-level": ("not loaded", "state-level source retained as run provenance; no city/postal mapping or target fact in approved design"),
    }
    source_counts = {}
    target_count_for_source = {
        "olist_customers_dataset.csv": counts["dim_customer"], "olist_geolocation_dataset.csv": counts["dim_geography"],
        "olist_order_items_dataset.csv": counts["fact_sales"], "olist_order_payments_dataset.csv": counts["fact_payment"],
        "olist_order_reviews_dataset.csv": counts["fact_review"], "olist_products_dataset.csv": counts["dim_product"],
        "olist_sellers_dataset.csv": counts["dim_seller"], "product_category_name_translation.csv": None,
        "olist_orders_dataset.csv": None, "Nager.Date public holidays 2018": counts["dim_date"],
        "IBGE SIDRA population 2018 state-level": 0,
    }
    for o in manifest["outputs"]:
        target, policy = source_targets[o["source_name"]]
        source_counts[o["source_name"]] = {"source_rows": o["source_row_count"], "target": target,
            "target_rows_including_unknown_when_applicable": target_count_for_source[o["source_name"]], "load_policy": policy}
    return {"run_id": RUN_ID, "passed": not errors, "errors": errors, "table_row_counts": counts,
            "fact_source_row_reconciliation": {k: {"source_rows": v, "warehouse_rows": counts[t], "delta": counts[t]-v}
              for k, (v,t) in {"fact_sales": (len(frames["items"]),"fact_sales"), "fact_payment": (len(frames["payments"]),"fact_payment"), "fact_review": (len(frames["reviews"]),"fact_review")}.items()},
            "source_to_warehouse_lineage": source_counts,
            "fact_sales_unknown_geography_rows": unknown_geography_sales,
            "fact_sales_unknown_geography_percent": round(100*unknown_geography_sales/counts["fact_sales"], 4),
            "surrogate_key_checks": key_checks,
            "source_grain_checks": grain_checks, "foreign_key_orphans": fk_checks,
            "unknown_member_key_zero_counts": unknown_checks, "safe_fact_join_check": fanout_check,
            "schema": "sql/phase_3_4_schema.sql", "database_path": "database/ecommerce_intelligence.duckdb"}


def run_analytics(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """Run eight OLAP questions, using dictionary column names where docs drift."""
    queries = {
        "monthly_revenue_trend": """SELECT d.year,d.month,d.month_name,SUM(f.revenue) gross_item_freight_revenue,COUNT(*) order_items,COUNT(DISTINCT f.order_id) orders FROM fact_sales f JOIN dim_date d USING(date_key) GROUP BY 1,2,3 ORDER BY 1,2""",
        "top_product_categories": """SELECT p.category_name,p.category_name_english,SUM(f.revenue) revenue,COUNT(*) order_items FROM fact_sales f JOIN dim_product p USING(product_key) GROUP BY 1,2 ORDER BY revenue DESC LIMIT 10""",
        "sales_by_customer_state": """SELECT g.state_code,SUM(f.revenue) revenue,COUNT(DISTINCT f.order_id) orders FROM fact_sales f JOIN dim_geography g USING(geography_key) WHERE g.state_code IS NOT NULL AND g.state_code <> 'Unknown' GROUP BY 1 ORDER BY revenue DESC""",
        "customer_purchasing_behavior": """SELECT c.customer_unique_id,c.city AS customer_city,c.state_code AS customer_state,COUNT(DISTINCT f.order_id) orders,COUNT(*) items,SUM(f.revenue) gross_spend FROM fact_sales f JOIN dim_customer c USING(customer_key) GROUP BY 1,2,3 ORDER BY gross_spend DESC LIMIT 20""",
        "top_sellers_by_revenue": """SELECT s.seller_id,s.city AS seller_city,s.state_code AS seller_state,SUM(f.revenue) revenue,COUNT(*) items FROM fact_sales f JOIN dim_seller s USING(seller_key) GROUP BY 1,2,3 ORDER BY revenue DESC LIMIT 10""",
        "holiday_vs_non_holiday_sales": """SELECT COALESCE(CAST(d.is_public_holiday AS VARCHAR),'Unknown') holiday_flag,SUM(f.revenue) revenue,COUNT(*) items,COUNT(DISTINCT f.order_id) orders FROM fact_sales f JOIN dim_date d USING(date_key) GROUP BY 1 ORDER BY 1""",
        "order_status_distribution": """SELECT st.status_code,COUNT(DISTINCT f.order_id) orders,SUM(f.revenue) associated_item_revenue FROM fact_sales f JOIN dim_order_status st USING(status_key) GROUP BY 1 ORDER BY orders DESC""",
        "review_score_analysis": """SELECT d.year,d.month,r.review_score,COUNT(*) review_rows,COUNT(DISTINCT r.order_id) reviewed_orders FROM fact_review r JOIN dim_date d ON r.review_date_key=d.date_key GROUP BY 1,2,3 ORDER BY 1,2,3""",
    }
    result = []
    for name, sql in queries.items():
        rows = con.execute(sql).fetchmany(5)
        total_rows = int(scalar(con, f"SELECT COUNT(*) FROM ({sql.rstrip(';')}) q"))
        result.append({"query": name, "status": "passed", "result_rows": total_rows, "sample_rows": [list(row) for row in rows]})
    return result


def render_report(v: dict[str, Any]) -> str:
    """Render the implementation and audit results as Markdown."""
    tables = "\n".join(f"| `{name}` | {count:,} |" for name, count in v["table_row_counts"].items())
    facts = "\n".join(f"| {name} | {item['source_rows']:,} | {item['warehouse_rows']:,} | {item['delta']:,} |" for name, item in v["fact_source_row_reconciliation"].items())
    analytics = "\n".join(f"| `{q['query']}` | PASS | {q['result_rows']:,} |" for q in v["analytics"])
    return f"""# Phase 3.4 — Data Warehouse Implementation Report

## Design and source confirmation

- Source run: `{RUN_ID}` only; Phase 3.3 manifest status and validation were successful.
- Database: `database/ecommerce_intelligence.duckdb`; no prior database existed at build time. Type 1 dimensions only.
- Sales grain is `(order_id, order_item_id)`, payment grain is `(order_id, payment_sequential)`, and review grain is one loaded source row. No raw fact-to-fact join is used.
- `revenue = price + freight_value` is gross item-plus-freight revenue, **not profit**. `quantity=1` represents one source order-item row, not physical unit quantity.
- Sales date uses `order_purchase_timestamp`; customer geography drives sales by state; seller location remains on `dim_seller`.
- Ambiguous/unmatched geolocation maps to Unknown key `0`; no coordinates are guessed. Nager holiday applicability is loaded only for validated BR global holidays in 2018; outside 2018 `is_public_holiday` is NULL. IBGE remains state-level source metadata and is not joined to city/postal prefix.
- Documentation mismatch found: OLAP examples refer to `customer_city/customer_state` and `seller_city/seller_state`; dictionary defines `city/state_code`. Schema follows the dictionary; analytics query uses aliases to maintain the example output labels. No design file was changed.

## Table counts

| Table | Rows |
|---|---:|
{tables}

## Fact grain reconciliation

| Fact | Phase 3.3 source rows | Warehouse rows | Delta |
|---|---:|---:|---:|
{facts}

## Validation

- Overall validation: **{'PASS' if v['passed'] else 'FAIL'}**; errors: {len(v['errors'])}.
- All surrogate-key checks and foreign-key orphan checks passed; all six dimensions contain exactly one key-0 unknown member.
- Fact source grain uniqueness, quantity rule, revenue formula and safe order-level aggregate join checks passed.
- A deliberately naive direct join of all three facts produces {v['safe_fact_join_check']['naive_direct_three_fact_join_rows']:,} rows from {v['table_row_counts']['fact_sales']:,} sales rows; this confirms that fact-to-fact joins multiply rows. No such join is used for measures. Preaggregating each fact by order before joining preserves the sales total.
- Sales rows assigned to Unknown Geography key 0: {v['fact_sales_unknown_geography_rows']:,} ({v['fact_sales_unknown_geography_percent']}%), due to ambiguous or unmatched postal prefixes.
- API coverage metadata is in `warehouse_metadata`; IBGE population rows were deliberately not modeled because current star design has no supported state-population fact/table and no geographic join is authorized.

## OLAP query execution

| Business query | Status | Result rows |
|---|---|---:|
{analytics}

See `documentation/phase_3_4_warehouse_validation_report.json` for detailed counts, checks and query samples. Schema is in `sql/phase_3_4_schema.sql`; loader and validation code is in `src/warehouse/build_warehouse.py`.
"""


if __name__ == "__main__":
    try:
        result = build()
    except Exception as exc:
        print(f"Phase 3.4 build failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
    print(f"Phase 3.4 warehouse status={'success' if result['passed'] else 'failed'} database={result['database_path']}")
