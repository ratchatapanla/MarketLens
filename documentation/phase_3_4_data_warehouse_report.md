# Phase 3.4 — Data Warehouse Implementation Report

## Design and source confirmation

- Source run: `20261218T131838383472Z_4f4eafa4` only; Phase 3.3 manifest status and validation were successful.
- Database: `database/ecommerce_intelligence.duckdb`; no prior database existed at build time. Type 1 dimensions only.
- Sales grain is `(order_id, order_item_id)`, payment grain is `(order_id, payment_sequential)`, and review grain is one loaded source row. No raw fact-to-fact join is used.
- `revenue = price + freight_value` is gross item-plus-freight revenue, **not profit**. `quantity=1` represents one source order-item row, not physical unit quantity.
- Sales date uses `order_purchase_timestamp`; customer geography drives sales by state; seller location remains on `dim_seller`.
- Ambiguous/unmatched geolocation maps to Unknown key `0`; no coordinates are guessed. Nager holiday applicability is loaded only for validated BR global holidays in 2018; outside 2018 `is_public_holiday` is NULL. IBGE remains state-level source metadata and is not joined to city/postal prefix.
- Documentation mismatch found: OLAP examples refer to `customer_city/customer_state` and `seller_city/seller_state`; dictionary defines `city/state_code`. Schema follows the dictionary; analytics query uses aliases to maintain the example output labels. No design file was changed.

## Table counts

| Table | Rows |
|---|---:|
| `dim_date` | 844 |
| `dim_product` | 32,952 |
| `dim_customer` | 99,442 |
| `dim_seller` | 3,096 |
| `dim_geography` | 1,193 |
| `dim_order_status` | 9 |
| `fact_sales` | 112,650 |
| `fact_payment` | 103,886 |
| `fact_review` | 99,224 |

## Fact grain reconciliation

| Fact | Phase 3.3 source rows | Warehouse rows | Delta |
|---|---:|---:|---:|
| fact_sales | 112,650 | 112,650 | 0 |
| fact_payment | 103,886 | 103,886 | 0 |
| fact_review | 99,224 | 99,224 | 0 |

## Validation

- Overall validation: **PASS**; errors: 0.
- All surrogate-key checks and foreign-key orphan checks passed; all six dimensions contain exactly one key-0 unknown member.
- Fact source grain uniqueness, quantity rule, revenue formula and safe order-level aggregate join checks passed.
- A deliberately naive direct join of all three facts produces 117,329 rows from 112,650 sales rows; this confirms that fact-to-fact joins multiply rows. No such join is used for measures. Preaggregating each fact by order before joining preserves the sales total.
- Sales rows assigned to Unknown Geography key 0: 112,372 (99.7532%), due to ambiguous or unmatched postal prefixes.
- API coverage metadata is in `warehouse_metadata`; IBGE population rows were deliberately not modeled because current star design has no supported state-population fact/table and no geographic join is authorized.

## OLAP query execution

| Business query | Status | Result rows |
|---|---|---:|
| `monthly_revenue_trend` | PASS | 24 |
| `top_product_categories` | PASS | 10 |
| `sales_by_customer_state` | PASS | 23 |
| `customer_purchasing_behavior` | PASS | 20 |
| `top_sellers_by_revenue` | PASS | 10 |
| `holiday_vs_non_holiday_sales` | PASS | 3 |
| `order_status_distribution` | PASS | 7 |
| `review_score_analysis` | PASS | 114 |

See `documentation/phase_3_4_warehouse_validation_report.json` for detailed counts, checks and query samples. Schema is in `sql/phase_3_4_schema.sql`; loader and validation code is in `src/warehouse/build_warehouse.py`.
