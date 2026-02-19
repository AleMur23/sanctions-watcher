# 🛡️ Sanctions Watcher: AML Training & Algorithm Sandbox

🌍 **[Leer en Español](README.es.md)**

A local, deterministic sandbox environment designed to simulate Multi-Source Sanctions Screening. This project was built to train Level 1 KYC/AML Analysts and test fuzzy-matching calibration without exposing real-world Personally Identifiable Information (PII).

**Tech Stack:** Python, Pandas, SQLite, `thefuzz`, `Levenshtein` (C-optimized), `tqdm`, `requests`, hashlib.

## 🎯 The Business Case: Why build a Sandbox?
In the real world, enterprise compliance relies on established vendors (like World-Check or Neterium) for daily screening. However, compliance departments face two major challenges:
1. **Analyst Training:** Training new L1 analysts on how to discount False Positives requires realistic alerts. Using real client data violates data privacy policies.
2. **Algorithm Calibration:** Understanding the mathematical difference between an exact match and a fuzzy match (and how common names trigger false positives) is crucial for QA and tuning vendor thresholds. 

This project solves both by providing an offline, deterministic engine that mimics enterprise screening logic.

## 🏗️ Architecture & Features

- **Tiered Screening (CLI Options):** Configurable pipeline demonstrating risk-based approaches. Supports a fast, targeted scan (OFAC only) and a comprehensive, deep scan (Global PEPs).
- **Multi-Source Ingestion (`extractors.py`):** Dynamically fetches and standardizes live watchlists from the US Treasury (OFAC) and OpenSanctions (Global PEPs).
- **Mock PII Database (`setup_db.py`):** A local SQLite database generating 100 synthetic customer profiles. 
- **Deterministic Test Cases:** Intentionally planted high-risk targets to guarantee a 100% True Positive catch rate during testing.
- **Optimized Fuzzy Engine (`main.py`):** Uses `fuzz.token_set_ratio` backed by C-extensions (`Levenshtein`) and native Python structures to process millions of string comparisons efficiently.
- **Cryptographic Audit Trail:** Generates a SHA-256 hash for every generated alert to simulate regulatory lineage requirements.

## 🧠 The "Human-in-the-Loop" (HITL) Philosophy
If you run this engine, it will generate significantly more alerts than the planted targets. **This is by design.** The engine uses a threshold of 80%, which intentionally catches name collisions (e.g., a mock client named "Jose Silva" matching a sanctioned "Antonio Silva"). This produces the raw "False Positives" that L1 analysts face daily. The output is meant to be reviewed by a human (Human-in-the-Loop) using secondary identifiers (Nationality, DOB) for final disposition.

*Note: This raw alert output serves as the foundational data for an upcoming GenAI Compliance Agent project.*

## 🚀 How to Run

1. Clone the repository and navigate to the project folder.
2. Install the required dependencies:
   `pip install -r requirements.txt`
3. Generate the mock SQLite database (100 profiles):
   `python setup_db.py`
4. Run the screening engine. Choose your tier:
   - **Standard Scan** (Fast, OFAC only):
     `python main.py`
   - **Deep Scan** (Comprehensive, OFAC + Global PEPs):
     `python main.py --full-scan`
5. Check the `output` folder for the generated alerts (`screening_alerts.json`, `screening_alerts.csv`).