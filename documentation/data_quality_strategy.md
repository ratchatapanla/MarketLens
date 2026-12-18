# Data Quality Strategy — Phase 2

Policy: raw CSVs remain immutable. Apply any downstream handling in a future staging/ETL layer with source lineage, rule version, and auditable reject reasons. The recommendations below do not authorize edits to source files.

| Issue / Phase 1 evidence | Action | Rationale and future rule |
|---|---|---|
| Geolocation has 1,000,163 rows, including 261,831 exact duplicate rows; no PK asserted | **Keep raw; Transform with a deterministic, documented deduplication only in a derived lookup** | Exact duplicate collapse may be safe for lookup use but retain counts/lineage. For multiple different coordinates/cities per prefix, do not pick an arbitrary row; quarantine ambiguous mappings or use only validated state/city attributes. Validate prefix-level conflicts before use. |
| Review title missing 87,656 (88.3415%); message missing 58,247 (58.7025%) | **Keep** review row; **Transform** null comment to NULL (not empty, “no comment”, or fabricated text) | Text is optional and absent comments do not invalidate score/review row. Use `fact_review`; do not exclude these reviews. |
| Order approved timestamp missing 160; carrier timestamp missing 1,783; delivered timestamp missing 2,965 | **Keep** order and item facts; map optional dates to NULL/unknown date key where used | Missing may correspond to order lifecycle/status. Do not infer timestamps from other events. Purchase timestamp itself has no missing values in this snapshot. |
| 166 carrier timestamps earlier than purchase; 23 customer-delivered timestamps earlier than carrier | **Quarantine** chronology exception records in a future quality output; **Keep** sales facts with an exception flag | Do not swap or repair timestamps. The bad sequence concerns fulfillment chronology, not proof that the order-item sale is invalid. Exclude only from a metric that explicitly requires valid fulfillment durations, and report the excluded count. |
| Product category missing for 610 products (1.8512%) | **Keep** products/items; **Transform** to unknown category member | Do not invent category or exclude sales. Translation join is on `product_category_name`; missing or unmatched translations retain original category and have NULL English label. |
| Customer/seller geography cannot resolve confidently from postal prefix | **Keep** sales; **Transform** to geography unknown member; **Quarantine** unresolved crosswalk rows for review | Olist geolocation has repeated/multiple records per prefix. Customer/seller source city/state are not proof of exact coordinates. Never geocode or infer a municipality without an authoritative mapping. |
| Numeric anomaly scan: negative price/freight/payment and invalid review score/ordinal flags all 0 in Phase 1 | **Keep** current values; future pipeline should **Quarantine** new violations | Add checks at each load; do not silently coerce or drop rows. |

## Known modeling risks

- Geolocation prefix is not a declared unique key. Preserve unresolved cases and test conflicts across state/city/coordinates.
- `customer_unique_id` is a customer grouping identifier and may occur on multiple customer rows; it is not the order-to-customer join key.
- CSV foreign-key checks passed for tested relationships in this snapshot only. Maintain orphan checks on every load.
- Estimated delivery can be earlier than actual delivery by design and is not part of the invalid actual-event sequence rule.
- All amounts are source values. `price + freight_value` is gross item-plus-freight value, not net profit.

## Suggested disposition logging

For each derived transform, record source file, source row/natural key, rule ID/version, disposition (`KEEP`, `TRANSFORM`, `QUARANTINE`, `EXCLUDE`), original values, and reason. Any exclusion must be scoped to a named analysis rule rather than deleting source data.
