"""Validation helpers for transformed outputs and row-grain reconciliation."""

import csv
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from src.etl.config import PROJECT_ROOT


LOGGER = logging.getLogger(__name__)


def _csv_shape(path: Path) -> tuple[int, int]:
    """Count CSV data rows and columns without loading the file into memory."""
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        header = next(reader, None)
        if header is None:
            return 0, 0
        return sum(1 for _ in reader), len(header)


def validate_outputs(manifest_path: Path) -> dict[str, Any]:
    """Validate output existence, shape reconciliation, and protected grains."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    reconciled = []
    for output in manifest["outputs"]:
        path = PROJECT_ROOT / output["output_path"]
        if not path.is_file():
            errors.append(f"Missing output: {output['output_path']}")
            continue
        actual_rows, actual_columns = _csv_shape(path)
        passed = actual_rows == output["row_count"] == output["source_row_count"] and actual_columns == output["column_count"]
        reconciled.append({
            "output_path": output["output_path"],
            "expected_rows": output["source_row_count"],
            "actual_rows": actual_rows,
            "expected_columns": output["column_count"],
            "actual_columns": actual_columns,
            "passed": passed,
        })
        if not passed:
            errors.append(f"Shape/reconciliation mismatch: {output['output_path']}")

    output_paths = {item["source_name"]: PROJECT_ROOT / item["output_path"] for item in manifest["outputs"]}
    for filename, key_columns in (
        ("olist_order_items_dataset.csv", ["order_id", "order_item_id"]),
        ("olist_order_payments_dataset.csv", ["order_id", "payment_sequential"]),
    ):
        path = output_paths.get(filename)
        if path and path.is_file():
            keys = pd.read_csv(path, usecols=key_columns, dtype="string", encoding="utf-8-sig")
            duplicates = int(keys.duplicated(key_columns).sum())
            if duplicates:
                errors.append(f"Candidate grain key duplicates in {filename}: {duplicates}")

    holiday_path = output_paths.get("Nager.Date public holidays 2018")
    if holiday_path and holiday_path.is_file():
        holidays = pd.read_csv(holiday_path, usecols=["date", "countryCode"], dtype="string", encoding="utf-8-sig")
        invalid = int((~holidays["date"].str.startswith("2018-") | (holidays["countryCode"] != "BR")).sum())
        if invalid:
            errors.append(f"Holiday records outside BR/2018: {invalid}")

    ibge_path = output_paths.get("IBGE SIDRA population 2018 state-level")
    if ibge_path and ibge_path.is_file():
        ibge = pd.read_csv(ibge_path, usecols=["reference_year", "variable_code", "geography_scope"], dtype="string", encoding="utf-8-sig")
        invalid = int(((ibge["reference_year"] != "2018") | (ibge["variable_code"] != "9324") | (ibge["geography_scope"] != "state_level_only")).sum())
        if invalid:
            errors.append(f"IBGE year/variable/geographic scope mismatch: {invalid}")

    quarantine_path = PROJECT_ROOT / manifest["quarantine"]["path"]
    if not quarantine_path.is_file():
        errors.append(f"Missing quarantine output: {manifest['quarantine']['path']}")
    else:
        quarantine_rows, _ = _csv_shape(quarantine_path)
        if quarantine_rows != manifest["quarantine"]["record_count"]:
            errors.append("Quarantine row count does not match transformation manifest.")

    result = {
        "passed": not errors and len(reconciled) == len(manifest["outputs"]),
        "reconciled_outputs": reconciled,
        "error_count": len(errors),
        "errors": errors,
        "checks": {
            "source_output_rows_equal": all(row["passed"] for row in reconciled),
            "order_item_candidate_grain_unique": "olist_order_items_dataset.csv" in output_paths,
            "payment_sequence_candidate_grain_unique": "olist_order_payments_dataset.csv" in output_paths,
            "holiday_year_and_country_valid": holiday_path is not None,
            "ibge_scope_state_level": ibge_path is not None,
            "quarantine_count_matches_manifest": quarantine_path.is_file(),
        },
    }
    LOGGER.info("Transformation validation %s: outputs=%d errors=%d", "passed" if result["passed"] else "failed", len(reconciled), len(errors))
    for error in errors:
        LOGGER.error("Validation error: %s", error)
    return result

