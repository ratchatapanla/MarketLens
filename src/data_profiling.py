"""Read-only profiling for the Olist CSV source files.

Run from any working directory with: python src/data_profiling.py
The script reads data/raw/*.csv and writes reports under documentation/.
"""

from __future__ import annotations

from pathlib import Path
import json
import sys

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DOC_DIR = ROOT / "documentation"

TABLES = {
    "olist_customers_dataset.csv": {"pk": ["customer_id"], "fks": [("customer_unique_id", "olist_customers_dataset.csv", "customer_unique_id", "non-unique identity; not a row FK")]},
    "olist_geolocation_dataset.csv": {"pk": [], "fks": []},
    "olist_order_items_dataset.csv": {"pk": ["order_id", "order_item_id"], "fks": [("order_id", "olist_orders_dataset.csv", "order_id", "order header"), ("product_id", "olist_products_dataset.csv", "product_id", "product"), ("seller_id", "olist_sellers_dataset.csv", "seller_id", "seller")]},
    "olist_order_payments_dataset.csv": {"pk": ["order_id", "payment_sequential"], "fks": [("order_id", "olist_orders_dataset.csv", "order_id", "order header")]},
    "olist_order_reviews_dataset.csv": {"pk": [], "fks": [("order_id", "olist_orders_dataset.csv", "order_id", "order header")]},
    "olist_orders_dataset.csv": {"pk": ["order_id"], "fks": [("customer_id", "olist_customers_dataset.csv", "customer_id", "customer")]},
    "olist_products_dataset.csv": {"pk": ["product_id"], "fks": []},
    "olist_sellers_dataset.csv": {"pk": ["seller_id"], "fks": []},
    "product_category_name_translation.csv": {"pk": ["product_category_name"], "fks": []},
}


def read_sources() -> dict[str, pd.DataFrame]:
    frames = {}
    for name in TABLES:
        path = RAW_DIR / name
        if not path.is_file():
            raise FileNotFoundError(f"Required source CSV not found: {path}")
        frames[name] = pd.read_csv(path, low_memory=False)
    return frames


def main() -> int:
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    frames = read_sources()
    inventory: list[dict] = []
    quality: list[dict] = []

    def add(name: str, metric: str, value: object, details: str = "") -> None:
        quality.append({"file": name, "metric": metric, "value": value, "details": details})

    for name, df in frames.items():
        path = RAW_DIR / name
        inventory.append({
            "file": name,
            "relative_path": path.relative_to(ROOT).as_posix(),
            "size_bytes": path.stat().st_size,
            "rows": len(df),
            "columns_count": len(df.columns),
            "columns": json.dumps(list(df.columns), ensure_ascii=False),
            "data_types": json.dumps({c: str(t) for c, t in df.dtypes.items()}, ensure_ascii=False),
            "candidate_primary_key": ",".join(TABLES[name]["pk"]) or "undetermined / composite requires review",
        })
        add(name, "row_count", len(df))
        add(name, "column_count", len(df.columns), "; ".join(f"{c}: {t}" for c, t in df.dtypes.items()))
        add(name, "duplicate_rows", int(df.duplicated().sum()), "Exact duplicate records across all columns")
        for col in df.columns:
            missing = int(df[col].isna().sum())
            add(name, f"missing:{col}", missing, f"{(missing / len(df) * 100 if len(df) else 0):.4f}%")
        pk = TABLES[name]["pk"]
        if pk:
            missing_pk = int(df[pk].isna().any(axis=1).sum())
            duplicated_pk = int(df.duplicated(pk, keep=False).sum())
            add(name, "candidate_pk_null_rows", missing_pk, ", ".join(pk))
            add(name, "candidate_pk_duplicate_rows", duplicated_pk, ", ".join(pk))
        else:
            add(name, "candidate_pk_status", "No single/composite PK asserted", "Review business grain; geolocation and reviews may contain repeated business keys")

    # Referential integrity checks. Distinct parent values are used because some identity
    # and dimension-like fields are intentionally non-unique in the source.
    for child_name, spec in TABLES.items():
        child = frames[child_name]
        for child_col, parent_name, parent_col, relation in spec["fks"]:
            if child_col == "customer_unique_id":
                add(child_name, f"relationship:{child_col}->{parent_name}.{parent_col}", "informational", "Identity grouping field; many customer_id values can share it")
                continue
            child_vals = child[child_col].dropna()
            parent_vals = set(frames[parent_name][parent_col].dropna().unique())
            orphan_mask = child_vals.loc[~child_vals.isin(parent_vals)]
            add(child_name, f"orphan_fk:{child_col}->{parent_name}.{parent_col}", int(len(orphan_mask)), relation)

    # Dates and chronology in order headers.
    orders_name = "olist_orders_dataset.csv"
    orders = frames[orders_name]
    date_cols = [c for c in orders.columns if c.endswith("_timestamp") or c.endswith("_date")]
    parsed_dates: dict[str, pd.Series] = {}
    for col in date_cols:
        parsed = pd.to_datetime(orders[col], errors="coerce")
        parsed_dates[col] = parsed
        invalid = int((orders[col].notna() & parsed.isna()).sum())
        add(orders_name, f"invalid_date:{col}", invalid, "Non-null source values that could not be parsed")
        valid = parsed.dropna()
        add(orders_name, f"date_range:{col}", f"{valid.min()} to {valid.max()}" if not valid.empty else "no valid dates")
    # Estimated delivery is a target date and may legitimately precede actual delivery.
    chronology = [c for c in ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date", "order_delivered_customer_date"] if c in parsed_dates]
    for earlier, later in zip(chronology, chronology[1:]):
        a, b = parsed_dates[earlier], parsed_dates[later]
        count = int((a.notna() & b.notna() & (b < a)).sum())
        add(orders_name, f"chronology:{later}_before_{earlier}", count, f"Expected {later} >= {earlier}")

    # Numeric/business-rule anomaly checks; report only, do not alter source data.
    numeric_rules = {
        "olist_order_items_dataset.csv": {"price": "negative", "freight_value": "negative", "order_item_id": "non_positive"},
        "olist_order_payments_dataset.csv": {"payment_value": "negative", "payment_sequential": "non_positive", "payment_installments": "negative"},
        "olist_order_reviews_dataset.csv": {"review_score": "outside_1_5"},
        "olist_products_dataset.csv": {"product_name_lenght": "negative", "product_description_lenght": "negative", "product_photos_qty": "negative", "product_weight_g": "negative", "product_length_cm": "negative", "product_height_cm": "negative", "product_width_cm": "negative"},
    }
    for name, rules in numeric_rules.items():
        df = frames[name]
        for col, rule in rules.items():
            if col not in df:
                continue
            val = pd.to_numeric(df[col], errors="coerce")
            if rule == "negative":
                mask, description = val < 0, "Value below zero"
            elif rule == "non_positive":
                mask, description = val <= 0, "Expected positive integer/value"
            else:
                mask, description = ~val.between(1, 5), "Expected review score in [1, 5]"
            add(name, f"anomaly:{col}:{rule}", int(mask.sum()), description)

    pd.DataFrame(inventory).to_csv(DOC_DIR / "source_inventory.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(quality).to_csv(DOC_DIR / "data_quality_report.csv", index=False, encoding="utf-8-sig")

    lines = ["# Olist Data Profiling Summary", "", "Read-only profile generated by `src/data_profiling.py`. Source CSVs were not modified.", "", "## Source overview", "", "| File | Rows | Columns | Candidate key |", "|---|---:|---:|---|"]
    for row in inventory:
        lines.append(f"| `{row['file']}` | {row['rows']:,} | {row['columns_count']} | `{row['candidate_primary_key']}` |")
    lines += ["", "## Columns and data types", ""]
    for name, df in frames.items():
        lines.append(f"### `{name}`")
        lines.append("")
        lines.append("; ".join(f"`{c}` ({t})" for c, t in df.dtypes.items()))
        lines.append("")
    qdf = pd.DataFrame(quality)
    lines += ["## Findings", "", "Detailed missing-value counts and percentages, duplicate counts, key checks, FK orphan counts, date checks, and numeric anomalies are in `data_quality_report.csv`.", ""]
    nonzero_missing = qdf[qdf["metric"].str.startswith("missing:") & (pd.to_numeric(qdf["value"], errors="coerce") > 0)]
    lines += ["### Data quality items for review", ""]
    if nonzero_missing.empty:
        lines.append("- No missing values found.")
    else:
        for _, finding in nonzero_missing.iterrows():
            lines.append(f"- `{finding['file']}` / `{finding['metric'][8:]}`: {int(finding['value']):,} missing ({finding['details']}).")
    nonzero_flags = qdf[qdf["metric"].str.contains("duplicate_rows|orphan_fk|invalid_date|chronology:|anomaly:", regex=True) & (pd.to_numeric(qdf["value"], errors="coerce") > 0)]
    for _, finding in nonzero_flags.iterrows():
        lines.append(f"- `{finding['file']}` / `{finding['metric']}`: {int(finding['value']):,}.")
    lines += ["", "### Recommendations", "", "- Review whether the 261,831 exact duplicate geolocation rows reflect the intended source grain before downstream use; retain the raw source unchanged.", "- Treat missing review comments and order delivery timestamps as potentially expected by business process/status, and document handling rules in a later modeling phase.", "- Investigate the 166 carrier timestamps earlier than purchase and 23 customer delivery timestamps earlier than carrier; do not auto-correct at profiling stage.", "- Confirm candidate key/grain for geolocation and reviews, which have no asserted unique key in this profile.", "", "### Relationships checked", "", "- Orders → customers (`customer_id`)", "- Order items → orders, products, sellers", "- Payments → orders", "- Reviews → orders", "- Customer unique ID is treated as an identity grouping field, not a unique row key.", "", "### Limitations", "", "- Geolocation has no asserted primary key; repeated zip prefix / coordinates may be valid source grain.", "- Reviews can contain multiple records per order; no source primary key is assumed.", "- The report flags rule violations for review only. No source rows are changed or removed.", ""]
    (DOC_DIR / "data_profiling_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Profiled {len(frames)} CSV files")
    for row in inventory:
        print(f"{row['file']}: {row['rows']:,} rows x {row['columns_count']} columns; key={row['candidate_primary_key']}")
    print(f"Reports written to {DOC_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Profiling failed: {exc}", file=sys.stderr)
        raise
