"""Read-only DuckDB access and parameterized BI queries for the dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "database" / "ecommerce_intelligence.duckdb"

REQUIRED_COLUMNS = {
    "fact_sales": {"date_key", "product_key", "customer_key", "seller_key", "geography_key", "status_key", "order_id", "quantity", "price", "freight_value", "revenue"},
    "fact_payment": {"date_key", "customer_key", "status_key", "order_id", "payment_type", "payment_value"},
    "fact_review": {"review_date_key", "customer_key", "status_key", "order_id", "review_score", "review_comment_message"},
    "dim_date": {"date_key", "full_date", "year", "month", "is_public_holiday"},
    "dim_product": {"product_key", "category_name", "category_name_english"},
    "dim_customer": {"customer_key", "customer_unique_id", "city", "state_code"},
    "dim_seller": {"seller_key", "seller_id", "city", "state_code"},
    "dim_geography": {"geography_key", "state_code"},
    "dim_order_status": {"status_key", "status_code"},
}


class DashboardDataError(RuntimeError):
    """Raised when the expected warehouse is missing or has a different schema."""


def connect_read_only() -> duckdb.DuckDBPyConnection:
    """Open the existing warehouse in read-only mode; never create a database."""
    if not DATABASE_PATH.is_file():
        raise DashboardDataError(f"DuckDB not found at {DATABASE_PATH}")
    try:
        return duckdb.connect(str(DATABASE_PATH), read_only=True)
    except duckdb.Error as exc:
        raise DashboardDataError(f"Cannot open DuckDB read-only: {exc}") from exc


def check_schema() -> None:
    """Verify physical tables and columns before issuing dashboard queries."""
    con = connect_read_only()
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        missing_tables = set(REQUIRED_COLUMNS) - tables
        if missing_tables:
            raise DashboardDataError(f"Required warehouse tables missing: {', '.join(sorted(missing_tables))}")
        for table, required in REQUIRED_COLUMNS.items():
            actual = {row[0] for row in con.execute(f"DESCRIBE {table}").fetchall()}
            missing = required - actual
            if missing:
                raise DashboardDataError(f"Columns missing from {table}: {', '.join(sorted(missing))}")
    finally:
        con.close()


def query_df(sql: str, params: list[Any] | tuple[Any, ...] = ()) -> pd.DataFrame:
    """Execute a parameterized SELECT against a short-lived read-only connection."""
    con = connect_read_only()
    try:
        return con.execute(sql, list(params)).fetchdf()
    except duckdb.Error as exc:
        raise DashboardDataError(f"Warehouse query failed: {exc}") from exc
    finally:
        con.close()


def date_bounds() -> tuple[Any, Any]:
    """Return the date span covering sales, payment-purchase and review dates."""
    frame = query_df("""SELECT MIN(full_date) first_date, MAX(full_date) last_date FROM (
      SELECT d.full_date FROM fact_sales f JOIN dim_date d USING(date_key)
      UNION ALL SELECT d.full_date FROM fact_payment p JOIN dim_date d USING(date_key)
      UNION ALL SELECT d.full_date FROM fact_review r JOIN dim_date d ON r.review_date_key=d.date_key
    ) all_dates""")
    if frame.empty or pd.isna(frame.iloc[0, 0]) or pd.isna(frame.iloc[0, 1]):
        raise DashboardDataError("No sales dates are available in fact_sales.")
    return frame.iloc[0, 0], frame.iloc[0, 1]


def filter_options() -> dict[str, list[str]]:
    """Read only valid selectable values from dimensions."""
    categories = query_df("SELECT DISTINCT COALESCE(NULLIF(category_name_english,''), NULLIF(category_name,''), 'Unknown') AS label FROM dim_product WHERE product_key <> 0 ORDER BY 1")
    statuses = query_df("SELECT status_code FROM dim_order_status WHERE status_key <> 0 AND status_code IS NOT NULL ORDER BY 1")
    states = query_df("SELECT DISTINCT CASE WHEN geography_key=0 OR state_code IS NULL OR state_code='Unknown' THEN 'Unknown' ELSE state_code END AS label FROM dim_geography ORDER BY 1")
    return {"categories": categories.label.astype(str).tolist(), "statuses": statuses.status_code.astype(str).tolist(), "states": states.label.astype(str).tolist()}


def _filtered_sales_cte(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    """Build one filtered sales-grain relation; all user values remain bound parameters."""
    predicates: list[str] = []
    params: list[Any] = []
    start, end = filters.get("start_date"), filters.get("end_date")
    if start is not None and end is not None:
        predicates.append("d.full_date BETWEEN ? AND ?")
        params.extend([start, end])
    categories = filters.get("categories") or []
    if categories:
        predicates.append("COALESCE(NULLIF(p.category_name_english,''), NULLIF(p.category_name,''), 'Unknown') IN (" + ",".join("?" for _ in categories) + ")")
        params.extend(categories)
    statuses = filters.get("statuses") or []
    if statuses:
        predicates.append("st.status_code IN (" + ",".join("?" for _ in statuses) + ")")
        params.extend(statuses)
    states = filters.get("states") or []
    if states:
        predicates.append("CASE WHEN g.geography_key=0 OR g.state_code IS NULL OR g.state_code='Unknown' THEN 'Unknown' ELSE g.state_code END IN (" + ",".join("?" for _ in states) + ")")
        params.extend(states)
    where = ("WHERE " + " AND ".join(predicates)) if predicates else ""
    cte = f"""WITH filtered_sales AS (
      SELECT f.sales_key, f.order_id, f.order_item_id, f.quantity, f.price, f.freight_value, f.revenue,
             f.date_key, f.product_key, f.customer_key, f.seller_key, f.geography_key, f.status_key,
             d.full_date, d.year AS sales_year, d.month AS sales_month, d.month_name,
             d.is_public_holiday, p.category_name, p.category_name_english,
             c.customer_unique_id, c.city AS customer_city, c.state_code AS customer_state,
             s.seller_id, s.city AS seller_city, s.state_code AS seller_state,
             CASE WHEN g.geography_key=0 OR g.state_code IS NULL OR g.state_code='Unknown' THEN 'Unknown' ELSE g.state_code END AS sales_state,
             st.status_code
      FROM fact_sales f
      JOIN dim_date d ON f.date_key=d.date_key
      JOIN dim_product p ON f.product_key=p.product_key
      JOIN dim_customer c ON f.customer_key=c.customer_key
      JOIN dim_seller s ON f.seller_key=s.seller_key
      JOIN dim_geography g ON f.geography_key=g.geography_key
      JOIN dim_order_status st ON f.status_key=st.status_key
      {where}
    )"""
    return cte, params


def sales_kpis(filters: dict[str, Any]) -> dict[str, Any]:
    cte, params = _filtered_sales_cte(filters)
    sql = cte + """ SELECT COUNT(DISTINCT order_id) AS total_orders, COALESCE(SUM(revenue),0) AS gross_revenue,
           COALESCE(SUM(revenue)/NULLIF(COUNT(DISTINCT order_id),0),0) AS average_order_value,
           COUNT(*) AS sales_rows
    FROM filtered_sales"""
    frame = query_df(sql, params)
    result = frame.iloc[0].to_dict()
    review_summary = query_df(_review_scope_sql(filters, "SELECT AVG(r.review_score) average_review_score, COUNT(*) review_rows", group=""), _review_scope_params(filters))
    result["average_review_score"] = review_summary.iloc[0].average_review_score
    result["review_rows"] = review_summary.iloc[0].review_rows
    return result


def monthly_sales(filters: dict[str, Any]) -> pd.DataFrame:
    cte, params = _filtered_sales_cte(filters)
    return query_df(cte + " SELECT sales_year, sales_month, MIN(month_name) month_name, SUM(revenue) gross_revenue, COUNT(*) order_items, COUNT(DISTINCT order_id) orders FROM filtered_sales GROUP BY 1,2 ORDER BY 1,2", params)


def revenue_by_category(filters: dict[str, Any], limit: int | None = None) -> pd.DataFrame:
    cte, params = _filtered_sales_cte(filters)
    suffix = f" LIMIT {int(limit)}" if limit else ""
    return query_df(cte + " SELECT COALESCE(NULLIF(category_name_english,''), NULLIF(category_name,''), 'Unknown') category, SUM(revenue) gross_revenue, COUNT(*) order_items FROM filtered_sales GROUP BY 1 ORDER BY gross_revenue DESC" + suffix, params)


def status_distribution(filters: dict[str, Any]) -> pd.DataFrame:
    cte, params = _filtered_sales_cte(filters)
    return query_df(cte + " SELECT status_code, COUNT(DISTINCT order_id) orders, SUM(revenue) gross_revenue FROM filtered_sales GROUP BY 1 ORDER BY orders DESC", params)


def customer_insights(filters: dict[str, Any]) -> pd.DataFrame:
    cte, params = _filtered_sales_cte(filters)
    return query_df(cte + """, customer_orders AS (
        SELECT customer_unique_id, COUNT(DISTINCT order_id) order_count, SUM(revenue) gross_spend
        FROM filtered_sales GROUP BY customer_unique_id
    ) SELECT CASE WHEN order_count=1 THEN '1 order' WHEN order_count=2 THEN '2 orders' WHEN order_count BETWEEN 3 AND 5 THEN '3–5 orders' ELSE '6+ orders' END purchase_frequency,
      COUNT(*) customers, SUM(gross_spend) gross_revenue FROM customer_orders GROUP BY 1
      ORDER BY MIN(order_count)""", params)


def seller_performance(filters: dict[str, Any]) -> pd.DataFrame:
    cte, params = _filtered_sales_cte(filters)
    return query_df(cte + " SELECT seller_id, seller_city, seller_state, SUM(revenue) gross_revenue, COUNT(*) order_items, COUNT(DISTINCT order_id) orders FROM filtered_sales GROUP BY 1,2,3 ORDER BY gross_revenue DESC LIMIT 15", params)


def review_distribution(filters: dict[str, Any]) -> pd.DataFrame:
    sql = _review_scope_sql(filters, "SELECT r.review_score, COUNT(*) review_records", group=" GROUP BY 1 ORDER BY 1")
    return query_df(sql, _review_scope_params(filters))


def payment_methods(filters: dict[str, Any]) -> pd.DataFrame:
    sql = _payment_scope_sql(filters, "SELECT COALESCE(NULLIF(p.payment_type,''),'Unknown') payment_type, COUNT(*) payment_records, SUM(p.payment_value) payment_value", group=" GROUP BY 1 ORDER BY payment_value DESC")
    return query_df(sql, _payment_scope_params(filters))


def geography_sales(filters: dict[str, Any]) -> pd.DataFrame:
    cte, params = _filtered_sales_cte(filters)
    return query_df(cte + " SELECT sales_state, SUM(revenue) gross_revenue, COUNT(*) sales_rows, COUNT(DISTINCT order_id) orders FROM filtered_sales GROUP BY 1 ORDER BY CASE WHEN sales_state='Unknown' THEN 1 ELSE 0 END, gross_revenue DESC", params)


def quality_indicators(filters: dict[str, Any]) -> dict[str, Any]:
    cte, params = _filtered_sales_cte(filters)
    review_cte_query = _review_scope_sql(filters, "SELECT COUNT(*) review_rows, COUNT(*) FILTER (WHERE r.review_comment_message IS NULL OR r.review_comment_message='') missing_review_text_rows", group="")
    review_summary = query_df(review_cte_query, _review_scope_params(filters)).iloc[0]
    sql = cte + """ SELECT (SELECT COUNT(*) FROM filtered_sales WHERE geography_key=0) unknown_geo_rows,
           (SELECT COUNT(*) FROM filtered_sales) sales_rows,
           (SELECT COUNT(*) FROM filtered_sales WHERE is_public_holiday IS NULL) holiday_unknown_rows,
           (SELECT COUNT(*) FROM filtered_sales) AS total_rows,
           (SELECT COUNT(*) FROM dim_product WHERE product_key<>0 AND category_name_english IS NULL) unmatched_product_translation_rows,
           (SELECT COUNT(*) FROM dim_product WHERE product_key<>0) products
    FROM (SELECT 1)"""
    row = query_df(sql, params).iloc[0].to_dict()
    row["review_rows"] = int(review_summary.review_rows)
    row["missing_review_text_rows"] = int(review_summary.missing_review_text_rows)
    row["geography_coverage_percent"] = 100 * (1 - row["unknown_geo_rows"] / row["sales_rows"]) if row["sales_rows"] else 0
    row["holiday_known_percent"] = 100 * (1 - row["holiday_unknown_rows"] / row["total_rows"]) if row["total_rows"] else 0
    row["review_missing_text_percent"] = 100 * row["missing_review_text_rows"] / row["review_rows"] if row["review_rows"] else 0
    return row


def _review_scope_sql(filters: dict[str, Any], select: str, group: str) -> str:
    """Query reviews at review grain; apply native date/status filters and optional sales cohort filters."""
    cte, _ = _filtered_sales_cte(filters)
    predicates: list[str] = []
    if filters.get("start_date") is not None and filters.get("end_date") is not None:
        predicates.append("d.full_date BETWEEN ? AND ?")
    if filters.get("statuses"):
        predicates.append("st.status_code IN (" + ",".join("?" for _ in filters["statuses"]) + ")")
    if filters.get("categories") or filters.get("states"):
        predicates.append("EXISTS (SELECT 1 FROM filtered_sales fs WHERE fs.order_id=r.order_id)")
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    return cte + f" {select} FROM fact_review r JOIN dim_date d ON r.review_date_key=d.date_key JOIN dim_order_status st ON r.status_key=st.status_key{where}{group}"


def _payment_scope_sql(filters: dict[str, Any], select: str, group: str) -> str:
    """Query payment records at payment grain without joining them to sales rows."""
    cte, _ = _filtered_sales_cte(filters)
    predicates: list[str] = []
    if filters.get("start_date") is not None and filters.get("end_date") is not None:
        predicates.append("d.full_date BETWEEN ? AND ?")
    if filters.get("statuses"):
        predicates.append("st.status_code IN (" + ",".join("?" for _ in filters["statuses"]) + ")")
    if filters.get("categories") or filters.get("states"):
        predicates.append("EXISTS (SELECT 1 FROM filtered_sales fs WHERE fs.order_id=p.order_id)")
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    return cte + f" {select} FROM fact_payment p JOIN dim_date d ON p.date_key=d.date_key JOIN dim_order_status st ON p.status_key=st.status_key{where}{group}"


def _scope_params(filters: dict[str, Any]) -> list[Any]:
    """Parameters for optional native date/status constraints after the sales CTE."""
    params: list[Any] = []
    if filters.get("start_date") is not None and filters.get("end_date") is not None:
        params.extend([filters["start_date"], filters["end_date"]])
    params.extend(filters.get("statuses") or [])
    return params


def _review_scope_params(filters: dict[str, Any]) -> list[Any]:
    _, cte_params = _filtered_sales_cte(filters)
    return cte_params + _scope_params(filters)


def _payment_scope_params(filters: dict[str, Any]) -> list[Any]:
    _, cte_params = _filtered_sales_cte(filters)
    return cte_params + _scope_params(filters)
