# Phase 2 — Star Schema Design

## Source review and evidence

Design reviewed the Phase 1 inventory, quality report, summary, and all nine CSV headers. The sources contain 99,441 customers, 1,000,163 geolocation rows, 112,650 order-item rows, 103,886 payment rows, 99,224 review rows, 99,441 order headers, 32,951 products, 3,095 sellers, and 71 category translations.

Phase 1 found zero nulls or duplicate candidate-key rows for `customer_id`, `order_id`, `product_id`, `seller_id`, `(order_id, order_item_id)`, `(order_id, payment_sequential)`, and `product_category_name`. These are evidence-backed candidate keys in this snapshot, not source-enforced constraints. `review_id` and geolocation have no asserted unique key. The exact source columns are recorded in `source_inventory.csv`.

## Grain and model

### `fact_sales`

**Grain: one row per source order item** (`order_id`, `order_item_id`). The Phase 1 composite candidate key had no duplicate or null rows. `quantity` is always 1 per row because the item source has no separate quantity field; it must not be interpreted as units aggregated within one item row.

`revenue = price + freight_value`, at item grain. This is gross item-plus-shipping value represented in the source, **not net profit**: costs, discounts outside these source columns, refunds, and other accounting adjustments are not modeled. Aggregate revenue by summing item rows. Do not join payment or review rows into this fact before aggregation because both have order-level multirow grains.

`date_key` represents the order purchase date (role-playing date dimension); timestamp remains available only in the order source and should not be silently confused with delivery dates. One `geography_key` represents customer geography for sales-by-state analysis. Seller location remains on `dim_seller`; a seller-state analysis groups through that dimension. Unknown dimension members use surrogate key `0`, with descriptive attributes marked `Unknown`/NULL as appropriate; do not create fake business IDs.

### Dimensions

- **`dim_date`** — one row per calendar date; integer `YYYYMMDD` key. Include calendar year, quarter, month, month name, day, weekday, weekend and holiday attributes. Holiday attributes are supplemental and source/version aware. Unknown date member: key `0`.
- **`dim_product`** — one row per Olist `product_id`; surrogate key and source product attributes, plus optional English category from the translation CSV. Missing category maps to unknown category; it does not justify dropping a product.
- **`dim_customer`** — one row per `customer_id` (order-level customer identity); preserve `customer_unique_id` as a grouping attribute. These represent different identity concepts. Customer changes/SCD history are not evidenced; initial design is Type 1/current snapshot.
- **`dim_seller`** — one row per Olist `seller_id`, with seller postal prefix, city, state.
- **`dim_geography`** — one row per resolved customer postal-prefix/city/state geographic member. Preserve postal prefix as text in the warehouse. Include latitude/longitude only when source resolution is unambiguous and validated. Geolocation source is many rows per prefix and contains 261,831 exact duplicate rows; no arbitrary first-row selection.
- **`dim_order_status`** — one row per observed source `order_status` code and human-readable label where verified. Unknown key `0`; do not invent new status values.

### SCD policy by dimension

The baseline snapshot dimensions use Type 1 where the source does not provide
verified attribute-change history. The Phase 3.6 extension adds a separate
Type 2 customer location history dimension rather than changing the existing
`dim_customer` key structure used by the Phase 3.4 facts.

| Dimension | SCD type | Reason |
|---|---|---|
| `dim_date` | Type 1 | Calendar attributes are descriptive; sourced holiday flags can be corrected in place, and historical versions are not needed for the stated business questions. |
| `dim_product` | Type 1 | The supplied product file is a single snapshot with no effective dates or product-change history. |
| `dim_customer` | Type 1 snapshot | Retained for compatibility with the Phase 3.4 fact foreign key and source customer identifier. |
| `dim_customer_scd2` | Type 2 | Preserves observed customer location versions by `customer_unique_id`; effective dates are first observed order dates, not verified move dates. |
| `dim_seller` | Type 1 | The supplied seller file is a single snapshot without change timestamps. |
| `dim_geography` | Type 1 | Postal-prefix lookup is derived from source observations; ambiguous geography remains Unknown, and verified historical boundary data is absent. |
| `dim_order_status` | Type 1 | Status codes and labels are lookup descriptions; order lifecycle is represented on order facts, not as dimension history. |

`fact_sales_with_customer_history` resolves each sales row to the customer
location version whose observation interval contains the purchase date. Since
the source has no exact address-change dates, interpret these intervals as
observed history only.

All dimensions use warehouse-generated `BIGINT` surrogate keys except `dim_date` (`INTEGER`, YYYYMMDD) and unknown member key `0`. Dimension natural/source keys remain as attributes and are not substituted for surrogate joins in the fact.

## Relationships

`fact_sales` joins many-to-one to date, product, customer, seller, customer geography and order status. Source relationships were checked with zero orphans for item→order/product/seller, payment→order, review→order and order→customer in Phase 1. These are observed relationships in the downloaded snapshot; CSV files do not enforce relational constraints.

The mapping from customer/seller postal prefix to geolocation is not a safe one-to-one foreign key. Customer and seller city/state are better available source attributes; geography resolution must retain an unresolved/unknown member when a verified postal-prefix match cannot be made. `customer_unique_id` can group multiple `customer_id` values and is not the order FK.

## Additional facts

- **`fact_payment` (recommended)** — one row per `(order_id, payment_sequential)` payment record. This candidate key had no duplicates/nulls in Phase 1. Keep payment measures at payment grain; do not distribute payment value across item rows without an explicit allocation rule.
- **`fact_review` (recommended, source-row grain)** — one row per review source record. Use a warehouse surrogate key because no uniqueness guarantee for `review_id` was established. Retain `review_id` as a degenerate source identifier, not a proven PK. Resolve customer/status through order header; the review has no product/seller key. Review comments are descriptive nullable attributes, not measures.

## API source feasibility

Nager.Date holidays belong to `dim_date`; the API returns date, country code, global scope and optional subdivision codes. National/global holidays can be flagged by date after retrieval and validation. Regional holiday matching requires a verified mapping between API subdivision identifiers and Olist two-letter `*_state`; no such mapping is supplied by the Olist CSVs. Keep regionally unmatched holidays unresolved; never label them as applicable based on similar names alone. [Nager.Date API repository](https://github.com/nager/Nager.Date/blob/main/doc/examples/rest-api.md)

The Olist postal-prefix columns are numeric in the source, so a leading zero may already have been lost. Casting to `VARCHAR` downstream prevents further loss but does not recover it; do not pad prefixes unless an authoritative rule validates the width.

IBGE population is a geographic attribute, most naturally attached to `dim_geography` at municipality + reference year grain. Olist has city name, state abbreviation and postal prefix, but no IBGE municipality code; names can be ambiguous, and city/state labels alone do not prove identity. The API population is time-dependent, while the geography dimension is otherwise a place dimension. Recommended future design is a separate municipality-year population snapshot/fact or effective-dated geography attribute; do not place a single timeless population value in `dim_geography`. Only load after deterministic municipality-code crosswalk and reference-year selection are agreed. [IBGE locality API documentation](https://servicodados.ibge.gov.br/api/docs/localidades)

## DuckDB conventions and assumptions

Use `BIGINT` for generated surrogate keys and counts; `INTEGER` for date keys and small ordinal fields; `VARCHAR` for identifiers and postal prefixes; `DATE` for calendar dates; `TIMESTAMP` for source timestamps; `DECIMAL(12,2)` for monetary amounts; `DOUBLE` for coordinates; `BOOLEAN` for flags. Use `DECIMAL` arithmetic for revenue. The schema is a design only: no tables, migrations, or ETL were created in Phase 2.

Assumptions requiring approval: purchase timestamp is the sales date; customer location is the primary sales geography; one order-item row represents quantity 1; unknown member is key 0; Type 1 dimensions are sufficient for this historical snapshot. Confirm all before Phase 3.
