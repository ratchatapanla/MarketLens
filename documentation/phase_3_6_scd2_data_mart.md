# Phase 3.6 — SCD Type 2 and Data Mart

Run from the project root after the Phase 3.4 warehouse is available:

```powershell
python -m src.warehouse.phase_3_6_dimension_mart
```

## SCD Type 2

`dim_customer_scd2` records observed customer location versions with a surrogate
version key, `valid_from`, exclusive `valid_to`, `is_current`, and a version
number. A version begins on the first order date on which that location is
observed. These are observation intervals; the source does not provide exact
address-change timestamps. Same-day location conflicts are resolved
deterministically and are not presented as a verified chronology. Rows are
derived from loaded customer and order data; no customer history is fabricated.

The original `dim_customer` remains the Type 1 current snapshot used by the
existing star schema. `dim_customer_scd2` is the effective-dated history
dimension, linked to sales through `fact_sales_with_customer_history`. The
other dimensions remain Type 1: date and status are descriptive lookups;
product and seller sources provide one observed snapshot without reliable
change timestamps; geography is a source-derived postal-prefix lookup whose
ambiguous matches remain Unknown rather than guessed. The supplied snapshot
does not provide verified historical changes for these dimensions.

## Data Mart and aggregate

`mart_sales_detail` is a view grouped by date, product category, customer state,
and order status. It reports order-item rows, distinct orders, item value,
freight, and gross revenue. `agg_monthly_category_sales` is a persisted monthly
category aggregate. Re-running the command refreshes its rows from
`fact_sales`; the primary key is year, month, and category.

The script runs in a transaction and prints row counts, including how many
customers have multiple observed versions. Review that count and the
observation-date limitation before presenting SCD history as actual change
dates.

## Reconciliation evidence

Latest run against the supplied DuckDB warehouse:

| Check | Result |
|---|---:|
| Customer SCD2 versions | 95,662 |
| Customers with multiple observed versions | 235 |
| Sales rows without a matched customer version | 0 |
| `fact_sales` rows | 112,650 |
| Monthly category aggregate rows | 1,283 |
| Aggregate row-count reduction vs. `fact_sales` | 98.86% |
| `fact_sales` gross revenue | R$ 15,843,553.24 |
| Aggregate gross revenue | R$ 15,843,553.24 |
| Revenue difference | R$ 0.00 |
