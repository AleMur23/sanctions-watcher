"""
Watchlist ingestion for the Multi-Source Screening Engine.

Provides WatchlistExtractor to download and standardize live watchlist sources
(OFAC SDN, OpenSanctions) into a single master DataFrame with columns:
source, entity_name, list_type. All data is from real, live endpoints only.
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


def _standardize(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Ensure columns source, entity_name, list_type."""
    if not rows:
        return pd.DataFrame(columns=["source", "entity_name", "list_type"])
    return pd.DataFrame(rows)[["source", "entity_name", "list_type"]]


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
        Returns a standardized DataFrame with source='OFAC', list_type='SDN'.
        """
        logger.info("Fetching OFAC SDN list from %s", self.ofac_url)
        try:
            resp = requests.get(self.ofac_url, timeout=self.timeout_sec)
            resp.raise_for_status()
            resp.encoding = resp.encoding or "utf-8"
            text = resp.text
            if not text or len(text.strip()) < 100:
                raise ValueError("OFAC response is empty or too short")
            names = self._parse_ofac_xml(text)
            rows = [{"source": "OFAC", "entity_name": n, "list_type": "SDN"} for n in names]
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

    def _parse_ofac_xml(self, xml_content: str) -> list[str]:
        """Parse OFAC SDN XML to a deduplicated list of full names (namespace-agnostic)."""
        names: list[str] = []
        root = ET.fromstring(xml_content)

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

        for entry in root.iter():
            tag = local_tag(entry)
            if tag in ("sdnEntry", "entry", "sdn"):
                first, last = first_last(entry)
                if first or last:
                    full = f"{first} {last}".strip() or f"{last} {first}".strip()
                    if full:
                        names.append(full.upper())
            elif tag in ("aka", "alias"):
                first, last = first_last(entry)
                if first or last:
                    full = f"{first} {last}".strip() or f"{last} {first}".strip()
                    if full:
                        names.append(full.upper())
        seen: set[str] = set()
        unique: list[str] = []
        for n in names:
            n_clean = " ".join(n.split())
            if n_clean and n_clean not in seen:
                seen.add(n_clean)
                unique.append(n_clean)
        return unique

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
            resp.encoding = resp.encoding or "utf-8"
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
            df_raw = pd.read_csv(StringIO(text), on_bad_lines="skip", low_memory=False)
        except Exception as e:
            logger.error("OpenSanctions CSV parse error: %s", e)
            raise

        name_col = "name"
        if name_col not in df_raw.columns:
            # Try common alternatives
            for alt in ("names", "full_name", "entity_name"):
                if alt in df_raw.columns:
                    name_col = alt
                    break
            else:
                raise ValueError(
                    "OpenSanctions CSV has no 'name' column; columns: " + str(list(df_raw.columns))
                )

        names = df_raw[name_col].dropna().astype(str).str.strip()
        names = names.loc[names.str.len() > 0].unique().tolist()
        rows = [
            {"source": "OpenSanctions", "entity_name": n.upper(), "list_type": "default"}
            for n in names
        ]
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
            return pd.DataFrame(columns=["source", "entity_name", "list_type"])
        master = pd.concat(frames, ignore_index=True)
        logger.info(
            "Master watchlist: %d total entities from %d source(s)",
            len(master),
            len(frames),
        )
        return master
