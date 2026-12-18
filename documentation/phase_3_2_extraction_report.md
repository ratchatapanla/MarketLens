# Phase 3.2 — Extraction Report

Extraction manifest: `data/staging/extraction_manifest.json`

## Olist CSV

| File | Status | Rows | Columns | Bytes | Error |
|---|---|---:|---:|---:|---|
| `olist_customers_dataset.csv` | success | 99441 | 5 | 9033957 | — |
| `olist_geolocation_dataset.csv` | success | 1000163 | 5 | 61273883 | — |
| `olist_order_items_dataset.csv` | success | 112650 | 7 | 15438671 | — |
| `olist_order_payments_dataset.csv` | success | 103886 | 5 | 5777138 | — |
| `olist_order_reviews_dataset.csv` | success | 99224 | 7 | 14451670 | — |
| `olist_orders_dataset.csv` | success | 99441 | 8 | 17654914 | — |
| `olist_products_dataset.csv` | success | 32951 | 9 | 2379446 | — |
| `olist_sellers_dataset.csv` | success | 3095 | 4 | 174703 | — |
| `product_category_name_translation.csv` | success | 71 | 2 | 2613 | — |

## APIs

| Source | Status | Records | Bytes | Details / Error |
|---|---|---:|---:|---|
| Nager.Date public holidays 2018 | error | — | — | HTTP 400: year: The specified year '2018' is not supported. |
| IBGE SIDRA estimated population 2018 (n3) | error | — | — | Destination already exists; it was not overwritten. Choose another path or archive it before retrying. |

## Notes

- CSV extraction validates the expected headers, reads with Pandas, and records counts only; source CSVs remain unchanged.
- Postal prefixes and ID columns are read as strings to preserve their source text representation.
- API response files are saved as the original response bytes only after a successful status and JSON/schema check. Existing targets are never overwritten.
- No transformations, joins, deduplication, or DuckDB operations were performed.
- Nager.Date returned an error for the requested 2018 endpoint; no holiday data was substituted or fabricated.
- Sources with errors: 2. See manifest error_message fields and the run log for details.
