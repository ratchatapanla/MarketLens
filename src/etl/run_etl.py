"""Run Phase 3.3 from Phase 3.2-approved local inputs only.

Command: ``python -m src.etl.run_etl``. This runner performs no HTTP calls and
does not access/create a DuckDB database.
"""

from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Any

from src.etl.config import (
    EXTRACTION_MANIFEST_PATH,
    IBGE_POPULATION_PATH,
    LOG_DIR,
    NAGER_HOLIDAYS_PATH,
    OLIST_CSV_FILES,
    PROJECT_ROOT,
)
from src.etl.transform import transform_data


LOGGER = logging.getLogger("ecommerce_intelligence.etl")


def configure_logging() -> Path:
    """Set process-wide console and UTF-8 file logging; return log path."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now().astimezone()
    log_path = LOG_DIR / f"etl_{started_at:%Y%m%d_%H%M%S}.log"
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()
    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S%z",
    )
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    return log_path


def _load_phase_3_2_sources() -> list[dict[str, Any]]:
    """Load the extraction manifest without requesting or refreshing sources."""
    manifest = json.loads(EXTRACTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    sources = manifest.get("sources")
    if not isinstance(sources, list):
        raise ValueError("Phase 3.2 extraction manifest has no sources list.")
    return sources


def _verify_approved_inputs(sources: list[dict[str, Any]]) -> None:
    """Require all raw files and both API files to be Phase 3.2-approved."""
    by_name = {item.get("source_name"): item for item in sources}
    for filename in OLIST_CSV_FILES:
        record = by_name.get(filename)
        path = PROJECT_ROOT / "data" / "raw" / filename
        if record is None or record.get("status") != "success" or not path.is_file():
            raise ValueError(f"Olist source is not approved by Phase 3.2: {filename}")
    for prefix, path in (("Nager.Date", NAGER_HOLIDAYS_PATH), ("IBGE", IBGE_POPULATION_PATH)):
        record = next((item for item in sources if item.get("source_name", "").startswith(prefix)), None)
        if record is None or record.get("status") not in {"success", "verified_existing"} or not path.is_file():
            raise ValueError(f"API source is not approved by Phase 3.2: {prefix}")
        if record.get("source_path") != path.relative_to(PROJECT_ROOT).as_posix():
            raise ValueError(f"API source path does not match Phase 3.2 manifest: {prefix}")


def main() -> int:
    """Transform only approved local sources, validate, and log final status."""
    configure_logging()
    started_at = datetime.now().astimezone()
    LOGGER.info("Phase 3.3 transformation started; no API calls will be made.")
    try:
        sources = _load_phase_3_2_sources()
        _verify_approved_inputs(sources)
        for record in sources:
            if record.get("status") == "verified_existing":
                LOGGER.info("Using Phase 3.2 verified existing source: %s", record.get("source_name"))
        transformation = transform_data(sources)
        status = transformation.get("status", "failed")
        LOGGER.info(
            "Phase 3.3 outputs=%d quarantine_records=%d validation=%s",
            len(transformation.get("outputs", [])),
            transformation.get("quarantine", {}).get("record_count", 0),
            "passed" if transformation.get("validation", {}).get("passed") else "failed",
        )
        exit_code = 0 if status == "success" else 1
    except Exception:
        LOGGER.exception("Phase 3.3 transformation failed.")
        status = "completed_with_errors"
        exit_code = 1

    ended_at = datetime.now().astimezone()
    LOGGER.info(
        "Phase 3.3 transformation ended. status=%s elapsed_seconds=%.3f",
        status,
        (ended_at - started_at).total_seconds(),
    )
    logging.shutdown()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

