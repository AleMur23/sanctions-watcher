"""
Mock database with deterministic test cases for the Sanctions Watcher pipeline.

Creates customers.db with a customers table (id, full_name, nationality,
residence_country, dob, national_id). Drops the table if it exists, recreates it,
and inserts exactly 100 records: 88 random low-risk names and 12 specific high-risk
targets aligned to OFAC, UN, RePET, and PEP watchlists for deterministic testing.
"""

import logging
import random
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "customers.db"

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
            national_id TEXT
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
    countries = (
        "USA", "UK", "Canada", "Germany", "France", "Spain", "Australia", "Singapore",
        "Japan", "Italy", "Netherlands", "Sweden", "Ireland", "New Zealand", "Belgium",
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
        nationality = random.choice(countries)
        residence_country = random.choice(countries)
        year = random.randint(1960, 2000)
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        dob = f"{year}-{month:02d}-{day:02d}"
        national_id = f"ID-{random.randint(100000, 999999)}"
        conn.execute(
            "INSERT INTO customers (id, full_name, nationality, residence_country, dob, national_id) VALUES (?, ?, ?, ?, ?, ?)",
            (start_id + i, full_name, nationality, residence_country, dob, national_id),
        )
    logger.info("Inserted %d low-risk records (id %d–%d)", count, start_id, start_id + count - 1)


def insert_high_risk_records(conn: sqlite3.Connection, start_id: int = 89) -> None:
    """Insert the 12 high-risk target records (OFAC, UN, RePET, PEP)."""
    for i, row in enumerate(HIGH_RISK_RECORDS):
        full_name, nationality, residence_country, dob, national_id = row
        conn.execute(
            "INSERT INTO customers (id, full_name, nationality, residence_country, dob, national_id) VALUES (?, ?, ?, ?, ?, ?)",
            (start_id + i, full_name, nationality, residence_country, dob, national_id),
        )
    logger.info("Inserted 12 high-risk target records (id %d–%d)", start_id, start_id + len(HIGH_RISK_RECORDS) - 1)


def setup_database(db_path: Path = DB_PATH) -> None:
    """Create the database, drop/recreate table, insert 100 records. Commits and closes."""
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


if __name__ == "__main__":
    setup_database()
