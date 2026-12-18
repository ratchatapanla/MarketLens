"""Phase 3.3 type-safe, grain-preserving source transformations.

Each source is processed independently. Product categories use an exact-key
lookup only. There are no fact-to-fact joins, database writes, raw-file writes,
or row deletions. Output paths are unique per run to avoid accidental replace.
"""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any
import uuid

import pandas as pd

from src.etl.config import (
    EXTRACTION_MANIFEST_PATH,
    IBGE_POPULATION_PATH,
    NAGER_HOLIDAYS_PATH,
    OLIST_CSV_FILES,
    OLIST_EXPECTED_COLUMNS,
    OLIST_STRING_COLUMNS,
    PROJECT_ROOT,
    PROCESSED_DIR,
    QUARANTINE_DIR,
    RAW_DATA_DIR,
    STAGING_DIR,
)
from src.etl.data_quality import make_quarantine_record, make_quality_record
from src.etl.validate import validate_outputs


LOGGER = logging.getLogger(__name__)

DATE_COLUMNS = {
    "olist_order_items_dataset.csv": ("shipping_limit_date",),
    "olist_order_reviews_dataset.csv": ("review_creation_date", "review_answer_timestamp"),
    "olist_orders_dataset.csv": (
        "order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ),
}

NUMERIC_COLUMNS = {
    "olist_order_items_dataset.csv": {
        "order_item_id": "integer", "price": "float", "freight_value": "float",
    },
    "olist_order_payments_dataset.csv": {
        "payment_sequential": "integer", "payment_installments": "integer", "payment_value": "float",
    },
    "olist_order_reviews_dataset.csv": {"review_score": "integer"},
    "olist_products_dataset.csv": {
        "product_name_lenght": "integer", "product_description_lenght": "integer",
        "product_photos_qty": "integer", "product_weight_g": "integer",
        "product_length_cm": "integer", "product_height_cm": "integer", "product_width_cm": "integer",
    },
    "olist_geolocation_dataset.csv": {"geolocation_lat": "float", "geolocation_lng": "float"},
}

QUARANTINE_COLUMNS = (
    "source_name", "source_row_number", "source_record_key", "field_name",
    "raw_value", "reason", "details",
)


STAGED = None

def _read_csv_checked(filename: str) -> pd.DataFrame:
    """Read an Olist source after strict header verification and string typing."""
    path = (STAGED or RAW_DATA_DIR) / filename
    if not path.is_file():
        raise FileNotFoundError(f"Required raw CSV is missing: {path}")
    header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
    expected = OLIST_EXPECTED_COLUMNS[filename]
    if tuple(header.columns) != expected:
        raise ValueError(f"Unexpected columns for {filename}; source schema differs from Phase 1 inventory.")
    return pd.read_csv(
        path,
        encoding="utf-8-sig",
        dtype={column: "string" for column in OLIST_STRING_COLUMNS[filename]},
        low_memory=False,
    )


def _record_key(frame: pd.DataFrame, position: int) -> str:
    """Return source identifiers only for quarantine lineage, never log output."""
    row = frame.iloc[position]
    if "order_id" in frame.columns:
        key = str(row.get("order_id", ""))
        if "order_item_id" in frame.columns:
            return f"{key}|{row.get('order_item_id', '')}"
        if "payment_sequential" in frame.columns:
            return f"{key}|{row.get('payment_sequential', '')}"
        return key
    for column in ("review_id", "product_id", "customer_id", "seller_id"):
        if column in frame.columns:
            return str(row.get(column, ""))
    return ""


def _append_quarantine(
    quarantine: list[dict[str, Any]], source_name: str, frame: pd.DataFrame,
    mask: pd.Series, field_name: str, original: pd.Series, reason: str,
) -> None:
    for position in range(len(frame)):
        if bool(mask.iloc[position]):
            quarantine.append(make_quarantine_record(
                source_name=source_name,
                source_row_number=position + 2,  # CSV header is physical row 1.
                source_record_key=_record_key(frame, position),
                field_name=field_name,
                raw_value=original.iloc[position],
                reason=reason,
            ))


def _convert_timestamps(
    filename: str, frame: pd.DataFrame, quality: list[dict[str, Any]],
    quarantine: list[dict[str, Any]],
) -> None:
    for column in DATE_COLUMNS.get(filename, ()):
        original = frame[column].copy()
        parsed = pd.to_datetime(original, errors="coerce", format="mixed")
        invalid = original.notna() & parsed.isna()
        missing = int(original.isna().sum())
        quality.append(make_quality_record(filename, f"missing:{column}", missing, "Source nulls preserved."))
        quality.append(make_quality_record(filename, f"invalid_timestamp:{column}", int(invalid.sum()), "Non-null values that could not be parsed; output is null and raw value is quarantined."))
        _append_quarantine(quarantine, filename, frame, invalid, column, original, "invalid_timestamp")
        frame[column] = parsed


def _convert_numerics(
    filename: str, frame: pd.DataFrame, quality: list[dict[str, Any]],
    quarantine: list[dict[str, Any]],
) -> None:
    for column, target_kind in NUMERIC_COLUMNS.get(filename, {}).items():
        original = frame[column].copy()
        quality.append(make_quality_record(filename, f"missing:{column}", int(original.isna().sum()), "Source nulls preserved; no imputation."))
        numeric = pd.to_numeric(original, errors="coerce")
        invalid = original.notna() & numeric.isna()
        quality.append(make_quality_record(filename, f"invalid_numeric:{column}", int(invalid.sum()), "Non-null values that could not be parsed; output is null and raw value is quarantined."))
        _append_quarantine(quarantine, filename, frame, invalid, column, original, "invalid_numeric")
        if target_kind == "integer":
            fractional = numeric.notna() & (numeric % 1 != 0)
            quality.append(make_quality_record(filename, f"fractional_integer:{column}", int(fractional.sum()), "Fractional values retained as nullable Float64; no rounding."))
            _append_quarantine(quarantine, filename, frame, fractional, column, original, "fractional_value_in_integer_field")
            if fractional.any():
                frame[column] = numeric.astype("Float64")
            else:
                frame[column] = numeric.astype("Int64")
        else:
            frame[column] = numeric.astype("Float64")


def _add_category_translation(
    products: pd.DataFrame, translation: pd.DataFrame,
    quality: list[dict[str, Any]], quarantine: list[dict[str, Any]],
) -> None:
    key = "product_category_name"
    duplicate_keys = translation[key].duplicated(keep=False) & translation[key].notna()
    duplicate_values = set(translation.loc[duplicate_keys, key].dropna().astype(str))
    unique_translation = translation.loc[~duplicate_keys & translation[key].notna()]
    mapping = dict(zip(unique_translation[key].astype(str), unique_translation["product_category_name_english"].astype("string")))

    category = products[key].astype("string")
    translated = category.map(mapping).astype("string")
    missing_source = category.isna()
    duplicate_match = category.isin(duplicate_values)
    has_translation = translated.notna() & ~duplicate_match
    unmatched = ~missing_source & ~duplicate_match & ~has_translation

    # Keep the source category as the fallback display text; the status column
    # makes clear it was not an English translation.
    products["product_category_name_english"] = translated.where(has_translation, category)
    products.loc[missing_source, "product_category_name_english"] = pd.NA
    products["category_translation_status"] = "translated"
    products.loc[unmatched, "category_translation_status"] = "unmatched_original_retained"
    products.loc[duplicate_match, "category_translation_status"] = "unmatched_ambiguous_translation"
    products.loc[missing_source, "category_translation_status"] = "unknown_missing_category"

    quality.extend([
        make_quality_record("olist_products_dataset.csv", "category_translated", int(has_translation.sum()), "Exact category key match."),
        make_quality_record("olist_products_dataset.csv", "category_unmatched", int(unmatched.sum()), "Original category text retained; translation status marked unmatched."),
        make_quality_record("olist_products_dataset.csv", "category_missing", int(missing_source.sum()), "Original remains null; marked unknown, not dropped."),
        make_quality_record("product_category_name_translation.csv", "duplicate_translation_keys", int(duplicate_keys.sum()), "Ambiguous translation keys excluded from mapping and retained in source output."),
    ])
    if duplicate_keys.any():
        for position in range(len(translation)):
            if bool(duplicate_keys.iloc[position]):
                quarantine.append(make_quarantine_record(
                    "product_category_name_translation.csv", position + 2,
                    str(translation.iloc[position][key]), key,
                    translation.iloc[position]["product_category_name_english"],
                    "duplicate_translation_key",
                ))


def _annotate_geolocation(
    geo: pd.DataFrame, quality: list[dict[str, Any]],
    quarantine: list[dict[str, Any]],
) -> None:
    prefix = "geolocation_zip_code_prefix"
    location_fields = ["geolocation_lat", "geolocation_lng", "geolocation_city", "geolocation_state"]
    candidate_counts = (
        geo.loc[:, [prefix, *location_fields]]
        .drop_duplicates()
        .groupby(prefix, dropna=False)
        .size()
    )
    count_map = candidate_counts.to_dict()
    geo["candidate_location_count"] = geo[prefix].map(count_map).astype("Int64")
    missing_prefix = geo[prefix].isna()
    ambiguous = geo["candidate_location_count"] > 1
    geo["geography_resolution_status"] = "candidate_unambiguous_source"
    geo.loc[ambiguous, "geography_resolution_status"] = "unknown_ambiguous_prefix"
    geo.loc[missing_prefix, "geography_resolution_status"] = "unknown_missing_prefix"

    for source_field, resolved_field in (
        ("geolocation_lat", "resolved_latitude"),
        ("geolocation_lng", "resolved_longitude"),
        ("geolocation_city", "resolved_city"),
        ("geolocation_state", "resolved_state"),
    ):
        geo[resolved_field] = geo[source_field].where(~ambiguous & ~missing_prefix, pd.NA)

    ambiguous_prefixes = candidate_counts[candidate_counts > 1]
    for postal_prefix, alternatives in ambiguous_prefixes.items():
        quarantine.append(make_quarantine_record(
            "olist_geolocation_dataset.csv", None, str(postal_prefix), prefix,
            str(postal_prefix), "ambiguous_geolocation_prefix",
            f"{alternatives} distinct source location tuples; resolved geography is Unknown.",
        ))

    exact_duplicates = int(geo.loc[:, list(OLIST_EXPECTED_COLUMNS["olist_geolocation_dataset.csv"])].duplicated().sum())
    quality.extend([
        make_quality_record("olist_geolocation_dataset.csv", "exact_duplicate_rows_kept", exact_duplicates, "No geolocation rows were removed."),
        make_quality_record("olist_geolocation_dataset.csv", "ambiguous_prefix_count", int(len(ambiguous_prefixes)), "Resolved location fields are null and source rows remain intact."),
        make_quality_record("olist_geolocation_dataset.csv", "ambiguous_source_rows", int(ambiguous.sum()), "Rows marked unknown_ambiguous_prefix."),
        make_quality_record("olist_geolocation_dataset.csv", "missing_prefix_rows", int(missing_prefix.sum()), "Rows marked unknown_missing_prefix."),
    ])


def _load_api_inputs(source_records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_name = {item.get("source_name"): item for item in source_records}
    nager_record = next((value for name, value in by_name.items() if name and name.startswith("Nager.Date")), None)
    ibge_record = next((value for name, value in by_name.items() if name and name.startswith("IBGE")), None)
    for name, record, path in (
        ("Nager.Date", nager_record, NAGER_HOLIDAYS_PATH),
        ("IBGE", ibge_record, IBGE_POPULATION_PATH),
    ):
        if record is None or record.get("status") not in {"success", "verified_existing"}:
            raise ValueError(f"{name} source did not pass Phase 3.2 extraction; refusing transformation.")
        if not path.is_file():
            raise FileNotFoundError(f"Verified API source file is missing: {path}")

    holiday_payload = json.loads((STAGED / NAGER_HOLIDAYS_PATH.name if STAGED else NAGER_HOLIDAYS_PATH).read_bytes())
    if not isinstance(holiday_payload, list) or not holiday_payload:
        raise ValueError("Nager holiday source must be a non-empty JSON list.")
    for record in holiday_payload:
        if not all(field in record for field in ("date", "localName", "name", "countryCode")):
            raise ValueError("Nager holiday source is missing expected fields.")
        if record["countryCode"] != "BR" or not str(record["date"]).startswith("2018-"):
            raise ValueError("Nager holiday file contains a record outside country BR/year 2018.")

    ibge_payload = json.loads((STAGED / IBGE_POPULATION_PATH.name if STAGED else IBGE_POPULATION_PATH).read_bytes())
    if not isinstance(ibge_payload, list) or len(ibge_payload) < 2:
        raise ValueError("IBGE SIDRA payload is not a header plus data list.")
    ibge_rows = ibge_payload[1:]
    if any(str(row.get("D2C")) != "9324" or str(row.get("D3C")) != "2018" for row in ibge_rows):
        raise ValueError("IBGE SIDRA data are not variable 9324 for year 2018.")
    return holiday_payload, ibge_rows


def _transform_holidays(payload: list[dict[str, Any]]) -> pd.DataFrame:
    frame = pd.DataFrame(payload)
    for column in ("counties", "types"):
        if column in frame:
            frame[column] = frame[column].map(
                lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                if isinstance(value, list) else pd.NA
            ).astype("string")
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", format="%Y-%m-%d")
    if "launchYear" in frame:
        frame["launchYear"] = pd.to_numeric(frame["launchYear"], errors="coerce").astype("Int64")
    if "fixed" in frame:
        frame["fixed"] = frame["fixed"].astype("boolean")
    if "global" in frame:
        frame["global"] = frame["global"].astype("boolean")
    frame["coverage_year"] = 2018
    frame["coverage_note"] = "source covers 2018 only"
    return frame


def _transform_ibge(rows: list[dict[str, Any]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    rename = {
        "NC": "territorial_level_code", "NN": "territorial_level",
        "MC": "unit_code", "MN": "unit", "V": "population_estimate",
        "D1C": "state_code", "D1N": "state_name",
        "D2C": "variable_code", "D2N": "variable_name",
        "D3C": "reference_year", "D3N": "reference_year_label",
    }
    frame = frame.rename(columns=rename)
    for column in ("population_estimate", "reference_year"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("Int64")
    for column in ("territorial_level_code", "unit_code", "state_code", "variable_code", "reference_year_label"):
        frame[column] = frame[column].astype("string")
    frame["geography_scope"] = "state_level_only"
    frame["source_coverage_year"] = 2018
    return frame


def _save_csv(frame: pd.DataFrame, path: Path) -> int:
    """Write a typed DataFrame as UTF-8 CSV without replacing existing output."""
    with path.open("x", encoding="utf-8-sig", newline="") as output:
        frame.to_csv(output, index=False, date_format="%Y-%m-%d %H:%M:%S")
    return path.stat().st_size


def transform_data(source_records: list[dict[str, Any]]) -> dict[str, Any]:
    """Transform raw and Phase 3.2-verified API sources into unique run outputs."""
    started_at = datetime.now(timezone.utc)
    run_id = started_at.strftime("%Y%m%dT%H%M%S%fZ") + "_" + uuid.uuid4().hex[:8]
    processed_run_dir = PROCESSED_DIR / f"phase_3_3_{run_id}"
    quarantine_run_dir = QUARANTINE_DIR / f"phase_3_3_{run_id}"
    staging_run_dir = STAGING_DIR / f"phase_3_3_{run_id}"
    for directory in (processed_run_dir, quarantine_run_dir, staging_run_dir):
        directory.mkdir(parents=True, exist_ok=False)

    quality: list[dict[str, Any]] = []
    quarantine: list[dict[str, Any]] = []
    source_records_manifest: list[dict[str, Any]] = []
    output_records: list[dict[str, Any]] = []
    total_exact_duplicates = 0

    translation_name = "product_category_name_translation.csv"
    translation = _read_csv_checked(translation_name)
    for filename in OLIST_CSV_FILES:
        frame = _read_csv_checked(filename)
        before_rows = len(frame)
        source_path = RAW_DATA_DIR / filename
        source_records_manifest.append({
            "source_name": filename,
            "source_path": source_path.relative_to(PROJECT_ROOT).as_posix(),
            "source_row_count": int(before_rows),
            "source_column_count": int(len(frame.columns)),
            "file_size_bytes": source_path.stat().st_size,
        })
        for column in frame.columns:
            if column in DATE_COLUMNS.get(filename, ()) or column in NUMERIC_COLUMNS.get(filename, {}):
                continue
            missing = int(frame[column].isna().sum())
            quality.append(make_quality_record(filename, f"missing:{column}", missing, "Nulls preserved; no row dropped."))

        _convert_timestamps(filename, frame, quality, quarantine)
        _convert_numerics(filename, frame, quality, quarantine)
        if filename == "olist_products_dataset.csv":
            _add_category_translation(frame, translation, quality, quarantine)
        if filename == "olist_geolocation_dataset.csv":
            _annotate_geolocation(frame, quality, quarantine)
            total_exact_duplicates = int(frame.loc[:, list(OLIST_EXPECTED_COLUMNS[filename])].duplicated().sum())

        output_path = processed_run_dir / filename
        output_bytes = _save_csv(frame, output_path)
        output_records.append({
            "source_name": filename,
            "output_path": output_path.relative_to(PROJECT_ROOT).as_posix(),
            "source_row_count": before_rows,
            "row_count": int(len(frame)),
            "column_count": int(len(frame.columns)),
            "file_size_bytes": output_bytes,
            "row_count_delta": int(len(frame)) - before_rows,
        })
        quality.append(make_quality_record(filename, "row_reconciliation", int(len(frame)), f"source_rows={before_rows}; output_rows={len(frame)}; delta={len(frame) - before_rows}"))
        LOGGER.info("Transformed %s: source_rows=%d output_rows=%d columns=%d", filename, before_rows, len(frame), len(frame.columns))

    # Chronology is reported/quarantined independently; original parsed timestamps
    # remain unchanged in the processed orders output.
    orders = pd.read_csv(processed_run_dir / "olist_orders_dataset.csv", dtype={"order_id": "string"})
    chronology_pairs = (
        ("order_purchase_timestamp", "order_approved_at"),
        ("order_purchase_timestamp", "order_delivered_carrier_date"),
        ("order_approved_at", "order_delivered_carrier_date"),
        ("order_delivered_carrier_date", "order_delivered_customer_date"),
    )
    chronology_counts: dict[str, int] = {}
    for earlier, later in chronology_pairs:
        a = pd.to_datetime(orders[earlier], errors="coerce", format="mixed")
        b = pd.to_datetime(orders[later], errors="coerce", format="mixed")
        mask = a.notna() & b.notna() & (b < a)
        count = int(mask.sum())
        metric = f"chronology:{later}_before_{earlier}"
        chronology_counts[metric] = count
        quality.append(make_quality_record("olist_orders_dataset.csv", metric, count, "Original timestamps retained; records quarantined for review. Estimated delivery is excluded because it is a target date."))
        for position in mask[mask].index:
            quarantine.append(make_quarantine_record(
                "olist_orders_dataset.csv", int(position) + 2,
                str(orders.at[position, "order_id"]), f"{earlier}|{later}",
                f"{orders.at[position, earlier]} | {orders.at[position, later]}",
                "invalid_timestamp_sequence",
                "Timestamp order violates expected event sequence; values were not corrected.",
            ))

    holiday_payload, ibge_rows = _load_api_inputs(source_records)
    api_source_records = {item.get("source_name", ""): item for item in source_records if item.get("source_url")}
    for source_prefix, path, count, column_count in (
        ("Nager.Date", NAGER_HOLIDAYS_PATH, len(holiday_payload), len(holiday_payload[0]) if holiday_payload else 0),
        ("IBGE", IBGE_POPULATION_PATH, len(ibge_rows), len(ibge_rows[0]) if ibge_rows else 0),
    ):
        source_item = next((item for name, item in api_source_records.items() if name.startswith(source_prefix)), {})
        source_records_manifest.append({
            "source_name": source_item.get("source_name", source_prefix),
            "source_path": path.relative_to(PROJECT_ROOT).as_posix(),
            "source_url": source_item.get("source_url"),
            "phase_3_2_status": source_item.get("status"),
            "source_row_count": count,
            "source_column_count": column_count,
            "file_size_bytes": path.stat().st_size,
        })
    holiday_frame = _transform_holidays(holiday_payload)
    ibge_frame = _transform_ibge(ibge_rows)
    for source_name, frame, filename in (
        ("Nager.Date public holidays 2018", holiday_frame, "public_holidays_2018.csv"),
        ("IBGE SIDRA population 2018 state-level", ibge_frame, "ibge_population_2018.csv"),
    ):
        output_path = processed_run_dir / filename
        output_bytes = _save_csv(frame, output_path)
        output_records.append({
            "source_name": source_name,
            "output_path": output_path.relative_to(PROJECT_ROOT).as_posix(),
            "source_row_count": len(frame),
            "row_count": len(frame),
            "column_count": len(frame.columns),
            "file_size_bytes": output_bytes,
            "row_count_delta": 0,
        })
        quality.append(make_quality_record(source_name, "row_reconciliation", len(frame), f"input_records={len(frame)}; output_rows={len(frame)}; delta=0"))
    quality.append(make_quality_record("Nager.Date public holidays 2018", "coverage", 2018, "Holiday source covers only 2018; no other year inferred."))
    quality.append(make_quality_record("IBGE SIDRA population 2018", "geographic_scope", 27, "State/federative-unit level only; no city/postal-prefix join performed."))

    quarantine_path = quarantine_run_dir / "quarantine_records.csv"
    quarantine_frame = pd.DataFrame(quarantine, columns=QUARANTINE_COLUMNS)
    quarantine_frame["source_row_number"] = pd.to_numeric(quarantine_frame["source_row_number"], errors="coerce").astype("Int64")
    _save_csv(quarantine_frame, quarantine_path)
    quality_path = staging_run_dir / "data_quality_report.csv"
    quality_frame = pd.DataFrame(quality, columns=("source_name", "metric", "count", "details"))
    _save_csv(quality_frame, quality_path)

    api_output_index = {
        "Nager.Date public holidays 2018": "public_holidays_2018.csv",
        "IBGE SIDRA estimated population 2018 (n3)": "ibge_population_2018.csv",
    }
    for api_name, output_name in api_output_index.items():
        source_item = next((item for item in source_records if item.get("source_name", "").startswith(api_name.split()[0])), {})
        if output_name in {item["output_path"].split("/")[-1] for item in output_records}:
            output_item = next(item for item in output_records if item["output_path"].endswith(output_name))
            output_item["phase_3_2_source_status"] = source_item.get("status")

    row_reconciliation = all(item["row_count_delta"] == 0 for item in output_records)
    transformation_manifest = {
        "phase": "3.3",
        "run_id": run_id,
        "transformation_timestamp": started_at.isoformat(timespec="seconds"),
        "status": "success" if row_reconciliation else "failed",
        "source_manifest_path": EXTRACTION_MANIFEST_PATH.relative_to(PROJECT_ROOT).as_posix(),
        "input_sources": source_records_manifest,
        "outputs": output_records,
        "quarantine": {
            "path": quarantine_path.relative_to(PROJECT_ROOT).as_posix(),
            "record_count": len(quarantine_frame),
            "reason_counts": {str(key): int(value) for key, value in quarantine_frame["reason"].value_counts().items()} if len(quarantine_frame) else {},
        },
        "data_quality_report_path": quality_path.relative_to(PROJECT_ROOT).as_posix(),
        "checks": {
            "row_reconciliation_passed": row_reconciliation,
            "output_count": len(output_records),
            "rows_dropped": 0,
            "exact_geolocation_duplicates_kept": total_exact_duplicates,
            "chronology_anomaly_counts": chronology_counts,
            "nager_coverage_year": 2018,
            "ibge_geographic_scope": "state_level_only",
            "fact_grains_kept_separate": ["order_item", "payment_sequence", "source_review_record"],
            "database_created": False,
            "raw_files_modified": False,
        },
    }
    manifest_path = staging_run_dir / "transformation_manifest.json"
    with manifest_path.open("x", encoding="utf-8") as output:
        json.dump(transformation_manifest, output, ensure_ascii=False, indent=2)
        output.write("\n")

    validation = validate_outputs(manifest_path)
    transformation_manifest["validation"] = validation
    transformation_manifest["status"] = "success" if validation["passed"] else "failed"
    quality.append(make_quality_record("transformation", "validation_passed", int(validation["passed"]), f"errors={validation['error_count']}"))
    quality.append(make_quality_record("transformation", "reconciled_outputs", len(validation["reconciled_outputs"]), "Actual CSV row and column counts checked against manifest."))
    quality_frame = pd.DataFrame(quality, columns=("source_name", "metric", "count", "details"))
    with quality_path.open("w", encoding="utf-8-sig", newline="") as output:
        quality_frame.to_csv(output, index=False)

    report_path = PROJECT_ROOT / "documentation" / "phase_3_3_transformation_report.md"
    if report_path.exists():
        report_path = report_path.with_name(f"phase_3_3_transformation_report_{run_id}.md")
    report_text = _build_report(transformation_manifest, manifest_path, quarantine_frame, quality_frame)
    with report_path.open("x", encoding="utf-8") as output:
        output.write(report_text)
    transformation_manifest["report_path"] = report_path.relative_to(PROJECT_ROOT).as_posix()
    # Manifest was newly created in this unique run folder; refresh with report path.
    with manifest_path.open("w", encoding="utf-8") as output:
        json.dump(transformation_manifest, output, ensure_ascii=False, indent=2)
        output.write("\n")

    LOGGER.info("Transformation manifest: %s", manifest_path.relative_to(PROJECT_ROOT).as_posix())
    LOGGER.info("Data quality report: %s", quality_path.relative_to(PROJECT_ROOT).as_posix())
    LOGGER.info("Quarantine rows: %d", len(quarantine_frame))
    return transformation_manifest


def _build_report(manifest: dict[str, Any], manifest_path: Path,
                  quarantine: pd.DataFrame, quality: pd.DataFrame) -> str:
    lines = [
        "# Phase 3.3 — Data Transformation Report", "",
        f"Run ID: `{manifest['run_id']}`", "",
        f"Transformation manifest: `{manifest_path.relative_to(PROJECT_ROOT).as_posix()}`", "",
        f"Data quality report: `{manifest['data_quality_report_path']}`", "",
        f"Quarantine file: `{manifest['quarantine']['path']}` ({manifest['quarantine']['record_count']:,} records)", "",
        f"Overall transformation status: **{manifest['status']}**; output validation: **{'PASS' if manifest.get('validation', {}).get('passed') else 'FAIL'}**.", "",
        "## Reconciliation", "", "| Source / dataset | Source rows | Output rows | Delta |", "|---|---:|---:|---:|",
    ]
    for item in manifest["outputs"]:
        lines.append(f"| `{item['source_name']}` | {item['source_row_count']:,} | {item['row_count']:,} | {item['row_count_delta']:,} |")
    lines += ["", f"- Row reconciliation: **{'PASS' if manifest['checks']['row_reconciliation_passed'] else 'FAIL'}**; rows dropped: **0**.",
              f"- Geolocation exact duplicate rows retained: {manifest['checks']['exact_geolocation_duplicates_kept']:,}.",
              f"- Quarantine reason counts: `{json.dumps(manifest['quarantine']['reason_counts'], ensure_ascii=False)}`.", "",
              "## Transformation rules", "",
              "- IDs and postal prefixes are read as strings; values are not padded. Source prefixes already stored numerically may have lost leading zeros before this phase.",
              "- Timestamps are parsed with coercion; source nulls remain null. Invalid non-null values are quarantined and not imputed.",
              "- Product category translation uses exact `product_category_name`; missing/unmatched labels remain visible with explicit status.",
              "- Reviews with missing comments remain in the review-grain dataset.",
              "- Order items, payments and reviews are saved independently. No payment/review join into sales was performed.",
              "- Geolocation rows are retained. Prefixes with multiple distinct source location tuples have null resolved fields and status Unknown; no arbitrary coordinate is selected.",
              "- IBGE stays at state/federative-unit level and is not joined to Olist city or postal prefix.",
              "- Holiday coverage is limited to 2018; no other year is inferred.", "",
              "## Chronology anomalies", ""]
    chronology_rows = quality[quality["metric"].astype(str).str.startswith("chronology:")]
    if chronology_rows.empty:
        lines.append("No chronology rules were evaluated.")
    else:
        for _, row in chronology_rows.iterrows():
            lines.append(f"- `{row['metric']}`: {int(row['count']):,}; timestamp values retained and offending order events quarantined.")
    lines += ["", "## Scope", "", "No DuckDB database/table was created. Raw Olist and API files were read-only; no fact-to-fact joins were run. This report stops at Phase 3.3.", ""]
    return "\n".join(lines)



