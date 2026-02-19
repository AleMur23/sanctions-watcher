"""
Watchlist ingestion for the Multi-Source Screening Engine.

Provides WatchlistExtractor to download and standardize external watchlists
(OFAC, UN Consolidated, RePET, PEP) into a single master DataFrame with
columns: source, entity_name, list_type.
"""

import logging
import xml.etree.ElementTree as ET
from typing import Any

import pandas as pd
import requests

logger = logging.getLogger(__name__)

OFAC_SDN_XML_URL = "https://www.treasury.gov/ofac/downloads/sdn.xml"
REQUEST_TIMEOUT_SEC = 30

# Simulated list entries for UN, RePET, PEP (deterministic test targets)
UN_TARGETS = [
    "Hafiz Muhammad Saeed",
    "Abubakar Shekau",
    "Ibrahim Awwad",
]
REPET_TARGETS = [
    "Mohsen Rabbani",
    "Ahmad Vahidi",
    "Ali Fallahijan",
]
PEP_TARGETS = [
    "Isabel dos Santos",
    "Jacob Zuma",
    "Ricardo Martinelli",
]


def _standardize(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Ensure columns source, entity_name, list_type."""
    if not rows:
        return pd.DataFrame(columns=["source", "entity_name", "list_type"])
    return pd.DataFrame(rows)[["source", "entity_name", "list_type"]]


class WatchlistExtractor:
    """
    Downloads and standardizes multiple watchlist sources into a single
    master watchlist DataFrame (source, entity_name, list_type).
    """

    def __init__(self, ofac_url: str = OFAC_SDN_XML_URL, timeout_sec: int = REQUEST_TIMEOUT_SEC) -> None:
        self.ofac_url = ofac_url.strip() or OFAC_SDN_XML_URL
        self.timeout_sec = timeout_sec

    def fetch_ofac(self) -> pd.DataFrame:
        """
        Download the live OFAC SDN list (XML) from Treasury, parse names,
        and return a standardized DataFrame with source='OFAC', list_type='SDN'.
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

    def fetch_un_consolidated(self) -> pd.DataFrame:
        """
        Fetch or simulate the UN Consolidated sanctions list.
        Returns a DataFrame with source='UN', list_type='Consolidated'.
        """
        logger.info("Fetching UN Consolidated list (simulated)")
        try:
            rows = [
                {"source": "UN", "entity_name": name.upper(), "list_type": "Consolidated"}
                for name in UN_TARGETS
            ]
            df = _standardize(rows)
            logger.info("UN: loaded %d entities", len(df))
            return df
        except Exception as e:
            logger.error("UN fetch failed: %s", e)
            raise

    def fetch_repet(self) -> pd.DataFrame:
        """
        Simulate the Argentine RePET (República Argentina - Lista de personas y entidades)
        watchlist. Returns source='RePET', list_type='RePET'.
        """
        logger.info("Fetching RePET list (simulated)")
        try:
            rows = [
                {"source": "RePET", "entity_name": name.upper(), "list_type": "RePET"}
                for name in REPET_TARGETS
            ]
            df = _standardize(rows)
            logger.info("RePET: loaded %d entities", len(df))
            return df
        except Exception as e:
            logger.error("RePET fetch failed: %s", e)
            raise

    def fetch_peps(self) -> pd.DataFrame:
        """
        Simulate a global PEP (Politically Exposed Persons) list including
        the designated test targets. Returns source='PEP', list_type='PEP'.
        """
        logger.info("Fetching PEP list (simulated)")
        try:
            rows = [
                {"source": "PEP", "entity_name": name.upper(), "list_type": "PEP"}
                for name in PEP_TARGETS
            ]
            df = _standardize(rows)
            logger.info("PEP: loaded %d entities", len(df))
            return df
        except Exception as e:
            logger.error("PEP fetch failed: %s", e)
            raise

    def get_master_watchlist(self) -> pd.DataFrame:
        """
        Call all fetch methods (OFAC, UN, RePET, PEP), standardize to
        source, entity_name, list_type, and return one unified DataFrame.
        If one source fails, others are still loaded and the failed source
        is logged; the master list contains all successfully loaded sources.
        """
        frames: list[pd.DataFrame] = []
        fetchers = [
            ("OFAC", self.fetch_ofac),
            ("UN", self.fetch_un_consolidated),
            ("RePET", self.fetch_repet),
            ("PEP", self.fetch_peps),
        ]
        for name, fetch_fn in fetchers:
            try:
                df = fetch_fn()
                if df is not None and not df.empty:
                    frames.append(df)
            except Exception as e:
                logger.exception("Watchlist source %s failed; continuing with others: %s", name, e)
        if not frames:
            logger.warning("No watchlist sources loaded; returning empty master list")
            return pd.DataFrame(columns=["source", "entity_name", "list_type"])
        master = pd.concat(frames, ignore_index=True)
        logger.info("Master watchlist: %d total entities from %d source(s)", len(master), len(frames))
        return master
