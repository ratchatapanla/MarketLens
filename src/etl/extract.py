"""Read-only Olist CSV and external API extraction.

CSV data is loaded with Pandas only to verify/read it and collect metadata; no
source is changed and no transformation or join occurs. API response bytes are
saved unchanged using exclusive-create mode so existing files are never
overwritten.
"""

from datetime import datetime, timezone
from datetime import date as calendar_date
import json
import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd
import requests

from src.etl.config import (
    EXTRACTION_MANIFEST_PATH,
    IBGE_POPULATION_PATH,
    IBGE_POPULATION_URL,
    NAGER_HOLIDAYS_PATH,
    NAGER_HOLIDAYS_URL,
    OLIST_CSV_FILES,
    OLIST_EXPECTED_COLUMNS,
    OLIST_STRING_COLUMNS,
    RAW_DATA_DIR,
    REQUEST_TIMEOUT_SECONDS,
    STAGING_DIR,
)


LOGGER = logging.getLogger(__name__)


class ExtractionError(RuntimeError):
    """Raised when a required source cannot be extracted or validated."""

    def __init__(self, message: str, record: dict[str, Any] | None = None):
        super().__init__(message)
        self.record = record


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _base_record(source_name: str, source_path: Path | None = None,
                 source_url: str | None = None) -> dict[str, Any]:
    return {
        "extraction_timestamp": _timestamp(),
        "source_name": source_name,
        "source_path": source_path.relative_to(RAW_DATA_DIR.parent.parent).as_posix()
        if source_path is not None else None,
        "source_url": source_url,
        "status": "pending",
        "row_count": None,
        "column_count": None,
        "record_count": None,
        "file_size_bytes": None,
        "error_message": None,
    }


def _read_csv(filename: str) -> dict[str, Any]:
    """Validate the expected header, then read one source CSV using Pandas."""
    path = RAW_DATA_DIR / filename
    record = _base_record(filename, source_path=path)
    if not path.is_file():
        record.update(status="failed", error_message="Required CSV file is missing.")
        raise ExtractionError(f"Missing required CSV: {path}", record=record)

    try:
        expected = OLIST_EXPECTED_COLUMNS[filename]
        header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
        actual = tuple(header.columns)
        if actual != expected:
            missing = [col for col in expected if col not in actual]
            unexpected = [col for col in actual if col not in expected]
            record.update(
                status="failed",
                file_size_bytes=path.stat().st_size,
                error_message=(
                    "CSV header does not match expected source schema; "
                    f"missing={missing}, unexpected={unexpected}, order_matches={actual == expected}."
                ),
            )
            raise ExtractionError(f"Unexpected columns in {filename}", record=record)

        frame = pd.read_csv(
            path,
            encoding="utf-8-sig",
            dtype={column: "string" for column in OLIST_STRING_COLUMNS[filename]},
            low_memory=False,
        )
        record.update(
            status="success",
            row_count=int(len(frame)),
            column_count=int(len(frame.columns)),
            file_size_bytes=path.stat().st_size,
        )
        LOGGER.info("Read CSV %s: rows=%d columns=%d", filename, len(frame), len(frame.columns))
        del frame
        return record
    except ExtractionError:
        raise
    except Exception as exc:
        record.update(
            status="failed",
            file_size_bytes=path.stat().st_size if path.exists() else None,
            error_message=f"CSV read failed ({type(exc).__name__}): {exc}",
        )
        raise ExtractionError(f"Could not read required CSV {filename}: {exc}", record=record) from exc


def _validate_nager(payload: Any) -> tuple[int, None]:
    if not isinstance(payload, list):
        raise ValueError("Nager.Date response must be a JSON array.")
    required_fields = {"date", "localName", "name", "countryCode"}
    if any(not isinstance(item, dict) or not required_fields.issubset(item) for item in payload):
        raise ValueError("Nager.Date array does not contain expected date/localName/name/countryCode fields.")
    for item in payload:
        if not all(isinstance(item[field], str) for field in ("date", "localName", "name", "countryCode")):
            raise ValueError("Nager.Date holiday fields must be strings.")
        try:
            parsed_date = calendar_date.fromisoformat(item["date"])
        except ValueError as exc:
            raise ValueError(f"Nager.Date contains an invalid date: {item['date']!r}.") from exc
        if item["countryCode"] != "BR" or parsed_date.year != 2018:
            raise ValueError("Nager.Date response contains a country or date outside BR/2018.")
    return len(payload), None


def _validate_ibge(payload: Any) -> tuple[int, dict[str, str]]:
    """Validate SIDRA values format and requested variable/year/geography."""
    if not isinstance(payload, list) or len(payload) < 2:
        raise ValueError("IBGE SIDRA response must be a header object and at least one data object.")
    header, rows = payload[0], payload[1:]
    required_header = {"V", "NN", "MN", "D1C", "D1N", "D2C", "D2N", "D3C", "D3N"}
    if not isinstance(header, dict) or not required_header.issubset(header):
        raise ValueError("IBGE SIDRA response is missing expected value/geography/variable/year headers.")
    if any(not isinstance(row, dict) or not required_header.issubset(row) for row in rows):
        raise ValueError("IBGE SIDRA response contains malformed data rows.")
    variables = {str(row.get("D2C")) for row in rows}
    years = {str(row.get("D3C")) for row in rows}
    if variables != {"9324"} or years != {"2018"}:
        raise ValueError(
            f"IBGE response dimensions mismatch; variable_codes={sorted(variables)}, years={sorted(years)}."
        )
    geo_names = sorted({str(row.get("NN")) for row in rows})
    geo_levels = sorted({str(row.get("D1N")) for row in rows})
    return len(rows), {
        "geographic_level": "; ".join(geo_names),
        "geographic_units": "; ".join(geo_levels),
        "variable_name": "; ".join(sorted({str(row.get("D2N")) for row in rows})),
        "unit": "; ".join(sorted({str(row.get("MN")) for row in rows})),
        "reference_year": "; ".join(sorted(years)),
    }


def _previous_manifest_source_url(source_name: str) -> str | None:
    """Read prior provenance before the current extraction replaces the manifest."""
    try:
        manifest = json.loads(EXTRACTION_MANIFEST_PATH.read_text(encoding="utf-8"))
        for item in manifest.get("sources", []):
            if item.get("source_name", "").startswith(source_name):
                return item.get("source_url")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None
    return None


def _inspect_existing_nager() -> dict[str, Any] | None:
    """Validate an existing holiday JSON without requesting or rewriting it."""
    if not NAGER_HOLIDAYS_PATH.exists():
        return None

    source_name = "Nager.Date public holidays 2018"
    record = _base_record(source_name, source_path=NAGER_HOLIDAYS_PATH, source_url=NAGER_HOLIDAYS_URL)
    record["file_size_bytes"] = NAGER_HOLIDAYS_PATH.stat().st_size
    record["verification_status"] = "unverified"
    record["response_details"] = {"root_structure": "unknown"}
    try:
        payload = json.loads(NAGER_HOLIDAYS_PATH.read_bytes())
        record["response_details"]["root_structure"] = type(payload).__name__
        if not isinstance(payload, list):
            raise ValueError("JSON root is not a list.")
        count, _ = _validate_nager(payload)
        if not payload:
            raise ValueError("Holiday JSON list is empty.")

        fields = list(payload[0].keys())
        record["column_count"] = len(fields)
        record["row_count"] = count
        record["record_count"] = count
        record["response_details"].update({
            "fields": fields,
            "country_codes": sorted({item["countryCode"] for item in payload}),
            "years": sorted({item["date"][:4] for item in payload}),
            "previous_manifest_url_matches_config": (
                _previous_manifest_source_url("Nager.Date") == NAGER_HOLIDAYS_URL
            ),
        })
        if not record["response_details"]["previous_manifest_url_matches_config"]:
            raise ValueError("Prior manifest does not confirm the configured Nager.Date URL for this file.")

        record.update(status="verified_existing", verification_status="verified", error_message=None)
        LOGGER.info("Verified existing Nager.Date JSON; records=%d bytes=%d", count, record["file_size_bytes"])
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        record.update(status="failed", error_message=f"Existing Nager.Date file is unverified: {type(exc).__name__}: {exc}")
        LOGGER.error("Existing Nager.Date JSON could not be verified: %s", record["error_message"])
    return record


def _inspect_existing_ibge() -> dict[str, Any] | None:
    """Inspect an existing SIDRA file read-only; return None when it is absent."""
    if not IBGE_POPULATION_PATH.exists():
        return None

    record = _base_record(
        "IBGE SIDRA estimated population 2018 (n3)",
        source_path=IBGE_POPULATION_PATH,
        source_url=IBGE_POPULATION_URL,
    )
    record["file_size_bytes"] = IBGE_POPULATION_PATH.stat().st_size
    record["verification_status"] = "unverified"
    record["response_details"] = {"root_structure": "unknown", "config_url_matches_payload": False}
    try:
        payload = json.loads(IBGE_POPULATION_PATH.read_bytes())
        record["response_details"]["root_structure"] = type(payload).__name__
        if not isinstance(payload, list):
            raise ValueError("JSON root is not a list.")
        record["response_details"]["list_item_count_including_header"] = len(payload)
        if not payload or not isinstance(payload[0], dict):
            raise ValueError("JSON list has no SIDRA header object.")

        fields = list(payload[0].keys())
        record["column_count"] = len(fields)
        record["response_details"]["fields"] = fields
        count, dimensions = _validate_ibge(payload)
        path_parts = [part for part in urlparse(IBGE_POPULATION_URL).path.split("/") if part]
        url_matches = path_parts == ["values", "t", "6579", "n3", "all", "v", "9324", "p", "2018"]
        previous_url_matches = _previous_manifest_source_url("IBGE SIDRA") == IBGE_POPULATION_URL
        record["response_details"]["config_url_matches_payload"] = url_matches
        record["response_details"]["previous_manifest_url_matches_config"] = previous_url_matches
        record["response_details"]["table_code_is_in_response_body"] = False
        record["response_details"].update(dimensions)
        record["response_details"]["table_code_from_config_url"] = path_parts[2] if len(path_parts) > 2 else None
        record["response_details"]["territory_selector_from_config_url"] = path_parts[3:5] if len(path_parts) > 4 else None
        record["response_details"]["variable_code_from_config_url"] = path_parts[6] if len(path_parts) > 6 else None
        record["response_details"]["period_from_config_url"] = path_parts[8] if len(path_parts) > 8 else None
        record["row_count"] = count
        record["record_count"] = count
        if not url_matches:
            raise ValueError("Configured URL does not match table 6579, n3/all, variable 9324, period 2018.")
        if not previous_url_matches:
            raise ValueError("Prior manifest does not confirm that this existing file came from the configured URL.")
        if dimensions["geographic_level"] != "Unidade da Federação":
            raise ValueError("Returned geography does not match n3 Unidade da Federação.")

        record.update(status="verified_existing", verification_status="verified", error_message=None)
        LOGGER.info("Verified existing IBGE JSON read-only: records=%d bytes=%d", count, record["file_size_bytes"])
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        record.update(status="failed", error_message=f"Existing IBGE file is unverified: {type(exc).__name__}: {exc}")
        LOGGER.error("Existing IBGE JSON could not be verified: %s", record["error_message"])
    return record


def _extract_api(source_name: str, url: str, destination: Path,
                 validator) -> dict[str, Any]:
    record = _base_record(source_name, source_url=url)
    if destination.exists():
        record.update(
            status="skipped_existing",
            source_path=destination.relative_to(RAW_DATA_DIR.parent.parent).as_posix(),
            file_size_bytes=destination.stat().st_size,
            warning_message="Destination already exists and was not checked; request was skipped without overwrite.",
        )
        LOGGER.warning("API destination exists and was not checked; skipped without overwrite: %s", destination.name)
        return record

    try:
        response = requests.get(
            url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        if "json" not in content_type:
            raise ValueError(f"Expected JSON Content-Type; received {content_type or 'missing'}.")
        payload = json.loads(response.content)
        count, *details = validator(payload)

        destination.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation prevents a race from overwriting a user file.
        with destination.open("xb") as output:
            output.write(response.content)

        record.update(
            source_path=destination.relative_to(RAW_DATA_DIR.parent.parent).as_posix(),
            status="success",
            row_count=count,
            column_count=len(payload[0]) if payload and isinstance(payload[0], dict) else 0,
            record_count=count,
            file_size_bytes=destination.stat().st_size,
        )
        if details:
            record["response_details"] = details[0]
        LOGGER.info("Extracted API source %s: records=%d", source_name, count)
    except FileExistsError:
        record.update(
            status="skipped_existing",
            file_size_bytes=destination.stat().st_size if destination.exists() else None,
            warning_message="Destination appeared during extraction; existing file was not overwritten or verified.",
        )
        LOGGER.warning("API destination appeared during extraction; skipped without overwrite: %s", destination.name)
    except requests.HTTPError as exc:
        response = exc.response
        detail = ""
        if response is not None:
            try:
                body = response.json()
                errors = body.get("errors", {}) if isinstance(body, dict) else {}
                detail = "; ".join(
                    f"{key}: {', '.join(map(str, val)) if isinstance(val, list) else val}"
                    for key, val in errors.items()
                )
                if not detail and isinstance(body, dict):
                    detail = str(body.get("title", ""))
            except ValueError:
                detail = "Response body was not valid JSON."
            status_code = response.status_code
        else:
            status_code = "unknown"
        message = f"HTTP {status_code}: {detail or str(exc)}"
        record.update(status="failed", error_message=message)
        LOGGER.error("API extraction failed for %s: %s", source_name, message)
    except (requests.RequestException, ValueError, OSError) as exc:
        message = f"{type(exc).__name__}: {exc}"
        record.update(status="failed", error_message=message)
        LOGGER.error("API extraction failed for %s: %s", source_name, message)
    return record


def _write_manifest(records: list[dict[str, Any]]) -> None:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "extraction_timestamp": _timestamp(),
        "sources": records,
        "summary": {
            "source_count": len(records),
            "success_count": sum(item["status"] == "success" for item in records),
            "failed_count": sum(item["status"] == "failed" for item in records),
            "skipped_existing_count": sum(item["status"] == "skipped_existing" for item in records),
            "verified_existing_count": sum(item["status"] == "verified_existing" for item in records),
            "not_attempted_count": sum(item["status"] == "not_attempted" for item in records),
        },
    }
    with EXTRACTION_MANIFEST_PATH.open("w", encoding="utf-8") as output:
        json.dump(manifest, output, ensure_ascii=False, indent=2)
        output.write("\n")


def extract_sources() -> list[dict[str, Any]]:
    """Extract all configured sources, write the manifest, and return outcomes.

    CSV failures stop further extraction. API errors are recorded per source so
    another configured API may still be attempted. No transformation is run.
    """
    records: list[dict[str, Any]] = []
    for index, filename in enumerate(OLIST_CSV_FILES):
        try:
            records.append(_read_csv(filename))
        except ExtractionError as exc:
            error_record = getattr(exc, "record", None)
            if error_record is not None:
                records.append(error_record)
            else:
                records.append({**_base_record(filename), "status": "failed", "error_message": str(exc)})
            for remaining in OLIST_CSV_FILES[index + 1:]:
                skipped = _base_record(remaining, source_path=RAW_DATA_DIR / remaining)
                skipped.update(status="not_attempted", error_message="Stopped after an earlier required CSV failed.")
                records.append(skipped)
            for name, path, url in (
                ("Nager.Date public holidays 2018", NAGER_HOLIDAYS_PATH, NAGER_HOLIDAYS_URL),
                ("IBGE SIDRA population 2018", IBGE_POPULATION_PATH, IBGE_POPULATION_URL),
            ):
                skipped = _base_record(name, source_path=path, source_url=url)
                skipped.update(status="not_attempted", error_message="Stopped after a required CSV failed.")
                records.append(skipped)
            _write_manifest(records)
            raise

    nager_record = _inspect_existing_nager()
    if nager_record is None:
        nager_record = _extract_api(
            "Nager.Date public holidays 2018", NAGER_HOLIDAYS_URL,
            NAGER_HOLIDAYS_PATH, _validate_nager,
        )
    records.append(nager_record)
    ibge_record = _inspect_existing_ibge()
    if ibge_record is None:
        ibge_record = _extract_api(
            "IBGE SIDRA estimated population 2018 (n3)", IBGE_POPULATION_URL,
            IBGE_POPULATION_PATH, _validate_ibge,
        )
    records.append(ibge_record)
    _write_manifest(records)
    return records

