"""
Watchlist ingestion for the Multi-Source Screening Engine.

Provides WatchlistExtractor to download and standardize live watchlist sources
(OFAC SDN, OpenSanctions) into a single master DataFrame with columns:
source, entity_name, list_type, dob, aliases, remarks, ids.
All data is from real, live endpoints only.
"""

import logging
import xml.etree.ElementTree as ET
from io import StringIO
from typing import Any

import pandas as pd
import requests

logger = logging.getLogger(__name__)

OFAC_SDN_XML_URL = "https://www.treasury.gov/ofac/downloads/sdn.xml"
OPENSANCTIONS_DEFAULT_CSV = "https://data.opensanctions.org/datasets/latest/default/targets.simple.csv"
OPENSANCTIONS_PEPS_CSV = "https://data.opensanctions.org/datasets/latest/peps/targets.simple.csv"
REQUEST_TIMEOUT_SEC = 60  # OpenSanctions bulk can be slow

# Standard watchlist columns (critical for data contracts and frontend)
WATCHLIST_COLUMNS = ["source", "entity_name", "list_type", "dob", "aliases", "remarks", "ids"]


def _standardize(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Ensure all standard columns exist; fill missing with empty string."""
    if not rows:
        return pd.DataFrame(columns=WATCHLIST_COLUMNS)
    df = pd.DataFrame(rows)
    for col in WATCHLIST_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    return df[WATCHLIST_COLUMNS]


class WatchlistExtractor:
    """
    Downloads and standardizes live watchlist sources (OFAC, OpenSanctions)
    into a single master DataFrame (source, entity_name, list_type).
    Uses only real, live data; no simulated lists.
    """

    def __init__(
        self,
        ofac_url: str = OFAC_SDN_XML_URL,
        opensanctions_url: str = OPENSANCTIONS_DEFAULT_CSV,
        timeout_sec: int = REQUEST_TIMEOUT_SEC,
    ) -> None:
        self.ofac_url = (ofac_url or OFAC_SDN_XML_URL).strip()
        self.opensanctions_url = (opensanctions_url or OPENSANCTIONS_DEFAULT_CSV).strip()
        self.timeout_sec = timeout_sec

    def fetch_ofac(self) -> pd.DataFrame:
        """
        Download and parse the live OFAC SDN list (XML) from Treasury.
        Returns a standardized DataFrame with source='OFAC', list_type='SDN',
        and critical columns: entity_name, dob, aliases, remarks, ids.
        """
        logger.info("Fetching OFAC SDN list from %s", self.ofac_url)
        try:
            resp = requests.get(self.ofac_url, timeout=self.timeout_sec)
            resp.raise_for_status()
            # Force UTF-8 so native scripts (Arabic, Cyrillic, etc.) decode correctly; avoids mojibake
            resp.encoding = "utf-8"
            text = resp.text
            if not text or len(text.strip()) < 100:
                raise ValueError("OFAC response is empty or too short")
            rows = self._parse_ofac_xml_full(text)
            df = _standardize(rows)
            logger.info("OFAC: loaded %d entities", len(df))
            return df
        except requests.exceptions.Timeout as e:
            logger.error("OFAC fetch timeout: %s", e)
            raise
        except requests.exceptions.RequestException as e:
            logger.error("OFAC fetch failed: %s", e)
            raise
        except (ET.ParseError, ValueError) as e:
            logger.error("OFAC parse error: %s", e)
            raise

    def _parse_ofac_xml_full(self, xml_content: str) -> list[dict[str, Any]]:
        """
        Parse OFAC SDN XML into one row per sdnEntry with entity_name, dob, aliases, remarks, ids.
        Namespace-agnostic; collects dateOfBirth, comment(s), alias names, and id fields.
        """
        root = ET.fromstring(xml_content)
        rows: list[dict[str, Any]] = []

        def local_tag(elem: Any) -> str:
            tag = getattr(elem, "tag", "") or ""
            return tag.split("}")[-1] if "}" in tag else tag

        def text(elem: Any) -> str:
            t = getattr(elem, "text", None) or ""
            return (t or "").strip() or ""

        def first_last(entry: Any) -> tuple[str, str]:
            first, last = "", ""
            for child in entry:
                ct = local_tag(child)
                if ct == "firstName":
                    first = text(child)
                elif ct == "lastName":
                    last = text(child)
            return first, last

        def collect_texts(entry: Any, tag_name: str) -> list[str]:
            out: list[str] = []
            for child in entry:
                if local_tag(child) == tag_name:
                    t = text(child)
                    if t:
                        out.append(t)
            return out

        def collect_nested_texts(entry: Any, parent_tag: str, child_tag: str) -> list[str]:
            out: list[str] = []
            for parent in entry:
                if local_tag(parent) != parent_tag:
                    continue
                for child in parent:
                    if local_tag(child) == child_tag:
                        t = text(child)
                        if t:
                            out.append(t)
            return out

        for entry in root.iter():
            tag = local_tag(entry)
            if tag not in ("sdnEntry", "entry", "sdn"):
                continue
            first, last = first_last(entry)
            if not first and not last:
                continue
            entity_name = f"{first} {last}".strip() or f"{last} {first}".strip()
            if not entity_name:
                continue

            # dateOfBirth: often <dateOfBirth><date>YYYY</date></dateOfBirth> or single <date>
            dobs = collect_nested_texts(entry, "dateOfBirthList", "date")
            if not dobs:
                dobs = collect_nested_texts(entry, "dateOfBirth", "date")
            if not dobs:
                dobs = collect_texts(entry, "date")
            dob_str = "; ".join(dobs) if dobs else ""

            # comments / remarks
            comments = collect_texts(entry, "comments") or collect_texts(entry, "comment")
            remarks_str = " ".join(comments).strip() if comments else ""

            # aliases: child elements with firstName/lastName
            alias_parts: list[str] = []
            for alias_ent in entry:
                if local_tag(alias_ent) in ("aka", "alias", "akaList", "aliasList"):
                    a_first, a_last = first_last(alias_ent)
                    if a_first or a_last:
                        alias_parts.append(f"{a_first} {a_last}".strip() or f"{a_last} {a_first}".strip())
            aliases_str = "; ".join(alias_parts) if alias_parts else ""

            # ids: idType, idNumber or similar
            id_parts = collect_texts(entry, "idNumber") or collect_texts(entry, "id")
            ids_str = "; ".join(id_parts) if id_parts else ""

            rows.append({
                "source": "OFAC",
                "entity_name": entity_name.upper(),
                "list_type": "SDN",
                "dob": dob_str,
                "aliases": aliases_str,
                "remarks": remarks_str,
                "ids": ids_str,
            })
        return rows

    def fetch_opensanctions(self) -> pd.DataFrame:
        """
        Download and parse the live OpenSanctions bulk CSV (default dataset).
        Extracts the name column and returns a standardized DataFrame with
        source='OpenSanctions', list_type='default'. Handles download delays
        and HTTP errors gracefully.
        """
        logger.info("Fetching OpenSanctions bulk CSV from %s", self.opensanctions_url)
        try:
            resp = requests.get(self.opensanctions_url, timeout=self.timeout_sec)
            resp.raise_for_status()
            # Force UTF-8 so native scripts decode correctly; avoids mojibake
            resp.encoding = "utf-8"
            text = resp.text
            if not text or len(text.strip()) < 10:
                raise ValueError("OpenSanctions response is empty or too short")
        except requests.exceptions.Timeout as e:
            logger.error("OpenSanctions fetch timeout: %s", e)
            raise
        except requests.exceptions.RequestException as e:
            logger.error("OpenSanctions fetch failed: %s", e)
            raise

        try:
            # encoding=utf-8 for consistency; text is already decoded from response
            df_raw = pd.read_csv(
                StringIO(text), on_bad_lines="skip", low_memory=False, encoding="utf-8"
            )
        except Exception as e:
            logger.error("OpenSanctions CSV parse error: %s", e)
            raise

        name_col = "name"
        if name_col not in df_raw.columns:
            for alt in ("names", "full_name", "entity_name"):
                if alt in df_raw.columns:
                    name_col = alt
                    break
            else:
                raise ValueError(
                    "OpenSanctions CSV has no 'name' column; columns: " + str(list(df_raw.columns))
                )

        def _safe_col(key: str, *aliases: str) -> pd.Series:
            for c in (key,) + aliases:
                if c in df_raw.columns:
                    return df_raw[c].fillna("").astype(str).str.strip()
            return pd.Series("", index=df_raw.index)

        names = df_raw[name_col].dropna().astype(str).str.strip()
        names = names.loc[names.str.len() > 0]
        dob_ser = _safe_col("birth_date", "date_of_birth", "dob", "birthDate")
        remarks_ser = _safe_col("description", "remarks", "comment", "summary")
        aliases_ser = _safe_col("aliases", "aka", "alias")
        ids_ser = _safe_col("id_number", "id", "identifiers")

        rows = []
        for idx in names.index:
            entity_name = names.loc[idx]
            if not entity_name:
                continue
            rows.append({
                "source": "OpenSanctions",
                "entity_name": entity_name.upper(),
                "list_type": "default",
                "dob": dob_ser.loc[idx] if idx in dob_ser.index else "",
                "aliases": aliases_ser.loc[idx] if idx in aliases_ser.index else "",
                "remarks": remarks_ser.loc[idx] if idx in remarks_ser.index else "",
                "ids": ids_ser.loc[idx] if idx in ids_ser.index else "",
            })
        df = _standardize(rows)
        logger.info("OpenSanctions: loaded %d entities", len(df))
        return df

    def get_master_watchlist(self, full_scan: bool = False) -> pd.DataFrame:
        """
        Build the master watchlist from live sources.

        - full_scan=False (default): Fetch only OFAC. Fast, suitable for quick demos.
        - full_scan=True: Fetch OFAC and OpenSanctions, then concatenate. Slower due to
          download size and O(N*M) fuzzy matching cost; demonstrates tiered/comprehensive screening.
        Tags source as 'OFAC' or 'OpenSanctions'. If one source fails, the other is still loaded.
        """
        frames: list[pd.DataFrame] = []
        fetchers: list[tuple[str, Any]] = [("OFAC", self.fetch_ofac)]
        if full_scan:
            fetchers.append(("OpenSanctions", self.fetch_opensanctions))
        for name, fetch_fn in fetchers:
            try:
                df = fetch_fn()
                if df is not None and not df.empty:
                    frames.append(df)
            except Exception as e:
                logger.exception(
                    "Watchlist source %s failed; continuing with others: %s",
                    name,
                    e,
                )
        if not frames:
            logger.warning("No watchlist sources loaded; returning empty master list")
            return pd.DataFrame(columns=WATCHLIST_COLUMNS)
        master = pd.concat(frames, ignore_index=True)
        logger.info(
            "Master watchlist: %d total entities from %d source(s)",
            len(master),
            len(frames),
        )
        return master
