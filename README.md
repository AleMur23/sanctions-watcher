# 🛡️ Sanctions Watcher: AML Training & Algorithm Sandbox

🌍 **[Leer en Español](README.es.md)**

A local, deterministic sandbox environment designed to simulate Multi-Source Sanctions Screening. This project was built to train Level 1 KYC/AML Analysts and test fuzzy-matching calibration without exposing real-world Personally Identifiable Information (PII).

**Tech Stack:** Python, Pandas, SQLite, `thefuzz`, `requests`, hashlib.

## 🎯 The Business Case: Why build a Sandbox?
In the real world, enterprise compliance relies on established vendors (like World-Check, Dow Jones, or Neterium) for daily screening. However, compliance departments face two major challenges:
1. **Analyst Training:** Training new L1 analysts on how to discount False Positives requires realistic alerts. Using real client data for training violates data privacy policies.
2. **Algorithm Calibration:** Understanding the mathematical difference between an exact match and a fuzzy match (and how common names trigger false positives) is crucial for QA and tuning vendor thresholds. 

This project solves both by providing an offline, deterministic engine that mimics enterprise screening logic.

## 🏗️ Architecture & Features

- **Multi-Source Ingestion (`extractors.py`):** Dynamically fetches and standardizes watchlists from the OFAC SDN list (live XML/CSV), UN Consolidated List, Argentine RePET (Terrorism), and global PEPs.
- **Mock PII Database (`setup_db.py`):** A local SQLite database generating 100 synthetic customer profiles. 
- **Deterministic Test Cases:** Intentionally planted 12 high-risk targets (3 per watchlist) to guarantee a 100% True Positive catch rate during testing.
- **Fuzzy Matching Engine (`main.py`):** Uses `fuzz.token_set_ratio` to simulate the leniency of real-world name-matching algorithms, intentionally triggering common-name collisions.
- **Cryptographic Audit Trail:** Generates a SHA-256 hash for every generated alert to simulate regulatory lineage requirements.

## 🧠 The "Human-in-the-Loop" (HITL) Philosophy
If you run this engine, it will generate significantly more alerts than the 12 planted targets. **This is by design.** The engine uses a threshold of 80%, which intentionally catches name collisions (e.g., a mock client named "Jose Silva" matching a sanctioned "Antonio Silva"). This produces the raw "False Positives" that L1 analysts face daily. The output is meant to be reviewed by a human (Human-in-the-Loop) using secondary identifiers (Nationality, DOB) for final disposition.

*Note: This raw alert output serves as the foundational data for an upcoming GenAI Compliance Agent project.*

## 🚀 How to Run

1. Clone the repository and navigate to the project folder.
2. Install the required dependencies:
   `pip install -r requirements.txt`
3. Generate the mock SQLite database (100 profiles):
   `python setup_db.py`
4. Run the screening engine:
   `python main.py`
5. Check the `/output` folder for the generated alerts in CSV/JSON format.