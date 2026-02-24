"""
Data ingestion for Sanctions Watcher Training Simulator.

Loads pre-calculated fuzzy match results from CSV or JSON (fuzzy_matches_results.*
or fallback to output/screening_alerts.*). Normalizes into a canonical structure
with match_id, sanctioned entity, and client profile for the training UI.
"""

import json
from pathlib import Path
from typing import Any

import pandas as pd

# Search order: project root and output dir
PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"
PREFERRED_NAMES = ("fuzzy_matches_results", "screening_alerts")
ACTIVE_TEST_PATH = PROJECT_ROOT / "active_test.json"
ACTIVE_TEST_BATCH_CSV = OUTPUT_DIR / "active_test_batch.csv"
TRAINING_LOGS_PATH = PROJECT_ROOT / "training_logs.csv"
FUZZY_MATCHES_CSV = OUTPUT_DIR / "fuzzy_matches.csv"


def _find_matches_file() -> Path | None:
    """Locate the first existing fuzzy matches file (CSV or JSON)."""
    for base in (PROJECT_ROOT, OUTPUT_DIR):
        for name in PREFERRED_NAMES:
            for ext in (".csv", ".json"):
                path = base / f"{name}{ext}"
                if path.exists():
                    return path
    return None


def _normalize_record(raw: dict[str, Any], index: int) -> dict[str, Any]:
    """
    Normalize a raw alert/record into canonical shape for the UI.
    Supports both backend screening_alerts schema and extended schema with DOB/IDs,
    plus OFAC-specific aliases/AKAs and remarks/crime description.
    """
    match_id = f"M-{index:03d}"
    # Aliases/AKAs: accept list or semicolon/comma-separated string
    aliases_raw = raw.get("aliases") or raw.get("akas") or raw.get("aka") or raw.get("sanctioned_aliases") or ""
    if isinstance(aliases_raw, list):
        aliases = "; ".join(str(a) for a in aliases_raw) if aliases_raw else "—"
    else:
        aliases = str(aliases_raw).strip() if aliases_raw else "—"
    # Remarks / crime description (reason for OFAC sanction)
    remarks = (
        raw.get("remarks") or raw.get("crime_description") or raw.get("ofac_remarks")
        or raw.get("sanction_reason") or raw.get("description") or "—"
    )
    remarks = str(remarks).strip() if remarks else "—"
    # Sanctioned entity: from watchlist
    sanctioned = {
        "name": raw.get("matched_entity_name") or raw.get("entity_name") or raw.get("sanctioned_name") or "—",
        "list_type": raw.get("list_type") or raw.get("list") or "—",
        "source": raw.get("watchlist_source") or raw.get("source") or "—",
        "dob": raw.get("sanctioned_dob") or raw.get("entity_dob") or "—",
        "ids": raw.get("sanctioned_ids") or raw.get("entity_ids") or "—",
        "aliases": aliases,
        "remarks": remarks,
    }
    # Client (dummy KYC profile) — client_id kept for internal use but hidden in UI
    def _str(val: Any) -> str:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return "—"
        s = str(val).strip()
        return s if s else "—"
    id_num = _str(raw.get("client_id_number") or raw.get("client_ids") or raw.get("ids") or raw.get("national_id"))
    client = {
        "name": _str(raw.get("customer_name") or raw.get("client_name") or raw.get("full_name")),
        "client_id": str(raw.get("client_id") or raw.get("id") or "—"),
        "country": _str(raw.get("country") or raw.get("residence_country")),
        "dob": _str(raw.get("client_dob") or raw.get("dob")),
        "nationality": _str(raw.get("client_nationality") or raw.get("nationality")),
        "id_number": id_num,
        "ids": id_num,
    }
    return {
        "match_id": match_id,
        "match_score": raw.get("match_score"),
        "evidence_hash": raw.get("evidence_hash"),
        "sanctioned": sanctioned,
        "client": client,
        "raw": raw,
    }


def load_precalculated_matches() -> tuple[pd.DataFrame | None, list[dict[str, Any]] | None, str | None]:
    """
    Load pre-calculated fuzzy matches from local file.

    Tries, in order:
      - fuzzy_matches_results.csv / .json (project root or output/)
      - screening_alerts.csv / .json (output/)

    Returns:
      - (df_display, normalized_records, error_message)
      - df_display: DataFrame suitable for st.dataframe (with match_id and key columns).
      - normalized_records: list of dicts with match_id, sanctioned, client for batch/review.
      - error_message: non-None if file not found or parse failed; then df and records are None.
    """
    path = _find_matches_file()
    if path is None:
        return (
            None,
            None,
            "No pre-calculated matches file found. Please run the backend pipeline first "
            "(e.g. `python main.py`) to generate output/screening_alerts.csv or .json, "
            "or place fuzzy_matches_results.csv / .json in the project or output folder.",
        )

    try:
        if path.suffix.lower() == ".json":
            with open(path, encoding="utf-8") as f:
                raw_list = json.load(f)  # file opened with encoding="utf-8"
            if not isinstance(raw_list, list):
                return None, None, f"Unsupported JSON structure in {path.name} (expected list of records)."
            records = [_normalize_record(r, i + 1) for i, r in enumerate(raw_list)]
        else:
            data = pd.read_csv(path, encoding="utf-8")  # explicit UTF-8 to avoid mojibake
            raw_list = data.to_dict("records")
            records = [_normalize_record(r, i + 1) for i, r in enumerate(raw_list)]

        if not records:
            return None, None, f"The file {path.name} is empty. Run the backend pipeline to generate matches."

        # Build display DataFrame (match_id + key columns for trainer)
        display_rows = []
        for r in records:
            display_rows.append({
                "match_id": r["match_id"],
                "sanctioned_name": r["sanctioned"]["name"],
                "list_type": r["sanctioned"]["list_type"],
                "client_name": r["client"]["name"],
                "client_id": r["client"]["client_id"],
                "match_score": r.get("match_score"),
            })
        df_display = pd.DataFrame(display_rows)
        return df_display, records, None

    except Exception as e:
        return None, None, f"Failed to load {path.name}: {e!s}. Run the backend pipeline first."


def load_raw_fuzzy_matches_df() -> pd.DataFrame | None:
    """Load raw fuzzy matches for Test Builder (fuzzy_matches.csv or screening_alerts.csv). Returns None if missing."""
    for path in (FUZZY_MATCHES_CSV, OUTPUT_DIR / "screening_alerts.csv"):
        if path.exists():
            try:
                return pd.read_csv(path, encoding="utf-8")
            except Exception:
                return None
    return None


def load_active_test_batch() -> tuple[list[dict[str, Any]] | None, str | None]:
    """
    Load the Trainer-curated batch from active_test_batch.csv (Test Builder output).
    Returns (list of normalized records for Analyst mode, error_message).
    If file missing or empty, returns (None, "No active training batch assigned. Please contact the Trainer.").
    """
    if not ACTIVE_TEST_BATCH_CSV.exists():
        return None, "No active training batch assigned. Please contact the Trainer."
    try:
        df = pd.read_csv(ACTIVE_TEST_BATCH_CSV, encoding="utf-8")
    except Exception as e:
        return None, f"Failed to load batch: {e!s}"
    if df.empty:
        return None, "No active training batch assigned. Please contact the Trainer."
    raw_list = df.to_dict("records")
    records = [_normalize_record(r, i + 1) for i, r in enumerate(raw_list)]
    return records, None
