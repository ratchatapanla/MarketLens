# Phase 3.3 — Final Read-Only Audit Report

Audit date: 2026-12-15 (Asia/Bangkok)
Audit scope: read-only inspection of Phase 3.3 logs, manifest, quality report, outputs, quarantine, source files, and tests. The only file written by the audit is this report.

## Overall result

- **PASS — Run identity and artifacts:** Latest terminal log, transformation manifest, quality report, processed output directory, and quarantine file all identify Run ID `20261215T073355990072Z_1ce903ec`.
- **PASS — Output count and row reconciliation:** Manifest lists 11 datasets; all 11 files exist and their actual CSV row counts match the manifest. All nine Olist source/output pairs reconcile with delta 0.
- **PASS — Quarantine count:** 19,371 records; reason counts reconcile exactly with manifest.
- **WARNING — Raw immutability evidence:** Current raw file sizes and SHA-256 checksums were read and recorded during this audit, but no pre-Phase 3.3 checksum baseline is present in the manifest/logs. Therefore unchanged contents cannot be proven by checksum comparison from this workspace evidence alone. Manifest's `raw_files_modified: false` and the earlier read-only process are consistent with no modifications, but are not a prior hash baseline.
- **PASS — Tests:** Latest read-only test run passed 8/8 tests.

## Run ID consistency and prior summary discrepancy

The latest log is `data/logs/etl_20261215_143355.log`. It reports the manifest and quality-report paths under `phase_3_3_20261215T073355990072Z_1ce903ec`, 11 outputs, 19,371 quarantine rows, and final `status=success`.

The manifest, `data_quality_report.csv`, `data/processed/phase_3_3_20261215T073355990072Z_1ce903ec/`, and `data/quarantine/phase_3_3_20261215T073355990072Z_1ce903ec/quarantine_records.csv` all belong to that same run. Manifest paths, output directory names, and the run-specific transformation report agree.

The previously summarized ID `20261215T073127096649Z_cf4e549d` is a distinct earlier run (its own log is `etl_20261215_143127.log` and its output/staging/quarantine folders exist). This is a run-reference mismatch between the earlier summary and the latest run, not an incorrect path inside the latest manifest. The correct Run ID for this final audit is **`20261215T073355990072Z_1ce903ec`**.

## Manifest output inventory

All entries below have actual row counts equal to the manifest and are stored under `data/processed/phase_3_3_20261215T073355990072Z_1ce903ec/`.

| Dataset | Rows | Output file | Source and source status |
|---|---:|---|---|
| Olist customers | 99,441 | `olist_customers_dataset.csv` | `data/raw/olist_customers_dataset.csv` — raw CSV |
| Olist geolocation | 1,000,163 | `olist_geolocation_dataset.csv` | `data/raw/olist_geolocation_dataset.csv` — raw CSV |
| Olist order items | 112,650 | `olist_order_items_dataset.csv` | `data/raw/olist_order_items_dataset.csv` — raw CSV |
| Olist order payments | 103,886 | `olist_order_payments_dataset.csv` | `data/raw/olist_order_payments_dataset.csv` — raw CSV |
| Olist order reviews | 99,224 | `olist_order_reviews_dataset.csv` | `data/raw/olist_order_reviews_dataset.csv` — raw CSV |
| Olist orders | 99,441 | `olist_orders_dataset.csv` | `data/raw/olist_orders_dataset.csv` — raw CSV |
| Olist products | 32,951 | `olist_products_dataset.csv` | `data/raw/olist_products_dataset.csv` — raw CSV |
| Olist sellers | 3,095 | `olist_sellers_dataset.csv` | `data/raw/olist_sellers_dataset.csv` — raw CSV |
| Product category translations | 71 | `product_category_name_translation.csv` | `data/raw/product_category_name_translation.csv` — raw CSV |
| Nager.Date public holidays 2018 | 14 | `public_holidays_2018.csv` | `data/raw/holidays/public_holidays_2018.json`; Phase 3.2 status `verified_existing`; API URL is the Nager v3 endpoint for BR/2018. Coverage is 2018 only. |
| IBGE SIDRA population 2018, state-level | 27 | `ibge_population_2018.csv` | `data/raw/ibge/ibge_population_2018.json`; Phase 3.2 status `verified_existing`; state-level source only. |

Manifest records `status=success`, `validation.passed=true`, `validation.error_count=0`, `checks.output_count=11`, and `checks.rows_dropped=0`. No DuckDB was created according to the manifest; database files were not part of the audit scope beyond checking that no Phase 3.3 database operation was logged.

## Quarantine and quality issue interpretation

The actual quarantine CSV has **19,371 rows** and zero exact duplicate full records. Counts by reason are:

| Reason | Quarantine records | Interpretation |
|---|---:|---|
| `ambiguous_geolocation_prefix` | 17,823 | Distinct ambiguous postal-prefix groups, one quarantine record per group. These groups cover 998,718 geolocation source rows, which remain in processed data; they are not 17,823 source rows. |
| `invalid_timestamp_sequence` | 1,548 | Chronology issue occurrences, one record for each violated timestamp rule on an order. This is not a count of unique orders. |

The 1,548 chronology occurrences comprise 166 carrier-before-purchase, 1,359 carrier-before-approval, and 23 customer-delivered-before-carrier issues. There are **1,382 unique order keys** in chronology quarantine; **166 orders have two chronology flags**, so occurrences exceed unique orders by 166. The quality report's per-rule counts and quarantine counts reconcile. The 0 approved-before-purchase count creates no quarantine records.

The geolocation quality metric `ambiguous_prefix_count=17,823` is a group count; `ambiguous_source_rows=998,718` is the affected source-row count. Exact duplicate geolocation source rows (261,831) were retained and are a separate metric, not additional quarantine reasons.

## Olist row reconciliation

| Raw source | Raw rows audited | Processed rows audited | Delta |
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

**PASS:** No record loss is indicated by direct raw/output row-count comparison. This is a row-count reconciliation, not a content-by-content semantic equivalence check; intended transformations change values and columns.

## Tests

Read-only command run during this audit:

```powershell
python -B -m unittest discover -s tests -p "test_phase_3_3_validation.py" -v
```

Result: **8 tests passed, 0 failed**. Coverage includes row reconciliation, ambiguous geolocation handling, 2018-only holiday scope, state-level IBGE scope, item/payment grain, chronology quarantine, postal-prefix text, and retention of reviews with missing comments. The test file was not modified.

## Raw file evidence

The 11 input files' current sizes match their Phase 3.3 manifest `file_size_bytes` values. SHA-256 checksums computed during this audit are:

| Raw input | Current SHA-256 |
|---|---|
| `olist_customers_dataset.csv` | `983a422239e1712ded753b3bf9ecf47dc73f144d306029dcfa99e70a226883d2` |
| `olist_geolocation_dataset.csv` | `b514f6fc991b9566aeba02aa5d67e2c3630f034b60a0e05aa0d082a3b66d88d6` |
| `olist_order_items_dataset.csv` | `0bc4d068c4fe38cbb01bd90e8746e3c613fe7b4baef75fab7b0e329701c3e279` |
| `olist_order_payments_dataset.csv` | `4f713964f2815dbbaa40b9488268c55aac3627bfce5aa96cf58d1f3616de3cc0` |
| `olist_order_reviews_dataset.csv` | `012b61c7593e34f51fa614efdf802b9c7056ce6aae5307ddb93236e7cfc797d7` |
| `olist_orders_dataset.csv` | `8df58ef3d2d7e9944010f7beecd9b75367f5588ec6e3c91cec19ae3345ef9ecf` |
| `olist_products_dataset.csv` | `3e6569628a17fbc75fd206ee357b59e20364b9afa90f5b6cd5b4d624c58aa9cc` |
| `olist_sellers_dataset.csv` | `1f643d2b950373b85735e7794b20986f528d7a000432e7c6f9bcbb44d0846a0e` |
| `product_category_name_translation.csv` | `a81f0d1f27b27e7293f761bc79e3ce8f348ee39c4b3ed3e49bde38f478586278` |
| `public_holidays_2018.json` | `8ff3d5605b180718243b6d5f00a25eb813793eae4f17d7a8ae1abb4864cf5748` |
| `ibge_population_2018.json` | `d1479e1654835f732a0c8c1b84dfcec17a49c92336fe6c2d62ca918fc17ed0a7` |

No pre-transformation hashes were found in the Phase 3.3 manifest or logs. The raw directory is not tracked by Git in this workspace (`git` metadata is unavailable at the project root), so Git history could not supply a baseline. These are current-state fingerprints for future comparison, not proof of prior equality.

## Files and mutation scope

Only this requested audit report was created. Raw, processed, staging, quarantine, manifest, and test files were inspected without modification. No database was created and Phase 3.4 was not started.
