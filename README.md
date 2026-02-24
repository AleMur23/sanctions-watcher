# 🛡️ Sanctions Watcher

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.28+-red.svg)](https://streamlit.io/)
[![Pandas](https://img.shields.io/badge/pandas-2.0+-green.svg)](https://pandas.pydata.org/)

## Project Title & Overview

**Sanctions Watcher** is a robust **AML/Compliance Name Screening simulator** and **QA Training Tool**. It helps financial institutions train KYC/AML analysts, validate screening workflows, and audit screening decisions in a controlled environment.

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Language** | Python |
| **Frontend** | Streamlit |
| **ETL / Data** | Pandas |

---

## Core Features

### ETL & Data Engineering

- **Automated list ingestion** — OFAC and OpenSanctions list ingestion with configurable sources.
- **Fuzzy matching algorithms** — Name-based fuzzy matching with configurable thresholds.
- **Deterministic "True Hit" injection** — Injected known matches for testing and QA validation.
- **Strict UTF-8 encoding** — Full support for international aliases (Arabic, Cyrillic, Chinese).

### Analyst Mode (Screening UI)

- **Side-by-side comparison** — KYC customer profile vs. sanctioned entity in a single view.
- **Adaptive Dark/Light Mode** — Theme-aware panels to reduce visual fatigue.
- **Strict compliance routing** — Mandatory Justification Memo, PEP Risk and Sanctions Risk selectors before submitting a decision.
- **Transactional audit logging** — Every decision (Pass / Escalate / RFI) logged with timestamp and analyst name.

### Trainer/QA Mode (Management Dashboard)

- **Interactive dashboard** — Curate training batches from fuzzy match results.
- **"Sniper" toggle** — Isolate deterministic True Hits from false positives for focused test decks.
- **Session state persistence** — Checkbox selections survive filter changes when building test decks.
- **Randomized batch generation** — Shuffled case order so analysts do not receive a predictable sequence.

---

## Quick Start / Installation

Run the application locally with the following commands:

```bash
# Clone the repository
git clone https://github.com/YOUR_ORG/sanctions-watcher.git
cd sanctions-watcher

# Install dependencies
pip install -r requirements.txt

# Run the Streamlit app
streamlit run app.py
```

Then open the URL shown in the terminal (typically `http://localhost:8501`) and choose **Trainer Mode** or **Analyst Mode** from the landing page.

> **Note:** For a full screening pipeline (fuzzy matches, True Hit injection), run the backend first: `python main.py`. This generates the data used by the Trainer and Analyst UIs.

---

## License

See repository license file.
