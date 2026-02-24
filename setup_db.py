"""
Mock database with deterministic test cases for the Sanctions Watcher pipeline.

Creates customers.db with a customers table (id, full_name, nationality,
residence_country, dob, national_id). Drops the table if it exists, recreates it,
and inserts exactly 100 records: 88 random low-risk names and 12 specific high-risk
targets aligned to OFAC, UN, RePET, and PEP watchlists for deterministic testing.
Exports the same dataset to output/customers.csv and output/customers.json.
"""

import json
import logging
import random
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "customers.db"
OUTPUT_DIR = Path(__file__).resolve().parent / "output"
CUSTOMERS_CSV = OUTPUT_DIR / "customers.csv"
CUSTOMERS_JSON = OUTPUT_DIR / "customers.json"

# 12 high-risk targets: OFAC (3), UN (3), RePET (3), PEP (3)
HIGH_RISK_RECORDS = [
    # OFAC targets
    ("Abdullah Ahmed", "Afghanistan", "UAE", "1975-08-12", "AFG-884721"),
    ("David Gomez Ortiz", "Colombia", "Mexico", "1982-03-19", "COL-662104"),
    ("Zafar Iqbal", "Pakistan", "UK", "1978-11-05", "PAK-331856"),
    # UN consolidated targets
    ("Hafiz Muhammad Saeed", "Pakistan", "Pakistan", "1950-06-05", "PAK-112233"),
    ("Abubakar Shekau", "Nigeria", "Nigeria", "1965-01-01", "NGA-445566"),
    ("Ibrahim Awwad", "Iraq", "Iraq", "1955-07-18", "IRQ-778899"),
    # RePET (Argentine) targets
    ("Mohsen Rabbani", "Iran", "Iran", "1954-03-20", "IRN-221144"),
    ("Ahmad Vahidi", "Iran", "Iran", "1958-06-22", "IRN-335577"),
    ("Ali Fallahijan", "Iran", "Iran", "1949-11-01", "IRN-998811"),
    # PEP targets
    ("Isabel dos Santos", "Angola", "UAE", "1973-04-20", "AGO-554433"),
    ("Jacob Zuma", "South Africa", "South Africa", "1942-04-12", "ZAF-667788"),
    ("Ricardo Martinelli", "Panama", "USA", "1952-03-11", "PAN-990022"),
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Realistic country list for Nationality / residence
COUNTRIES = (
    "Argentina", "Brazil", "USA", "Spain", "UK", "Colombia", "Mexico", "France",
    "Germany", "Italy", "Canada", "Australia", "Chile", "Peru", "Venezuela",
    "Netherlands", "Belgium", "Switzerland", "Portugal", "South Africa", "Japan",
    "Singapore", "Ireland", "New Zealand", "Sweden", "Norway", "Poland", "UAE",
)

# High-risk use fixed IDs; low-risk get verisimilar formats
def _random_id_number(seed_offset: int) -> str:
    """Generate a verisimilar ID: pure numeric, numeric-with-hyphens, or passport-style."""
    rng = random.Random(42 + seed_offset)
    style = rng.randint(1, 3)
    if style == 1:
        # Pure numeric 7–11 digits
        length = rng.randint(7, 11)
        return "".join(str(rng.randint(0, 9)) for _ in range(length))
    if style == 2:
        # Numeric with hyphens, e.g. 20-12345678-9
        a = rng.randint(10, 99)
        b = rng.randint(1000000, 99999999)
        c = rng.randint(0, 9)
        return f"{a}-{b}-{c}"
    # Passport style: 1 or 2 letters + 6–9 digits
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    n_letters = rng.randint(1, 2)
    prefix = "".join(rng.choice(letters) for _ in range(n_letters))
    n_digits = rng.randint(6, 9)
    digits = "".join(str(rng.randint(0, 9)) for _ in range(n_digits))
    return f"{prefix}{digits}"


def drop_and_create_table(conn: sqlite3.Connection) -> None:
    """Drop customers if it exists and create it with the required schema."""
    conn.execute("DROP TABLE IF EXISTS customers")
    conn.execute("""
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            full_name TEXT NOT NULL,
            nationality TEXT NOT NULL,
            residence_country TEXT NOT NULL,
            dob TEXT,
            national_id TEXT,
            Is_Injected_True_Hit INTEGER NOT NULL DEFAULT 0,
            Target_Sanction_ID TEXT NOT NULL DEFAULT ''
        )
    """)
    logger.info("Dropped (if exists) and created table customers")


def insert_low_risk_records(conn: sqlite3.Connection, count: int = 88, start_id: int = 1) -> None:
    """Insert random low-risk mock customer records."""
    first_names = (
        "James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael", "Linda",
        "William", "Elizabeth", "Richard", "Barbara", "Joseph", "Susan", "Thomas", "Jessica",
        "Charles", "Sarah", "Christopher", "Karen", "Daniel", "Lisa", "Matthew", "Nancy",
        "Anthony", "Betty", "Mark", "Margaret", "Donald", "Sandra", "Steven", "Ashley",
        "Paul", "Dorothy", "Andrew", "Kimberly", "Joshua", "Emily", "Kenneth", "Donna",
    )
    last_names = (
        "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
        "Rodriguez", "Martinez", "Hernandez", "Lopez", "Wilson", "Anderson", "Thomas", "Taylor",
        "Moore", "Jackson", "Martin", "Lee", "Thompson", "White", "Harris", "Clark", "Lewis",
        "Robinson", "Walker", "Young", "Hall", "Allen", "King", "Wright", "Scott", "Green",
    )
    random.seed(42)
    used_names: set[tuple[str, str]] = set()
    for i in range(count):
        first = random.choice(first_names)
        last = random.choice(last_names)
        while (first, last) in used_names:
            first = random.choice(first_names)
            last = random.choice(last_names)
        used_names.add((first, last))
        full_name = f"{first} {last}"
        nationality = random.choice(COUNTRIES)
        # 70% same as nationality (realistic for retail KYC); 30% different country
        if random.random() < 0.70:
            residence_country = nationality
        else:
            other = [c for c in COUNTRIES if c != nationality]
            residence_country = random.choice(other) if other else nationality
        year = random.randint(1940, 2005)
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        dob = f"{year}-{month:02d}-{day:02d}"
        national_id = _random_id_number(start_id + i)
        conn.execute(
            "INSERT INTO customers (id, full_name, nationality, residence_country, dob, national_id, Is_Injected_True_Hit, Target_Sanction_ID) VALUES (?, ?, ?, ?, ?, ?, 0, '')",
            (start_id + i, full_name, nationality, residence_country, dob, national_id),
        )
    logger.info("Inserted %d low-risk records (id %d–%d)", count, start_id, start_id + count - 1)


def insert_high_risk_records(conn: sqlite3.Connection, start_id: int = 89) -> None:
    """Insert the 12 high-risk target records (OFAC, UN, RePET, PEP). Tagged as True Hits with Target_Sanction_ID = canonical name for deterministic matching."""
    for i, row in enumerate(HIGH_RISK_RECORDS):
        full_name, nationality, residence_country, dob, national_id = row
        target_sanction_id = full_name.upper()
        conn.execute(
            "INSERT INTO customers (id, full_name, nationality, residence_country, dob, national_id, Is_Injected_True_Hit, Target_Sanction_ID) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (start_id + i, full_name, nationality, residence_country, dob, national_id, target_sanction_id),
        )
    logger.info("Inserted 12 high-risk target records (id %d–%d)", start_id, start_id + len(HIGH_RISK_RECORDS) - 1)


def export_customers_csv_json(db_path: Path = DB_PATH) -> None:
    """Export customers table to output/customers.csv and output/customers.json."""
    import pandas as pd
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path.resolve()))
    try:
        df = pd.read_sql_query("SELECT * FROM customers;", conn)
    finally:
        conn.close()
    if df.empty:
        logger.warning("No customers to export")
        return
    # utf-8-sig adds BOM so Excel opens without mojibake
    df.to_csv(CUSTOMERS_CSV, index=False, encoding="utf-8-sig")
    logger.info("Exported %d records to %s", len(df), CUSTOMERS_CSV.name)
    records = []
    for _, row in df.iterrows():
        r = {}
        for k, v in row.items():
            if pd.isna(v):
                r[k] = None
            elif hasattr(v, "item"):
                r[k] = v.item()
            else:
                r[k] = v
        records.append(r)
    with open(CUSTOMERS_JSON, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    logger.info("Exported %d records to %s", len(records), CUSTOMERS_JSON.name)


def setup_database(db_path: Path = DB_PATH) -> None:
    """Create the database, drop/recreate table, insert 100 records. Commits, exports CSV/JSON, closes."""
    db_path = db_path.resolve()
    logger.info("Setting up database at %s", db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        drop_and_create_table(conn)
        insert_low_risk_records(conn, count=88, start_id=1)
        insert_high_risk_records(conn, start_id=89)
        conn.commit()
        logger.info("Committed 100 records to customers")
    finally:
        conn.close()
    logger.info("Database setup complete")
    export_customers_csv_json(db_path)


if __name__ == "__main__":
    setup_database()
