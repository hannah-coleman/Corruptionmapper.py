"""Classify every captured document so site junk never reaches search, fact extraction or the ledger.

Nothing is deleted from disk: a capture keeps its file, hash and manifest line (chain of custody).
The class only decides where it shows up.

evidence    primary records about people, money or decisions: agendas, minutes, directories, rosters,
            audits, bids, press notices, and the readable rendering of open-data API results
data        raw machine-readable captures (API JSON, CSV, XML); parsed into the ledger, not text-searched
reference   how-to pages, statutes, forms, agency boilerplate: useful background, never evidence about anyone
boilerplate navigation shells, login/account pages, calendars, empty JavaScript pages, home pages
superseded  an older capture of a URL that was captured again later (kept for change detection)
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

DATA_TYPES = {"application/json", "text/csv", "application/xml", "text/xml"}
REGISTRY_HOSTS = {"www.irs.gov", "apps.irs.gov", "banks.data.fdic.gov"}
CLASSES = ("evidence", "data", "reference", "boilerplate", "superseded")

# State/oversight hosts publish guidance and forms, not records about local people.
REFERENCE_HOSTS = {
    "www.sos.arkansas.gov", "sos.arkansas.gov", "www.arkansasethics.com", "arkansasethics.com",
    "www.arklegaudit.gov", "arklegaudit.gov", "www.dfa.arkansas.gov", "www.arkleg.state.ar.us",
    "arkansasag.gov", "transparency.arkansas.gov", "arcourts.gov", "caseinfo.arcourts.gov", "dps.arkansas.gov",
}
BOILERPLATE_PATH = re.compile(
    r"/(myaccount|login|profilecreate|accessibility|privacy|copyright|sitemap|widget\.php|contact(\.php|-us)?/?$|"
    r"glossary|faq\.aspx|quicklinks\.aspx|careers|helpful-links|search)(\b|/|$)", re.IGNORECASE)
EVIDENCE_PATH = re.compile(
    r"(AgendaCenter/ViewFile|directory\.aspx|/m/directory|/directory/?$|City-Council|elected-officials|quorum-court|"
    r"/staff\b|boards?-commissions|/divisions|bids-and-proposals|annual-financial|legislative-audits|grants/?$|"
    r"CivicAlerts|finance-team-meeting-minutes)", re.IGNORECASE)
MIN_PAGE_CHARS = 600
_REGISTRY: set[str] | None = None


def registry_hosts() -> set[str]:
    """Hosts of the approved agency sources in source_registry.json (the sites whose pages need triage)."""
    global _REGISTRY
    if _REGISTRY is None:
        try:
            entries = json.loads((Path(__file__).resolve().parent / "source_registry.json").read_text(encoding="utf-8"))
            _REGISTRY = {str(h).lower() for entry in entries for h in entry.get("hosts", [])}
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            _REGISTRY = set()
    return _REGISTRY


def classify(url: str, content_type: str = "", chars: int = 0) -> str:
    """Class for one capture, from its URL, content type and extracted text length."""
    if "#readable-rendering" in url:
        return "evidence"
    parsed_url = urlparse(url)
    if (parsed_url.hostname or "").lower() in REGISTRY_HOSTS and (content_type in DATA_TYPES):
        return "data"  # bulk registries (IRS/FDIC) are parsed into the ledger, not mined as prose
    if content_type == "text/csv" or content_type == "text/plain":
        return "evidence"  # supplied or collected text/CSV records; web pages are the only thing needing triage
    if content_type in DATA_TYPES:
        return "data"
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or "/"
    target = path + ("?" + parsed.query if parsed.query else "")
    is_pdf = content_type == "application/pdf" or path.lower().endswith(".pdf")
    if is_pdf:
        return "reference" if host in REFERENCE_HOSTS else "evidence"
    if path in ("", "/") or BOILERPLATE_PATH.search(target):
        return "boilerplate"
    if "calendar" in path.lower():
        return "boilerplate"
    site_host = host in REFERENCE_HOSTS or host in registry_hosts()
    if EVIDENCE_PATH.search(target) and host not in REFERENCE_HOSTS - {"www.arklegaudit.gov", "arklegaudit.gov"}:
        return "evidence"
    if site_host:  # an approved agency website: only the whitelisted record pages are evidence; the rest is site furniture
        return "boilerplate" if (content_type == "text/html" and chars < MIN_PAGE_CHARS) else "reference"
    return "evidence" if chars >= 40 or content_type != "text/html" else "boilerplate"  # a page collected from anywhere else is the researcher's record


def classify_captures(captures: list[dict], lengths: dict[str, int] | None = None) -> dict[str, str]:
    """Map sha256 -> class for a list of manifest captures; older copies of a re-captured URL become 'superseded'."""
    lengths = lengths or {}
    newest: dict[str, str] = {}
    for item in captures:
        url = str(item.get("url", ""))
        stamp = str(item.get("captured_at", ""))
        if stamp >= newest.get(url, ""):
            newest[url] = stamp
    result: dict[str, str] = {}
    for item in captures:
        url = str(item.get("url", ""))
        sha = item.get("sha256", "")
        kind = classify(url, str(item.get("content_type", "")), lengths.get(sha, 0))
        if str(item.get("captured_at", "")) < newest.get(url, "") and kind in {"evidence", "reference", "boilerplate"}:
            kind = "superseded"
        result[sha] = kind
    return result


def drop_noise_facts(facts: list[dict], classes: dict[str, str]) -> tuple[list[dict], int]:
    """Remove still-unreviewed ('proposed') facts that came from non-evidence captures. Reviewed facts are never touched."""
    kept, dropped = [], 0
    for fact in facts:
        sha = (fact.get("source") or {}).get("sha256", "")
        if fact.get("status") == "proposed" and sha in classes and classes[sha] != "evidence":
            dropped += 1
            continue
        kept.append(fact)
    return kept, dropped
