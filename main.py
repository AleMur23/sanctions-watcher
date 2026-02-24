"""
Multi-Source Screening Engine (Sanctions Watcher).

ETL pipeline that loads customers from a local SQLite DB, fetches a unified
watchlist (OFAC + OpenSanctions, live data only) via WatchlistExtractor,
screens with fuzzy matching (token_set_ratio > 80), and outputs alerts with
watchlist source, DOB/aliases/remarks/IDs, and evidence hashing for audit.
Data contracts and etl_audit.log validate quality at each stage.
"""

import argparse
import hashlib
import json
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pandas as pd
from thefuzz import fuzz
from tqdm import tqdm

from extractors import WatchlistExtractor
from etl_audit import (
    append_etl_audit_log,
    critical_missing_report,
    validate_after_normalization,
    validate_final_output,
    validate_raw_extraction,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
FUZZ_MATCH_THRESHOLD = 80
OUTPUT_DIR = Path(__file__).resolve().parent / "output"
CUSTOMERS_DB = Path(__file__).resolve().parent / "customers.db"
OUTPUT_ALERTS_JSON = OUTPUT_DIR / "screening_alerts.json"
OUTPUT_ALERTS_CSV = OUTPUT_DIR / "screening_alerts.csv"
OUTPUT_FUZZY_MATCHES_CSV = OUTPUT_DIR / "fuzzy_matches.csv"
# Optional canonical output name for frontend (same content as screening_alerts)
SANCTIONS_DB_JSON = OUTPUT_DIR / "sanctions_db.json"

# High-risk target names for verification logging (all 12 test targets)
HIGH_RISK_TARGET_NAMES = {
    "Abdullah Ahmed", "David Gomez Ortiz", "Zafar Iqbal",
    "Hafiz Muhammad Saeed", "Abubakar Shekau", "Ibrahim Awwad",
    "Mohsen Rabbani", "Ahmad Vahidi", "Ali Fallahijan",
    "Isabel dos Santos", "Jacob Zuma", "Ricardo Martinelli",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# CUSTOMER DATA
# ---------------------------------------------------------------------------
def get_customer_data(db_path: Path = CUSTOMERS_DB) -> pd.DataFrame:
    """
    Load customer records from the local SQLite database for screening.

    Executes SELECT * FROM customers and maps id -> client_id,
    residence_country -> country so the rest of the pipeline receives a stable
    contract. Run setup_db.py first to create customers.db with 100 records.
    """
    if not db_path.exists():
        raise FileNotFoundError(
            f"Customer database not found at {db_path}. Run setup_db.py first to create customers.db."
        )
    conn = sqlite3.connect(str(db_path.resolve()))
    try:
        df = pd.read_sql_query("SELECT * FROM customers;", conn)
    finally:
        conn.close()
    if df.empty:
        logger.warning("customers table is empty")
        return df
    df = df.rename(columns={"id": "client_id", "residence_country": "country"})
    logger.info("Loaded %d customers from %s", len(df), db_path.name)
    return df


# ---------------------------------------------------------------------------
# SCREENING (multi-source watchlist)
# ---------------------------------------------------------------------------
def _max_match_score(customer_name: str, watchlist_list: list[dict[str, Any]], entity_col: str) -> int:
    """Return the highest token_set_ratio for customer_name against watchlist entity_name."""
    if not customer_name or not watchlist_list:
        return 0
    customer_upper = customer_name.strip().upper()
    if not customer_upper:
        return 0
    return max(
        (
            fuzz.token_set_ratio(customer_upper, str(wl.get(entity_col, "") or ""))
            for wl in watchlist_list
        ),
        default=0,
    )


def screen_customers_against_watchlist(
    customers_df: pd.DataFrame,
    watchlist_df: pd.DataFrame,
    threshold: int = FUZZ_MATCH_THRESHOLD,
) -> list[dict[str, Any]]:
    """
    Screen all customers against the master watchlist using token_set_ratio.
    Uses native Python lists (from .to_dict('records')) for the matching loop
    to avoid slow DataFrame iteration. Alerts include watchlist source and list_type.
    """
    if customers_df is None or customers_df.empty:
        logger.warning("No customers to screen")
        return []
    if watchlist_df is None or watchlist_df.empty:
        logger.warning("Watchlist is empty; no screening performed")
        return []
    name_col = "full_name" if "full_name" in customers_df.columns else customers_df.columns[0]
    entity_col = "entity_name" if "entity_name" in watchlist_df.columns else "entity_name"
    source_col = "source" if "source" in watchlist_df.columns else "source"
    list_type_col = "list_type" if "list_type" in watchlist_df.columns else "list_type"
    dob_col = "dob" if "dob" in watchlist_df.columns else None
    aliases_col = "aliases" if "aliases" in watchlist_df.columns else None
    remarks_col = "remarks" if "remarks" in watchlist_df.columns else None
    ids_col = "ids" if "ids" in watchlist_df.columns else None
    if entity_col not in watchlist_df.columns:
        logger.warning("Watchlist missing entity_name column; skipping screening")
        return []

    # Convert to native Python lists before the nested loop (much faster than iterating DataFrames)
    customers_list: list[dict[str, Any]] = customers_df.to_dict("records")
    watchlist_list: list[dict[str, Any]] = watchlist_df.to_dict("records")

    alerts: list[dict[str, Any]] = []
    for row in tqdm(customers_list, desc="Screening Customers"):
        customer_name = str(row.get(name_col, "")).strip()
        client_id = row.get("client_id", "")
        country = row.get("country", "")

        if customer_name in HIGH_RISK_TARGET_NAMES:
            best = _max_match_score(customer_name, watchlist_list, entity_col)
            logger.info(
                "High-risk target verification | name=%r | highest_score=%d | threshold=%d",
                customer_name, best, threshold,
            )

        for wl_row in watchlist_list:
            entity_name = str(wl_row.get(entity_col, "") or "").strip()
            if not entity_name:
                continue
            score = fuzz.token_set_ratio(customer_name.upper(), entity_name.upper())
            if score >= threshold:
                alert: dict[str, Any] = {
                    "client_id": str(client_id),
                    "customer_name": customer_name,
                    "country": str(country),
                    "watchlist_source": str(wl_row.get(source_col, "")),
                    "list_type": str(wl_row.get(list_type_col, "")),
                    "matched_entity_name": entity_name,
                    "match_score": score,
                    "threshold_used": threshold,
                }
                # Customer KYC fields for frontend
                alert["client_dob"] = str(row.get("dob", "") or "")
                alert["client_nationality"] = str(row.get("nationality", "") or "")
                alert["client_id_number"] = str(row.get("national_id", "") or "")
                # True-hit tagging for Test Builder (deterministic injected entities)
                alert["Is_Injected_True_Hit"] = bool(row.get("Is_Injected_True_Hit") or row.get("is_injected_true_hit"))
                alert["Target_Sanction_ID"] = str(row.get("Target_Sanction_ID") or row.get("target_sanction_id") or "")
                # Retain critical watchlist fields for frontend and audit
                alert["sanctioned_dob"] = str(wl_row.get(dob_col, "") or "") if dob_col else ""
                alert["sanctioned_aliases"] = str(wl_row.get(aliases_col, "") or "") if aliases_col else ""
                alert["remarks"] = str(wl_row.get(remarks_col, "") or "") if remarks_col else ""
                alert["sanctioned_ids"] = str(wl_row.get(ids_col, "") or "") if ids_col else ""
                alerts.append(alert)

    logger.info("Screening complete: %d alerts above threshold %d", len(alerts), threshold)
    return alerts


# ---------------------------------------------------------------------------
# AUDIT TRAIL
# ---------------------------------------------------------------------------
def get_evidence_hash(alert: dict[str, Any]) -> str:
    """
    Generate a deterministic SHA-256 hash for an alert record to support
    audit lineage and evidence integrity.
    """
    if not alert:
        raise ValueError("Alert must be a non-empty dict")
    canonical = json.dumps(alert, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def attach_evidence_hashes(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add evidence_hash to each alert for audit trail."""
    for a in alerts:
        a["evidence_hash"] = get_evidence_hash(a)
    return alerts


# ---------------------------------------------------------------------------
# LOAD
# ---------------------------------------------------------------------------
def ensure_output_dir() -> None:
    """Create output directory if it does not exist."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def save_alerts_to_json(alerts: list[dict[str, Any]], path: Path = OUTPUT_ALERTS_JSON) -> Path:
    """Save alerts to JSON for demo/audit; includes watchlist_source for verification."""
    ensure_output_dir()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(alerts, f, indent=2, default=str, ensure_ascii=False)
    logger.info("Saved %d alerts to %s", len(alerts), path)
    return path


def save_alerts_to_csv(alerts: list[dict[str, Any]], path: Path = OUTPUT_ALERTS_CSV) -> Path:
    """Save alerts to CSV for demo/export."""
    if not alerts:
        logger.info("No alerts to write to CSV")
        return path
    ensure_output_dir()
    pd.DataFrame(alerts).to_csv(path, index=False, encoding="utf-8-sig")  # BOM for Excel
    logger.info("Saved %d alerts to %s", len(alerts), path)
    return path


def load_alerts_to_postgres_simulation(alerts: list[dict[str, Any]]) -> None:
    """Simulate persisting alerts to PostgreSQL (source and list_type included)."""
    if not alerts:
        logger.info("No alerts to load (PostgreSQL simulation skipped)")
        return
    logger.info(
        "PostgreSQL simulation: would insert %d row(s) into screening_alerts (client_id, watchlist_source, list_type, match_score, evidence_hash, ...)",
        len(alerts),
    )
    for a in alerts:
        logger.debug(
            "  -> client_id=%s | source=%s | list_type=%s | score=%s",
            a.get("client_id"), a.get("watchlist_source"), a.get("list_type"), a.get("match_score"),
        )


# ---------------------------------------------------------------------------
# PIPELINE
# ---------------------------------------------------------------------------
def run_pipeline(
    full_scan: bool = False,
    match_threshold: int = FUZZ_MATCH_THRESHOLD,
    output_json: bool = True,
    output_csv: bool = True,
    simulate_pg: bool = True,
) -> list[dict[str, Any]]:
    """
    Run the multi-source screening pipeline: load customers from SQLite,
    build master watchlist (OFAC only, or OFAC + OpenSanctions if full_scan),
    screen with fuzzy matching, attach evidence hashes, and write alerts.
    """
    logger.info("Starting Multi-Source Screening Engine (full_scan=%s)", full_scan)
    try:
        customers = get_customer_data()
    except FileNotFoundError as e:
        logger.exception("Customer DB not found: %s", e)
        raise

    extractor = WatchlistExtractor()
    try:
        watchlist = extractor.get_master_watchlist(full_scan=full_scan)
    except Exception as e:
        logger.exception("Watchlist ingestion failed: %s", e)
        raise

    # Stage 1: Raw Extraction — data contract and audit
    if not watchlist.empty:
        validate_raw_extraction(watchlist, stage="Raw Extraction (Watchlist)")
    else:
        append_etl_audit_log("Raw Extraction (Watchlist)", critical_missing_report(pd.DataFrame()),
                            anomaly_flags=["WARNING: Watchlist is empty"])

    if watchlist.empty:
        logger.warning("Master watchlist is empty; screening will produce no alerts")

    alerts = screen_customers_against_watchlist(customers, watchlist, match_threshold)

    # Stage 2: After Normalization (screening output) — ensure we didn't drop critical fields
    ALERT_CRITICAL = ["sanctioned_dob", "sanctioned_aliases", "remarks", "sanctioned_ids"]
    if alerts:
        alerts_df = pd.DataFrame(alerts)
        validate_after_normalization(
            alerts_df,
            stage="After Normalization (Alerts)",
            previous_row_count=None,
            critical_columns=ALERT_CRITICAL,
        )
    else:
        append_etl_audit_log(
            "After Normalization (Alerts)",
            critical_missing_report(pd.DataFrame(), critical=ALERT_CRITICAL),
            anomaly_flags=["No alerts produced (zero matches above threshold)"],
        )

    alerts = attach_evidence_hashes(alerts)

    if output_json:
        save_alerts_to_json(alerts)
        # Canonical output for frontend (same content)
        save_alerts_to_json(alerts, path=SANCTIONS_DB_JSON)
    if output_csv:
        save_alerts_to_csv(alerts)
        save_alerts_to_csv(alerts, path=OUTPUT_FUZZY_MATCHES_CSV)
    if simulate_pg:
        load_alerts_to_postgres_simulation(alerts)

    # Stage 3: Final Output — confirm critical fields retained for frontend
    validate_final_output(alerts, stage="Final Output (Alerts)", critical_columns=ALERT_CRITICAL)

    # Summary by source for verification
    if alerts:
        by_source: dict[str, int] = {}
        for a in alerts:
            src = a.get("watchlist_source", "unknown")
            by_source[src] = by_source.get(src, 0) + 1
        logger.info("Alerts by watchlist source: %s", by_source)
    logger.info("Pipeline finished. Total alerts: %d", len(alerts))
    return alerts


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sanctions Watcher: Multi-Source Screening Engine (OFAC + optional OpenSanctions)."
    )
    parser.add_argument(
        "--full-scan",
        action="store_true",
        default=False,
        help="Include OpenSanctions bulk data (OFAC + OpenSanctions). Slower; for comprehensive/tiered screening.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    try:
        run_pipeline(full_scan=args.full_scan)
    except Exception as e:
        logger.exception("Pipeline failed: %s", e)
        sys.exit(1)
