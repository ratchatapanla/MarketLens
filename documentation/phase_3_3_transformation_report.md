# Phase 3.3 — Data Transformation Report

Run ID: `20261215T073005579896Z_2bf0ee9d`

Transformation manifest: `data/staging/phase_3_3_20261215T073005579896Z_2bf0ee9d/transformation_manifest.json`

Data quality report: `data/staging/phase_3_3_20261215T073005579896Z_2bf0ee9d/data_quality_report.csv`

Quarantine file: `data/quarantine/phase_3_3_20261215T073005579896Z_2bf0ee9d/quarantine_records.csv` (19,371 records)

Overall transformation status: **success**; output validation: **PASS**.

## Reconciliation

| Source / dataset | Source rows | Output rows | Delta |
|---|---:|---:|---:|
| `olist_customers_dataset.csv` | 99,441 | 99,441 | 0 |
| `olist_geolocation_dataset.csv` | 1,000,163 | 1,000,163 | 0 |
| `olist_order_items_dataset.csv` | 112,650 | 112,650 | 0 |
| `olist_order_payments_dataset.csv` | 103,886 | 103,886 | 0 |
| `olist_order_reviews_dataset.csv` | 99,224 | 99,224 | 0 |
| `olist_orders_dataset.csv` | 99,441 | 99,441 | 0 |
| `olist_products_dataset.csv` | 32,951 | 32,951 | 0 |
| `olist_sellers_dataset.csv` | 3,095 | 3,095 | 0 |
| `product_category_name_translation.csv` | 71 | 71 | 0 |
| `Nager.Date public holidays 2018` | 14 | 14 | 0 |
| `IBGE SIDRA population 2018 state-level` | 27 | 27 | 0 |

- Row reconciliation: **PASS**; rows dropped: **0**.
- Geolocation exact duplicate rows retained: 261,831.
- Quarantine reason counts: `{"ambiguous_geolocation_prefix": 17823, "invalid_timestamp_sequence": 1548}`.

## Transformation rules

- IDs and postal prefixes are read as strings; values are not padded. Source prefixes already stored numerically may have lost leading zeros before this phase.
- Timestamps are parsed with coercion; source nulls remain null. Invalid non-null values are quarantined and not imputed.
- Product category translation uses exact `product_category_name`; missing/unmatched labels remain visible with explicit status.
- Reviews with missing comments remain in the review-grain dataset.
- Order items, payments and reviews are saved independently. No payment/review join into sales was performed.
- Geolocation rows are retained. Prefixes with multiple distinct source location tuples have null resolved fields and status Unknown; no arbitrary coordinate is selected.
- IBGE stays at state/federative-unit level and is not joined to Olist city or postal prefix.
- Holiday coverage is limited to 2018; no other year is inferred.

## Chronology anomalies

- `chronology:order_approved_at_before_order_purchase_timestamp`: 0; timestamp values retained and offending order events quarantined.
- `chronology:order_delivered_carrier_date_before_order_purchase_timestamp`: 166; timestamp values retained and offending order events quarantined.
- `chronology:order_delivered_carrier_date_before_order_approved_at`: 1,359; timestamp values retained and offending order events quarantined.
- `chronology:order_delivered_customer_date_before_order_delivered_carrier_date`: 23; timestamp values retained and offending order events quarantined.

## Scope

No DuckDB database/table was created. Raw Olist and API files were read-only; no fact-to-fact joins were run. This report stops at Phase 3.3.
