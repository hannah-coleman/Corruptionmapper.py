from __future__ import annotations

import json
import re
from difflib import unified_diff
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse


PORTAL_ALTERNATIVES: list[tuple[str, dict[str, str]]] = [
    ("ar-paragould.civicplus.com/agenda-center", {
        "working_url": "https://www.paragouldcityar.gov/AgendaCenter",
        "preserved_url": "https://www.paragouldcityar.gov/AgendaCenter",
        "agency": "City Clerk, City of Paragould",
        "route_label": "Canonical City AgendaCenter (89 pages already collected under paragouldcityar.gov)",
        "foia_desc": "City Council and board meeting agendas, packets, and approved minutes not yet posted on AgendaCenter.",
    }),
    ("ar-paragould.civicplus.com/boardmeetings", {
        "working_url": "https://www.paragouldcityar.gov/AgendaCenter",
        "preserved_url": "https://www.paragouldcityar.gov/AgendaCenter",
        "agency": "City Clerk, City of Paragould",
        "route_label": "Canonical City AgendaCenter & Boards Portal (collected under paragouldcityar.gov)",
        "foia_desc": "Board and commission meeting schedules, agendas, and approved minutes.",
    }),
    ("ar-paragould.civicplus.com/bids", {
        "working_url": "https://www.paragouldcityar.gov/bids.aspx",
        "preserved_url": "https://www.paragouldcityar.gov/bids.aspx",
        "agency": "Purchasing & Finance, City of Paragould",
        "route_label": "Canonical City Bids Portal (paragouldcityar.gov/bids.aspx)",
        "foia_desc": "All current and recent municipal bid solicitations, bid tabulations, and awarded vendor contracts.",
    }),
    ("ar-paragould.civicplus.com/finance", {
        "working_url": "https://www.paragouldcityar.gov/152/Finance",
        "preserved_url": "https://www.paragouldcityar.gov/152/Finance",
        "agency": "City Treasurer / Finance Department, City of Paragould",
        "route_label": "Canonical City Finance Department Page (paragouldcityar.gov/152/Finance)",
        "foia_desc": "Annual municipal budgets, financial statements, depository bid logs, and fund-transfer ledgers.",
    }),
    ("ar-paragould.civicplus.com/municipalcode", {
        "working_url": "https://www.paragouldcityar.gov/194/City-Code",
        "preserved_url": "https://www.paragouldcityar.gov/222/City-Council",
        "agency": "City Clerk, City of Paragould",
        "route_label": "City of Paragould Municipal Code & Ordinances Portal",
        "foia_desc": "Adopted municipal ordinances, resolutions, and codification supplements.",
    }),
    ("ar-paragould.civicplus.com/department-directory", {
        "working_url": "https://www.paragouldcityar.gov/directory.aspx",
        "preserved_url": "https://www.paragouldcityar.gov/directory.aspx",
        "agency": "Human Resources / City Clerk, City of Paragould",
        "route_label": "Canonical City Staff Directory (already preserved at paragouldcityar.gov/directory.aspx)",
        "foia_desc": "Current municipal department roster, job titles, and public employee salary/appointment records.",
    }),
    ("ar-paragould.civicplus.com", {
        "working_url": "https://www.paragouldcityar.gov/",
        "preserved_url": "https://www.paragouldcityar.gov/",
        "agency": "City Clerk, City of Paragould",
        "route_label": "Canonical City Website (paragouldcityar.gov — already preserved in Evidence Index)",
        "foia_desc": "Public notices, agendas, minutes, and municipal records from the City of Paragould.",
    }),
    ("greenecounty.arkansas.gov/quorum-court", {
        "working_url": "https://greenecounty.arkansas.gov/quorum-court/",
        "preserved_url": "https://greenecounty.arkansas.gov/quorum-court/",
        "agency": "Greene County Clerk & Quorum Court",
        "route_label": "Canonical Greene County Quorum Court Page (use non-www greenecounty.arkansas.gov — already preserved)",
        "foia_desc": "Greene County Quorum Court agendas, appropriation ordinances, and approved minutes.",
    }),
    ("greenecounty.arkansas.gov/assessor", {
        "working_url": "https://greenecounty.arkansas.gov/assessor/",
        "preserved_url": "https://greenecounty.arkansas.gov/assessor/",
        "agency": "Greene County Assessor",
        "route_label": "Canonical Greene County Assessor Portal (use non-www greenecounty.arkansas.gov — already preserved)",
        "foia_desc": "Parcel assessment cards, deed book/page references, and ownership transfer logs.",
    }),
    ("greenecounty.arkansas.gov/treasurer", {
        "working_url": "https://greenecounty.arkansas.gov/treasurer/",
        "preserved_url": "https://greenecounty.arkansas.gov/elected-officials/",
        "agency": "Greene County Treasurer",
        "route_label": "Greene County Treasurer / Elected Officials Page (use non-www greenecounty.arkansas.gov)",
        "foia_desc": "County treasury fund balances, depository agreements, and disbursement ledgers.",
    }),
    ("greenecounty.arkansas.gov/clerk", {
        "working_url": "https://greenecounty.arkansas.gov/county-clerk/",
        "preserved_url": "https://greenecounty.arkansas.gov/elected-officials/",
        "agency": "Greene County Clerk",
        "route_label": "Greene County Clerk Portal (use non-www greenecounty.arkansas.gov)",
        "foia_desc": "County Clerk meeting minutes, election filings, and county contract files.",
    }),
    ("greenecounty.arkansas.gov", {
        "working_url": "https://greenecounty.arkansas.gov/elected-officials/",
        "preserved_url": "https://greenecounty.arkansas.gov/",
        "agency": "Greene County Judge & County Clerk",
        "route_label": "Canonical Greene County Portal (non-www greenecounty.arkansas.gov — 11 pages already preserved)",
        "foia_desc": "Greene County administrative records, bid tabulations, and department directories.",
    }),
    ("sos.arkansas.gov", {
        "working_url": "https://www.ark.org/corp-search/index.php",
        "preserved_url": "https://www.sos.arkansas.gov/",
        "agency": "Arkansas Secretary of State — Business & Commercial Services",
        "route_label": "Official AR SOS Corporate & Registered Agent Search (ark.org/corp-search) — open in browser & save PDF/HTML",
        "foia_desc": "Articles of incorporation, annual franchise tax reports, and registered agent history for named entities.",
    }),
    ("caseinfo.arcourts.gov", {
        "working_url": "https://caseinfo.arcourts.gov/opad",
        "preserved_url": "https://caseinfo.arcourts.gov/cconnect/",
        "agency": "Arkansas Administrative Office of the Courts / Greene County Circuit Clerk",
        "route_label": "Official CourtConnect Public Docket Search (caseinfo.arcourts.gov/opad) — search by party name & save docket PDF",
        "foia_desc": "Public docket sheets, filings, and judgments for specified civil or circuit court cases.",
    }),
    ("transparency.arkansas.gov", {
        "working_url": "https://transparency.arkansas.gov/",
        "preserved_url": "https://transparency.arkansas.gov/",
        "agency": "Arkansas Department of Finance and Administration",
        "route_label": "Transparency.Arkansas.gov — use the site's built-in CSV/Excel Export button in your browser, then upload",
        "foia_desc": "State vendor payment and grant disbursement exports for Greene County / Paragould recipients.",
    }),
    ("arkansasethics.com", {
        "working_url": "https://www.arkansasethics.com/",
        "preserved_url": "https://www.arkansasethics.com/",
        "agency": "Arkansas Ethics Commission",
        "route_label": "Arkansas Ethics Commission Portal (already preserved) — search Statements of Financial Interest or request via FOIA",
        "foia_desc": "Statements of Financial Interest (Ark. Code Ann. § 21-8-701), campaign contribution reports, and advisory opinions.",
    }),
    ("paragouldpolice.org", {
        "working_url": "https://www.paragouldpolice.org/directory.aspx",
        "preserved_url": "https://www.paragouldpolice.org/",
        "agency": "Paragould Police Department Records Division",
        "route_label": "Paragould Police Portal (72 pages already preserved) — request incident/dispatch logs via Arkansas FOIA",
        "foia_desc": "Public press releases, command roster effective dates, and non-exempt incident/dispatch summaries.",
    }),
    ("greenecountysheriff.com", {
        "working_url": "https://greenecounty.arkansas.gov/sheriffs-office/",
        "preserved_url": "https://greenecounty.arkansas.gov/sheriffs-office/",
        "agency": "Greene County Sheriff's Office",
        "route_label": "Greene County Sheriff Page (preserved under greenecounty.arkansas.gov/sheriffs-office/) or open greenecountysheriff.com in browser",
        "foia_desc": "Public jail booking roster summaries, press releases, and administrative SOPs under Ark. Code Ann. § 25-19-105.",
    }),
]


def _enrich_limitation(url: str, reason: str, collected_urls: set[str] | None = None) -> dict:
    u_low = url.lower()
    collected_set = collected_urls or set()
    matched = None
    for pattern, info in PORTAL_ALTERNATIVES:
        if pattern in u_low:
            matched = info
            break
    working_url = matched["working_url"] if matched else url
    preserved_url = matched["preserved_url"] if matched else (url if url in collected_set else "")
    has_preserved = bool(preserved_url and preserved_url in collected_set)
    agency = matched["agency"] if matched else (urlparse(url).netloc or "Records Custodian")
    route_label = matched["route_label"] if matched else "Open live URL in your browser -> File -> Save Page As / Print to PDF -> Upload in Command Center."
    foia_desc = matched["foia_desc"] if matched else f"Public records published or referenced at {url}."
    wayback_url = f"https://web.archive.org/web/*/{url}"
    return {
        "url": url,
        "reason": reason,
        "working_url": working_url,
        "preserved_url": preserved_url if has_preserved else "",
        "has_preserved_equivalent": has_preserved,
        "wayback_url": wayback_url,
        "agency": agency,
        "route_label": route_label,
        "foia_description": foia_desc,
        "next_action": f"Lawful routes: (1) {route_label}; (2) Open in browser & Save as PDF/HTML to upload; (3) Check Wayback Archive; or (4) Queue an Arkansas FOIA request to {agency}.",
    }


def load_all_manifests(evidence_dir: Path | str) -> list[dict]:
    """Load entries from manifest.jsonl plus all discovery/api manifests in evidence_dir."""
    base = Path(evidence_dir)
    if base.is_file():
        return load_manifest(base)
    entries: list[dict] = []
    for path in sorted(base.glob("*manifest*.jsonl")):
        entries.extend(load_manifest(path))
    return entries


def load_manifest(path: Path | str) -> list[dict]:
    target = Path(path)
    if not target.exists():
        return []
    entries = []
    for line in target.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def audit_manifest(entries: list[dict]) -> dict:
    latest_by_url: dict[str, dict] = {}
    for entry in entries:
        url = entry.get("url")
        if not url:
            continue
        prev = latest_by_url.get(url)
        # Do not overwrite an already-collected capture with a later offline-sandbox or transient failure
        if prev and prev.get("status") == "collected" and entry.get("status") != "collected":
            continue
        latest_by_url[url] = entry
    latest = list(latest_by_url.values())
    collected = [entry for entry in latest if entry.get("status") == "collected"]
    collected_urls = {entry["url"] for entry in collected}
    unavailable = [entry for entry in latest if entry.get("status") != "collected"]
    by_hash = defaultdict(list)
    for entry in collected:
        if entry.get("sha256"):
            by_hash[entry["sha256"]].append(entry["url"])
    duplicate_content = [
        {"sha256": digest, "urls": sorted(urls), "message": "Multiple URLs returned identical content; count them as one source until independently verified."}
        for digest, urls in by_hash.items() if len(urls) > 1
    ]
    failures = [
        _enrich_limitation(entry["url"], entry.get("reason", "Not collected"), collected_urls)
        for entry in unavailable
    ]
    return {
        "scope": "Approved public URLs only; no authentication, circumvention, or private-data collection.",
        "totals": {"unique_urls": len(latest), "collected": len(collected), "unavailable": len(unavailable), "unique_hosts": len({entry.get("host") for entry in latest if entry.get("host")})},
        "content_types": dict(Counter(entry.get("content_type", "unknown") for entry in collected)),
        "access_limitations": failures,
        "duplicate_content": duplicate_content,
        "interpretation": "Collection failures, duplicate pages, and blocked robots access identify coverage limits and records-request opportunities. They do not establish misconduct.",
    }


def detect_source_changes(entries: list[dict]) -> list[dict]:
    by_url = defaultdict(list)
    for entry in entries:
        if entry.get("url") and entry.get("captured_at"):
            by_url[entry["url"]].append(entry)

    changes = []
    for url, captures in by_url.items():
        ordered = sorted(captures, key=lambda entry: entry["captured_at"])
        for previous, current in zip(ordered, ordered[1:]):
            previous_collected = previous.get("status") == "collected"
            current_collected = current.get("status") == "collected"
            if not previous_collected and current_collected:
                change_type = "became-available"
            elif previous_collected and not current_collected:
                change_type = "became-unavailable"
            elif previous_collected and current_collected and previous.get("sha256") != current.get("sha256"):
                change_type = "content-changed"
            elif previous_collected and current_collected:
                change_type = "content-unchanged"
            else:
                continue
            changes.append({
                "url": url,
                "change_type": change_type,
                "previous_captured_at": previous["captured_at"],
                "captured_at": current["captured_at"],
                "previous_sha256": previous.get("sha256", ""),
                "sha256": current.get("sha256", ""),
                "detail": current.get("reason", "") if change_type == "became-unavailable" else "Observable retrieval or content change; preserve both captures and verify the official record before interpreting it.",
            })
    return sorted(changes, key=lambda change: change["captured_at"], reverse=True)


def _source_text(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return [line.strip() for line in text.splitlines() if line.strip()]


def compare_captures(entries: list[dict], url: str, evidence_root: Path | str, max_lines: int = 160) -> dict:
    captures = sorted([entry for entry in entries if entry.get("url") == url and entry.get("status") == "collected"], key=lambda entry: entry.get("captured_at", ""))
    if len(captures) < 2:
        return {"available": False, "message": "At least two successful captures are required for a text comparison."}
    previous, current = captures[-2:]
    root = Path(evidence_root).resolve()
    try:
        old_path = Path(previous["raw_file"]).resolve()
        new_path = Path(current["raw_file"]).resolve()
        if root not in old_path.parents or root not in new_path.parents:
            raise ValueError("Capture path is outside the evidence directory.")
        diff = list(unified_diff(_source_text(old_path), _source_text(new_path), fromfile="prior capture", tofile="latest capture", lineterm=""))
    except (KeyError, OSError, UnicodeError, ValueError) as error:
        return {"available": False, "message": f"Text comparison unavailable: {error}"}
    return {
        "available": True,
        "url": url,
        "previous_captured_at": previous.get("captured_at"),
        "captured_at": current.get("captured_at"),
        "changed": previous.get("sha256") != current.get("sha256"),
        "lines": diff[:max_lines],
        "truncated": len(diff) > max_lines,
        "message": "Text-only comparison of preserved captures. Review the original files and official record before interpreting a change.",
    }