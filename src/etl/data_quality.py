"""Small constructors for auditable Phase 3.3 quality and quarantine rows.

These helpers avoid row-level data in application logs; detailed source values
belong only in the protected quarantine output when necessary.
"""

from typing import Any


def make_quality_record(source_name: str, metric: str, count: int,
                        details: str = "") -> dict[str, Any]:
    """Build one aggregate data-quality metric row."""
    return {
        "source_name": source_name,
        "metric": metric,
        "count": int(count),
        "details": details,
    }


def make_quarantine_record(source_name: str, source_row_number: int | None,
                           source_record_key: str, field_name: str,
                           raw_value: Any, reason: str,
                           details: str = "") -> dict[str, Any]:
    """Build a quarantine row without mutating its source record."""
    value = "" if raw_value is None else str(raw_value)
    return {
        "source_name": source_name,
        "source_row_number": source_row_number,
        "source_record_key": source_record_key,
        "field_name": field_name,
        "raw_value": value,
        "reason": reason,
        "details": details,
    }

