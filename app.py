"""
Sanctions Watcher — Training Simulator (Streamlit UI).

Frontend for Junior KYC Analysts to practice reviewing fuzzy matches.
Data is loaded from pre-calculated results (run backend pipeline first).
"""

import json
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st

# Wide layout MUST be the first Streamlit command (full screen, ~25%+ wider panels)
st.set_page_config(layout="wide", page_title="Sanctions Watcher — Training Simulator")

from data_loader import (
    ACTIVE_TEST_BATCH_CSV,
    ACTIVE_TEST_PATH,
    TRAINING_LOGS_PATH,
    load_active_test_batch,
    load_precalculated_matches,
    load_raw_fuzzy_matches_df,
)

# ---------------------------------------------------------------------------
# Session state & constants
# ---------------------------------------------------------------------------
def init_session_state() -> None:
    if "role" not in st.session_state:
        st.session_state.role = None  # "trainer" | "analyst"
    if "analyst_name" not in st.session_state:
        st.session_state.analyst_name = ""
    if "current_case_idx" not in st.session_state:
        st.session_state.current_case_idx = 0
    if "batch_records" not in st.session_state:
        st.session_state.batch_records = []
    if "decisions" not in st.session_state:
        st.session_state.decisions = {}  # match_id -> "Pass" | "Escalate" | "RFI"
    if "batch_completed" not in st.session_state:
        st.session_state.batch_completed = False
    if "validation_error" not in st.session_state:
        st.session_state.validation_error = None
    if "current_match_id" not in st.session_state:
        st.session_state.current_match_id = ""


# Form state keys for compliance inputs (reset on successful decision)
FORM_MEMO_KEY = "memo_input"
FORM_PEP_KEY = "pep_input"
FORM_SANCTIONS_KEY = "sanctions_input"

VALIDATION_MSG = "You must complete the Memo and both Risk classifications before submitting."


def handle_decision(decision_type: str) -> None:
    """
    Callback for Pass/Escalate/RFI buttons. Runs validation, logs if valid, clears form, advances case.
    Uses st.session_state.current_match_id (set when rendering the case).
    """
    match_id = st.session_state.get("current_match_id", "")
    if not match_id:
        st.session_state.validation_error = "Session state lost; please return to the main menu and re-enter."
        return
    memo = (st.session_state.get(FORM_MEMO_KEY) or "").strip()
    pep = st.session_state.get(FORM_PEP_KEY) or ""
    sanctions = st.session_state.get(FORM_SANCTIONS_KEY) or ""
    if not memo:
        st.session_state.validation_error = VALIDATION_MSG
        return
    if not pep or pep == "":
        st.session_state.validation_error = VALIDATION_MSG
        return
    if not sanctions or sanctions == "":
        st.session_state.validation_error = VALIDATION_MSG
        return
    analyst_name = st.session_state.get("analyst_name", "")
    append_training_log_row(analyst_name, match_id, decision_type, pep, sanctions, memo)
    st.session_state.decisions[match_id] = decision_type
    st.session_state[FORM_MEMO_KEY] = ""
    st.session_state[FORM_PEP_KEY] = ""
    st.session_state[FORM_SANCTIONS_KEY] = ""
    st.session_state.validation_error = None
    st.session_state.current_case_idx += 1


# ---------------------------------------------------------------------------
# Persistence: active_test.json & training_logs.csv
# ---------------------------------------------------------------------------
def load_active_batch() -> list[str] | None:
    """Load list of match_ids from active_test.json. Returns None if file missing or invalid."""
    if not ACTIVE_TEST_PATH.exists():
        return None
    try:
        with open(ACTIVE_TEST_PATH, encoding="utf-8") as f:
            data = json.load(f)  # encoding=utf-8 for correct decoding
        ids = data.get("match_ids") if isinstance(data, dict) else data
        if isinstance(ids, list) and ids:
            return ids
        return None
    except Exception:
        return None


def save_active_batch(match_ids: list[str]) -> None:
    import json
    ACTIVE_TEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(ACTIVE_TEST_PATH, "w", encoding="utf-8") as f:
        json.dump({"match_ids": match_ids}, f, indent=2, ensure_ascii=False)


def load_training_logs() -> pd.DataFrame:
    """Load training_logs.csv (transactional flat file). Create empty if missing."""
    if not TRAINING_LOGS_PATH.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(TRAINING_LOGS_PATH, encoding="utf-8")  # explicit UTF-8
    except Exception:
        return pd.DataFrame()


LOG_COLUMNS = ["Timestamp", "Analyst_Name", "Match_ID", "Decision", "PEP_Risk", "Sanctions_Risk", "Memo"]


def append_training_log_row(
    analyst_name: str,
    match_id: str,
    decision: str,
    pep_risk: str,
    sanctions_risk: str,
    memo: str,
) -> None:
    """Append one transactional row to training_logs.csv. Creates file and header if missing."""
    row = {
        "Timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "Analyst_Name": analyst_name,
        "Match_ID": match_id,
        "Decision": decision,
        "PEP_Risk": pep_risk,
        "Sanctions_Risk": sanctions_risk,
        "Memo": memo,
    }
    TRAINING_LOGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    df = load_training_logs()
    if df.empty or not all(c in df.columns for c in LOG_COLUMNS):
        df = pd.DataFrame(columns=LOG_COLUMNS)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    df[LOG_COLUMNS].to_csv(TRAINING_LOGS_PATH, index=False, encoding="utf-8-sig")  # BOM for Excel


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def render_landing() -> None:
    st.title("🛡️ Sanctions Watcher — Training Simulator")
    st.markdown("Practice reviewing fuzzy sanctions matches. Select your role to continue.")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("👔 **Trainer Mode**", use_container_width=True):
            st.session_state.role = "trainer"
            st.rerun()
    with col2:
        if st.button("📋 **Analyst Mode**", use_container_width=True):
            st.session_state.role = "analyst"
            st.rerun()


def render_trainer_mode() -> None:
    st.title("👔 Trainer Mode")
    if st.button("← Back to role selection"):
        st.session_state.role = None
        st.rerun()

    # ---- Test Builder: load raw fuzzy matches ----
    st.subheader("Test Builder")
    df_raw = load_raw_fuzzy_matches_df()
    if df_raw is None or df_raw.empty:
        st.warning("No fuzzy matches data found. Run the backend pipeline first: `python main.py`")
        st.info("This will generate output/fuzzy_matches.csv (or output/screening_alerts.csv).")
        st.markdown("---")
        _render_trainer_training_logs()
        return

    # Stable unique ID per row (before any filtering) so selection persists across filter toggles
    if "Match_ID" not in df_raw.columns:
        df_raw.insert(0, "Match_ID", [f"M-{i:04d}" for i in range(len(df_raw))])

    # Persistent selection state (survives filter changes)
    if "selected_match_ids" not in st.session_state:
        st.session_state.selected_match_ids = set()

    # Ensure True Hit columns exist (legacy files may not have them)
    if "Is_Injected_True_Hit" not in df_raw.columns:
        df_raw["Is_Injected_True_Hit"] = False
    if "Target_Sanction_ID" not in df_raw.columns:
        df_raw["Target_Sanction_ID"] = ""
    df_raw["Is_Injected_True_Hit"] = df_raw["Is_Injected_True_Hit"].fillna(False).astype(bool)
    df_raw["Target_Sanction_ID"] = df_raw["Target_Sanction_ID"].fillna("").astype(str)

    # Filters: Text Search and Isolate Injected True Hits only (no score slider)
    c1, c2 = st.columns([1, 1])
    with c1:
        search_text = st.text_input("Search by Name or Nationality", placeholder="e.g. Ahmed or Spain")
    with c2:
        isolate_true_hits = st.toggle("🎯 Isolate Injected True Hits")

    # Apply filters
    if isolate_true_hits:
        match_col = "matched_entity_name"
        df_filtered = df_raw[
            (df_raw["Is_Injected_True_Hit"] == True)
            & (df_raw["Target_Sanction_ID"].str.strip().str.upper() == df_raw[match_col].fillna("").astype(str).str.strip().str.upper())
        ].copy()
    else:
        df_filtered = df_raw.copy()
        if search_text and search_text.strip():
            q = search_text.strip().lower()
            name_col = "customer_name" if "customer_name" in df_filtered.columns else "full_name"
            nat_col = "client_nationality" if "client_nationality" in df_filtered.columns else "nationality"
            mask = False
            if name_col in df_filtered.columns:
                mask = mask | df_filtered[name_col].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            if nat_col in df_filtered.columns:
                mask = mask | df_filtered[nat_col].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            if "matched_entity_name" in df_filtered.columns:
                mask = mask | df_filtered["matched_entity_name"].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            df_filtered = df_filtered[mask]

    # Select_for_Test from persistent state (so checkboxes survive filter toggle)
    df_filtered = df_filtered.copy()
    df_filtered.insert(0, "Select_for_Test", df_filtered["Match_ID"].isin(st.session_state.selected_match_ids))
    # Columns to hide from Trainer (cheat metadata)
    cheat_cols = ["Is_Injected_True_Hit", "Target_Sanction_ID"]
    df_display = df_filtered.drop(columns=[c for c in cheat_cols if c in df_filtered.columns], errors="ignore")

    st.caption(f"Showing {len(df_display)} row(s). Check rows to include in the training batch, then click Create Training Batch.")
    edited_df = st.data_editor(
        df_display,
        use_container_width=True,
        hide_index=True,
        column_config={"Select_for_Test": st.column_config.CheckboxColumn("Select for Test", default=False)},
        disabled=[c for c in df_display.columns if c != "Select_for_Test"],
    )

    # Sync data_editor edits back to persistent selection state
    for _, row in edited_df.iterrows():
        mid = row.get("Match_ID")
        if mid is None or (isinstance(mid, float) and pd.isna(mid)):
            continue
        mid = str(mid).strip()
        if row.get("Select_for_Test") is True:
            st.session_state.selected_match_ids.add(mid)
        else:
            st.session_state.selected_match_ids.discard(mid)

    if st.button("Create Training Batch"):
        if not st.session_state.selected_match_ids:
            st.error("Select at least one row (check Select_for_Test) to create the batch.")
        else:
            # Build batch from FULL unfiltered df_raw by selected Match_IDs
            out = df_raw[df_raw["Match_ID"].isin(st.session_state.selected_match_ids)].copy()
            out = out.drop(columns=["Select_for_Test"], errors="ignore")
            for c in cheat_cols:
                out = out.drop(columns=[c], errors="ignore")
            shuffled_df = out.sample(frac=1, random_state=None).reset_index(drop=True)
            ACTIVE_TEST_BATCH_CSV.parent.mkdir(parents=True, exist_ok=True)
            shuffled_df.to_csv(ACTIVE_TEST_BATCH_CSV, index=False, encoding="utf-8")
            st.success(f"Training batch saved: {len(shuffled_df)} case(s) → {ACTIVE_TEST_BATCH_CSV.name}. Analysts can start in Analyst Mode.")
            st.session_state.selected_match_ids = set()

    st.markdown("---")
    _render_trainer_training_logs()


def _render_trainer_training_logs() -> None:
    """Render the Training records (Analyst decisions) section with metrics and dataframe."""
    st.subheader("Training records (Analyst decisions)")
    try:
        if not TRAINING_LOGS_PATH.exists():
            df_logs = pd.DataFrame()
        else:
            df_logs = pd.read_csv(TRAINING_LOGS_PATH, encoding="utf-8")  # explicit UTF-8
    except FileNotFoundError:
        df_logs = pd.DataFrame()
    except Exception:
        df_logs = pd.DataFrame()

    if df_logs is None or df_logs.empty:
        st.info("No training records found yet.")
    else:
        total = len(df_logs)
        decision_col = "Decision" if "Decision" in df_logs.columns else df_logs.columns[0]
        passed = int((df_logs[decision_col] == "Pass").sum()) if decision_col in df_logs.columns else 0
        escalated = int((df_logs[decision_col] == "Escalate").sum()) if decision_col in df_logs.columns else 0
        rfi = int((df_logs[decision_col] == "RFI").sum()) if decision_col in df_logs.columns else 0
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Total Cases Reviewed", total)
        with m2:
            st.metric("Total Passed", passed)
        with m3:
            st.metric("Total Escalated", escalated)
        with m4:
            st.metric("Total RFIs", rfi)
        st.dataframe(df_logs, use_container_width=True)


def render_analyst_mode() -> None:
    st.title("📋 Analyst Mode")
    if st.button("← Back to role selection"):
        st.session_state.role = None
        st.session_state.analyst_name = ""
        st.session_state.batch_records = []
        st.session_state.current_case_idx = 0
        st.session_state.decisions = {}
        st.session_state.batch_completed = False
        st.rerun()

    analyst_name = st.text_input("Analyst Name", value=st.session_state.analyst_name, placeholder="Enter your name")
    if not analyst_name or not analyst_name.strip():
        st.info("Enter your name to start the training batch.")
        return

    st.session_state.analyst_name = analyst_name.strip()

    batch_records, batch_err = load_active_test_batch()
    if batch_err or not batch_records:
        st.info(batch_err or "No active training batch assigned. Please contact the Trainer.")
        return

    # Lazy init batch state when starting or when batch changed
    if not st.session_state.batch_records or st.session_state.batch_completed:
        st.session_state.batch_records = batch_records
        st.session_state.current_case_idx = 0
        st.session_state.decisions = {}
        st.session_state.batch_completed = False

    active_test_cases = st.session_state.batch_records
    total = len(active_test_cases)

    # 1. Check if the test is finished FIRST — don't render review UI
    if st.session_state.current_case_idx >= total:
        st.session_state.batch_completed = True
        st.success("🎉 Training Session Completed!")
        st.balloons()
        if st.button("Return to main menu"):
            st.session_state.role = None
            st.session_state.batch_records = []
            st.session_state.current_case_idx = 0
            st.session_state.decisions = {}
            st.session_state.batch_completed = False
            st.rerun()
        return

    # 2. Test NOT finished: dynamic progress and render case review
    progress_val = min(1.0, st.session_state.current_case_idx / total) if total else 0.0
    st.progress(progress_val, text=f"Reviewing case {st.session_state.current_case_idx + 1} of {total}")

    case = active_test_cases[st.session_state.current_case_idx]
    match_id = case["match_id"]
    st.session_state.current_match_id = match_id
    sanctioned = case["sanctioned"]
    client = case["client"]

    # Panels use Streamlit theme variables so they adapt to native Light/Dark
    st.markdown(
        """
        <style>
        .sanctioned-entity-panel, .kyc-customer-panel {
            background-color: var(--secondary-background-color) !important;
            color: var(--text-color) !important;
        }
        .sanctioned-entity-panel p, .kyc-customer-panel p,
        .sanctioned-entity-panel strong, .kyc-customer-panel strong {
            color: var(--text-color) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    left, right = st.columns(2)
    with left:
        st.markdown("#### Sanctioned Entity (The Match)")
        sanctioned_aliases = sanctioned.get("aliases", "—")
        sanctioned_remarks = sanctioned.get("remarks", "—")
        st.markdown(
            """
            <div class="sanctioned-entity-panel" style="
                border-left: 4px solid #c53030;
                padding: 1rem;
                border-radius: 6px;
                margin-bottom: 1rem;
            ">
                <p><strong>Name</strong><br/>{name}</p>
                <p><strong>List / Type</strong><br/>{list_type}</p>
                <p><strong>Source</strong><br/>{source}</p>
                <p><strong>DOB</strong><br/>{dob}</p>
                <p><strong>IDs</strong><br/>{ids}</p>
                <p><strong>Aliases / AKAs</strong><br/>{aliases}</p>
                <p><strong>Remarks / Crime Description</strong><br/>{remarks}</p>
            </div>
            """.format(
                name=sanctioned["name"],
                list_type=sanctioned["list_type"],
                source=sanctioned["source"],
                dob=sanctioned["dob"],
                ids=sanctioned["ids"],
                aliases=sanctioned_aliases,
                remarks=sanctioned_remarks,
            ),
            unsafe_allow_html=True,
        )
        if case.get("match_score") is not None:
            st.metric("Match score", f"{case['match_score']}")

    with right:
        st.markdown("#### Client KYC Profile")
        def _na(val):
            if val is None: return "N/A"
            s = str(val).strip()
            return "N/A" if s in ("", "—") else s
        customer_name = _na(client.get("name"))
        customer_dob = _na(client.get("dob"))
        customer_nationality = _na(client.get("nationality") or client.get("country"))
        customer_id_number = _na(client.get("id_number") or client.get("ids"))
        customer_country = _na(client.get("country"))
        st.markdown(
            """
            <div class="kyc-customer-panel" style="
                border-left: 4px solid #4a5568;
                padding: 1rem;
                border-radius: 6px;
                margin-bottom: 1rem;
            ">
                <p><strong>Name</strong><br/>{name}</p>
                <p><strong>DOB</strong><br/>{dob}</p>
                <p><strong>Nationality</strong><br/>{nationality}</p>
                <p><strong>Country of residence</strong><br/>{country}</p>
                <p><strong>ID Number</strong><br/>{id_number}</p>
            </div>
            """.format(
                name=customer_name,
                dob=customer_dob,
                nationality=customer_nationality,
                country=customer_country,
                id_number=customer_id_number,
            ),
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.markdown("**Compliance & justification**")
    memo = st.text_area(
        "Memo (Justification)",
        placeholder="Provide justification for your decision...",
        height=100,
        key=FORM_MEMO_KEY,
    )
    risk_col1, risk_col2 = st.columns(2)
    with risk_col1:
        pep_risk = st.selectbox("PEP Risk", options=["", "PEP", "NO PEP"], index=0, key=FORM_PEP_KEY)
    with risk_col2:
        sanctions_risk = st.selectbox(
            "Sanctions/Adverse Media Risk",
            options=["", "CLEAN", "ADVERSE MEDIA", "SANCTIONS"],
            index=0,
            key=FORM_SANCTIONS_KEY,
        )
    if st.session_state.get("validation_error"):
        st.warning(st.session_state.validation_error)
    st.markdown("**Your decision**")
    st.markdown(
        """
        <style>
        .decision-btns-block ~ * [data-testid="column"]:nth-of-type(1) button {
            background-color: #22c55e !important; color: #ffffff !important; border: none !important; width: 100%%;
        }
        .decision-btns-block ~ * [data-testid="column"]:nth-of-type(2) button {
            background-color: #ef4444 !important; color: #ffffff !important; border: none !important; width: 100%%;
        }
        .decision-btns-block ~ * [data-testid="column"]:nth-of-type(3) button {
            background-color: #eab308 !important; color: #1f2937 !important; border: none !important; width: 100%%;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown('<span class="decision-btns-block" style="display:none"></span>', unsafe_allow_html=True)
    btn_col1, btn_col2, btn_col3, _ = st.columns([1, 1, 1, 2])
    with btn_col1:
        st.button("Pass", on_click=handle_decision, args=("Pass",), use_container_width=True)
    with btn_col2:
        st.button("Escalate", on_click=handle_decision, args=("Escalate",), use_container_width=True)
    with btn_col3:
        st.button("RFI", on_click=handle_decision, args=("RFI",), use_container_width=True)


def main() -> None:
    init_session_state()
    if st.session_state.role is None:
        render_landing()
        return
    if st.session_state.role == "trainer":
        render_trainer_mode()
        return
    if st.session_state.role == "analyst":
        render_analyst_mode()
        return


if __name__ == "__main__":
    main()
