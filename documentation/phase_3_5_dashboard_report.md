# Phase 3.5 — Business Intelligence Dashboard Report

## Implementation

Created a Streamlit and Plotly dashboard with four pages: Executive Overview, Sales & Product Analytics, Customer & Seller Analytics, and Geography & Data Quality. UI styling uses a clean green and white marketplace palette with responsive Streamlit columns for desktop and tablet widths.

The dashboard opens `database/ecommerce_intelligence.duckdb` in read-only mode. It checks required tables and columns before querying. Query/data access is in `dashboard/data_access.py`, Plotly chart builders are in `dashboard/charts.py`, and the Streamlit entry point and UI are in `dashboard/app.py`.

Filters include date range, product category, order status, and customer state. User-selected filter values are bound through DuckDB `?` parameters. Date range behavior follows each fact's date semantics: sales and payment use order purchase date; reviews use review creation date. Payment/review filters by category or state use `EXISTS` against the filtered order scope. Payment and review remain at their own grains and are never joined directly to `fact_sales` measures.

## Dashboard semantics and data limits

- Gross Revenue is `price + freight_value`, the gross item-plus-shipping amount; it is not profit or net profit.
- `quantity = 1` means one source order-item row and does not claim one physical unit.
- Total Orders counts distinct orders represented by at least one `fact_sales` row. Orders without an item row are outside the sales fact and therefore outside this KPI.
- The full-warehouse sales geography baseline is **112,372 Unknown sales rows out of 112,650 (99.7532%)**. The dashboard reports Unknown separately, computes coverage from the selected filter, and labels the state chart as resolved customer states only. State totals are not presented as total sales.
- Nager.Date has 2018 coverage only. `dim_date.is_public_holiday` remains NULL outside 2018; the dashboard reports unknown holiday coverage.
- IBGE population remains unused by dashboard charts because the warehouse has only state-level API data and no approved mapping into city/postal geographies.
- OLAP documentation refers to `customer_city/customer_state` and `seller_city/seller_state`; physical columns are `dim_customer.city/state_code` and `dim_seller.city/state_code`. Queries use the physical schema names and aliases.

## KPI reconciliation against DuckDB SQL

Reference SQL was executed against the existing database using a read-only DuckDB connection. `python -B -m unittest discover -s tests -p "test_phase_3_5_dashboard_data.py" -v` compares the dashboard KPI query with direct SQL aggregations on `fact_sales` and `fact_review`.

| KPI | Dashboard result | Direct SQL reference | Result |
|---|---:|---:|---|
| Total Orders represented in sales | 98,666 | 98,666 | PASS |
| Gross Revenue | R$ 15,843,553.24 | R$ 15,843,553.24 | PASS |
| Average Order Value | R$ 160.577638 (shown R$ 160.58) | R$ 160.577638 | PASS |
| Average Review Score | 4.0864206 (shown 4.09 / 5) | 4.0864206 | PASS |

The review score is computed from `fact_review` separately. It is not joined to sales rows. For the unfiltered warehouse, the dashboard quality query also returned 112,372 unknown geography sales rows, 51,234 sales rows with unknown holiday flag, and 58,247 review records without comment text.

## Tests and UI verification

- Python compile check: passed for the dashboard modules and test file.
- Dashboard data/query tests: **5 passed, 0 failed**. Coverage includes KPI to SQL reconciliation, filter subsets (category, status and date), sales/payment/review row grains, all analytics query result shapes, and the 99.7532% unknown-geography baseline.
- Streamlit `AppTest` on the real entry point `dashboard/app.py`: **no uncaught exceptions**. Executive Overview rendered all four KPIs and one Plotly chart. Category filter `agro_industry_and_commerce` changed Total Orders from 98,666 to 182. Sales & Product Analytics rendered 3 charts, Customer & Seller Analytics rendered 4, and Geography & Data Quality rendered 2 charts plus quality metrics.
- AppTest initially stalled inside Windows asyncio socket creation when run in the restricted sandbox. It completed successfully when run in the approved execution context outside the sandbox; no application code workaround or database change was needed.
- Screen-level visual inspection at desktop and tablet resolutions was not performed in AppTest. The layout uses Streamlit responsive columns; visual polish at target screen widths can be reviewed when opening the app in a browser.
- Installed/imported versions in the current environment: Streamlit 1.68.0, Plotly 6.9.0, DuckDB 2.0.1, Pandas 3.0.3.

## Files

- `dashboard/app.py` — Streamlit pages, filters, KPI and chart layout, loading/error/empty states.
- `dashboard/data_access.py` — read-only DuckDB connection, schema checks, parameterized SQL.
- `dashboard/charts.py` — Plotly visualizations.
- `dashboard/styles.py` — organic marketplace theme.
- `requirements-dashboard.txt` — dashboard and data access dependencies.
- `tests/test_phase_3_5_dashboard_data.py` — read-only DuckDB integration tests.

## Install and run

From the project root in PowerShell:

```powershell
python -m pip install -r requirements-dashboard.txt
python -m streamlit run dashboard/app.py
```

The app uses the existing `database/ecommerce_intelligence.duckdb`; it does not create or update a database. No Raw, Processed, or Staging files were changed. No Phase 4 or deployment work was started.
