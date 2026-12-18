# ETL Scaffold Execution Guide

## Purpose

Phase 3.1 established the package structure. Phase 3.3 adds transformations that use only local sources approved in `data/staging/extraction_manifest.json`. The runner does not call APIs, modify raw files, or create DuckDB files/tables. Each run writes to unique timestamped output folders under `data/processed/`, `data/quarantine/`, and `data/staging/`, plus a log under `data/logs/`.

## Project layout

```text
src/
├── __init__.py
└── etl/
    ├── __init__.py
    ├── config.py
    ├── extract.py
    ├── transform.py
    ├── data_quality.py
    ├── validate.py
    └── run_etl.py
data/
├── raw/          # Existing source files; never modified by this scaffold
├── staging/      # Existing directory; no data written yet
├── processed/    # Existing directory; no data written yet
├── quarantine/   # Future rejected/ambiguous rows
└── logs/         # Timestamped runner logs
```

## Configuration

`src/etl/config.py` resolves `PROJECT_ROOT` from the module file location with `pathlib.Path`, so configured paths do not depend on the caller's working directory. It defines `RAW_DATA_DIR`, `STAGING_DIR`, `PROCESSED_DIR`, `QUARANTINE_DIR`, `LOG_DIR`, and the nine Olist CSV filenames in `OLIST_CSV_FILES`.

## Run from the project root

```powershell
python -m src.etl.run_etl
```

The runner checks the Phase 3.2 manifest, transforms each source independently, writes a transformation manifest/data quality report/quarantine file, and validates output row/column counts and key grains. IDs and postal prefixes are read as strings. Console output and a timestamped UTF-8 log are written under `data/logs/`. Logs contain source names and counts, not row-level identifiers, customer names, addresses, or review text.

## Dependencies

Checked in the current Python environment: `pandas` and `requests` are available. No dependencies were installed. Phase 3.3 uses Pandas for type conversion and CSV processing. `requests` is used only by the separate extraction stage; the Phase 3.3 runner does not make HTTP requests.

DuckDB is not checked or needed for this setup phase. No database or table is created.

## Next implementation phase

Phase 3.3 stops before warehouse loading. Do not join payment or review grain into sales, resolve ambiguous geolocation by guessing, or extrapolate 2018 holidays. Review its transformation report, manifest, quality report, quarantine records, and validation tests before authorizing Phase 3.4.
