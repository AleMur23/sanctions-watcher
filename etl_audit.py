"""
ETL Data Contracts and Audit Logging for Sanctions Watcher.

Validates data quality at each pipeline stage (Raw Extraction -> Normalization -> Final Output)
and appends reports to etl_audit.log. Uses pandas assertions and explicit checks;
optional pandera can be added later.
"""

from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

# Critical columns we must not drop; empty/null is tracked as data quality
CRITICAL_COLUMNS = ["dob", "aliases", "remarks", "ids"]

# Audit log path (next to output dir)
PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"
AUDIT_LOG_PATH = OUTPUT_DIR / "etl_audit.log"


def _empty_or_null_series(s: pd.Series) -> pd.Series:
    """Boolean series: True where value is null or empty string (after strip)."""
    if s is None or s.empty:
        return pd.Series(dtype=bool)
    return s.isna() | (s.astype(str).str.strip() == "")


def critical_missing_report(df: pd.DataFrame, critical: list[str] | None = None) -> dict[str, Any]:
    """
    Compute shape and missing/null/empty stats for critical columns.
    Returns dict with shape, row count, and for each critical column:
    - present: bool (column exists)
    - missing_count: int (null or empty string)
    - missing_pct: float 0-100
    """
    critical = critical or CRITICAL_COLUMNS
    report: dict[str, Any] = {
        "shape": df.shape if isinstance(df, pd.DataFrame) else (0, 0),
        "rows": len(df) if isinstance(df, pd.DataFrame) else 0,
        "columns": list(df.columns) if isinstance(df, pd.DataFrame) else [],
        "critical": {},
    }
    if not isinstance(df, pd.DataFrame) or df.empty:
        for col in critical:
            report["critical"][col] = {"present": False, "missing_count": 0, "missing_pct": 100.0}
        return report

    n = len(df)
    for col in critical:
        if col not in df.columns:
            report["critical"][col] = {"present": False, "missing_count": n, "missing_pct": 100.0}
            continue
        missing = _empty_or_null_series(df[col]).sum()
        report["critical"][col] = {
            "present": True,
            "missing_count": int(missing),
            "missing_pct": round(100.0 * missing / n, 2) if n else 0.0,
        }
    return report


def format_audit_report(stage: str, report: dict[str, Any], anomaly_flags: list[str] | None = None) -> str:
    """Turn report dict into a multi-line string for the log file."""
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "",
        "=" * 60,
        f"STAGE: {stage}",
        f"Timestamp: {ts}",
        "=" * 60,
        f"Shape: {report.get('shape', 'N/A')}",
        f"Rows: {report.get('rows', 0)}",
        f"Columns: {', '.join(report.get('columns', []))}",
        "",
        "Critical columns (DOB, Aliases, Remarks, IDs):",
    ]
    for col, stats in report.get("critical", {}).items():
        if stats.get("present"):
            lines.append(f"  - {col}: {stats['missing_count']} missing/empty ({stats['missing_pct']}%)")
        else:
            lines.append(f"  - {col}: COLUMN ABSENT (100% missing)")
    if anomaly_flags:
        lines.append("")
        lines.append("FLAGS:")
        for flag in anomaly_flags:
            lines.append(f"  ! {flag}")
    lines.append("")
    return "\n".join(lines)


def append_etl_audit_log(stage: str, report: dict[str, Any], anomaly_flags: list[str] | None = None) -> Path:
    """
    Append an ETL stage report to etl_audit.log.
    Creates OUTPUT_DIR and the log file if they do not exist.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    text = format_audit_report(stage, report, anomaly_flags)
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(text)
    return AUDIT_LOG_PATH


# ---------------------------------------------------------------------------
# Data contract assertions (pandas-based)
# ---------------------------------------------------------------------------
def validate_raw_extraction(df: pd.DataFrame, stage: str = "Raw Extraction") -> dict[str, Any]:
    """
    After raw extraction: assert critical columns exist, compute missing %.
    Returns report dict. Raises AssertionError if required columns are missing.
    """
    report = critical_missing_report(df)
    flags: list[str] = []

    # Contract: critical columns must be present (they may be mostly empty, but must exist)
    for col in CRITICAL_COLUMNS:
        if col not in df.columns:
            flags.append(f"CRITICAL: Column '{col}' is missing after {stage}")

    if report["rows"] == 0:
        flags.append("WARNING: DataFrame is empty")

    append_etl_audit_log(stage, report, flags if flags else None)

    # Strict: fail if columns missing
    for col in CRITICAL_COLUMNS:
        assert col in df.columns, f"Data contract violation: required column '{col}' missing after {stage}"

    return report


def validate_after_normalization(
    df: pd.DataFrame,
    stage: str = "After Normalization",
    previous_row_count: int | None = None,
    critical_columns: list[str] | None = None,
) -> dict[str, Any]:
    """
    After normalization/cleaning: check we didn't drop rows unexpectedly,
    and critical columns weren't wiped. Append report to audit log.
    critical_columns: use for alerts schema (e.g. sanctioned_dob, remarks) if different from default.
    """
    critical = critical_columns or CRITICAL_COLUMNS
    report = critical_missing_report(df, critical=critical)
    flags: list[str] = []

    if previous_row_count is not None and report["rows"] < previous_row_count:
        drop = previous_row_count - report["rows"]
        flags.append(f"Row drop: {previous_row_count} -> {report['rows']} ({drop} rows lost)")

    for col in critical:
        if col in df.columns:
            if report["critical"][col]["missing_pct"] == 100.0:
                flags.append(f"Column '{col}' is 100% null/empty (possible wipe during string manipulation)")
        else:
            flags.append(f"Column '{col}' missing after normalization")

    append_etl_audit_log(stage, report, flags if flags else None)
    return report


def validate_final_output(
    df: pd.DataFrame | list[dict[str, Any]],
    stage: str = "Final Output",
    critical_columns: list[str] | None = None,
) -> dict[str, Any]:
    """
    Validate final output before/after save: shape and critical columns retained.
    Accepts DataFrame or list of dicts (alerts). critical_columns: use for alerts
    (e.g. sanctioned_dob, remarks) when different from default.
    """
    critical = critical_columns or CRITICAL_COLUMNS
    if isinstance(df, list):
        if not df:
            report = critical_missing_report(pd.DataFrame(), critical=critical)
        else:
            report = critical_missing_report(pd.DataFrame(df), critical=critical)
    else:
        report = critical_missing_report(df, critical=critical)

    flags: list[str] = []
    if isinstance(df, list) and df:
        first = df[0]
        for key in ("matched_entity_name", "customer_name", "watchlist_source", "list_type"):
            if key not in first:
                flags.append(f"Final output missing key '{key}' for frontend")
    elif isinstance(df, pd.DataFrame) and not df.empty:
        for key in ("matched_entity_name", "customer_name", "watchlist_source", "list_type"):
            if key not in df.columns:
                flags.append(f"Final output missing column '{key}' for frontend")

    append_etl_audit_log(stage, report, flags if flags else None)
    return report
