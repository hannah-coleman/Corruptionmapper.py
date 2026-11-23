"""Auto-populated authority, person, nonprofit, bank and contractor database + 5-tier reverse search.

Builds ``evidence/profiles.json`` (and syncs nonprofits, banks and federal award recipients
into ``evidence/places.json``) strictly from already-captured local public records and open
data files under ``evidence/``. Generates lawful targeted 5-tier hierarchy search links for
portals that restrict bulk scraping and blocks queries targeting minors or juveniles.
"""
from __future__ import annotations

import html as html_lib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus
from uuid import uuid4

import accountability_tracker
from discrepancy_engine import load_flags
import property_map

MINOR_QUERY_RE = re.compile(
    r"\b(minor|minors|juvenile|juveniles|child|children|kid|kids|under\s*18|underage|"
    r"ward\s+of\s+(?:the\s+)?state|foster\s+(?:child|youth|kid)|youth\s+offender)\b",
    re.I,
)
VALID_TIERS = ("local", "county", "state", "federal", "national-global")
PLACEHOLDER_RECIPIENTS = {"MULTIPLE RECIPIENTS", "REDACTED DUE TO PII"}
VALID_CATEGORIES = (
    "official",
    "person",
    "business",
    "bank",
    "nonprofit",
    "federal-recipient",
    "agency",
    "person-or-entity",
)
SINGULAR_TITLES = (
    "chief of police",
    "mayor",
    "city clerk",
    "city treasurer",
    "city attorney",
    "fire chief",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", str(value or "").lower())).strip()


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(str(value or ""))).strip()


def _profile_id(category: str, name: str) -> str:
    slug = _norm(name).replace(" ", "-")[:64] or "entry"
    cat = _norm(category).replace(" ", "-") or "entity"
    return f"{cat}:{slug}"


def check_adult_query(query: str) -> str:
    """Validate that a search query is non-empty and does not target minors or juveniles."""
    cleaned = _clean_text(query)
    if len(cleaned) < 2 or len(cleaned) > 160:
        raise ValueError("Enter a person or entity name between 2 and 160 characters.")
    if MINOR_QUERY_RE.search(cleaned):
        raise ValueError(
            "Searches targeting minors or juveniles are blocked. "
            "Enter an adult official, adult individual, business, bank, nonprofit, or public entity."
        )
    return cleaned


def hierarchy_links(name: str) -> list[dict]:
    """Return lawful, targeted 5-tier lookup links for portals that cannot be bulk-scraped."""
    q = quote_plus(name.strip())
    return [
        {
            "tier": "local",
            "source": "City of Paragould Website Search",
            "url": f"https://www.paragouldcityar.gov/Search?searchPhrase={q}",
            "access_mode": "public-search",
            "hint": "Searches local agendas, minutes, ordinances, and city notices.",
        },
        {
            "tier": "local",
            "source": "City of Paragould Staff Directory",
            "url": "https://www.paragouldcityar.gov/directory.aspx",
            "access_mode": "public-directory",
            "hint": "Verify municipal role, department, email, and phone listings.",
        },
        {
            "tier": "county",
            "source": "Greene County Arkansas Records Search",
            "url": f"https://greenecounty.arkansas.gov/?s={q}",
            "access_mode": "public-search",
            "hint": "Searches Quorum Court records, county elected officials, and audits.",
        },
        {
            "tier": "state",
            "source": "Arkansas CourtConnect (Public Case & Docket Lookup)",
            "url": "https://caseinfo.arcourts.gov/opad",
            "access_mode": "manual-targeted-search",
            "hint": f"Use CourtConnect's Party Name search for \"{name}\" (Last, First for individuals) and save relevant public docket PDFs.",
        },
        {
            "tier": "state",
            "source": "Arkansas Secretary of State (Corporations & Registered Agents)",
            "url": "https://www.ark.org/corp-search/index.php",
            "access_mode": "manual-targeted-search",
            "hint": f"Search \"{name}\" as Entity Name, Officer, Incorporator, or Registered Agent to check shared principals.",
        },
        {
            "tier": "state",
            "source": "Arkansas Ethics Commission (Financial Disclosure Filings)",
            "url": "https://arkansasethics.com/",
            "access_mode": "manual-targeted-search",
            "hint": f"Look up Statements of Financial Interest, campaign reports, or lobbyist filings for \"{name}\".",
        },
        {
            "tier": "state",
            "source": "Transparency.Arkansas.gov (State Vendor & Payment Search)",
            "url": "https://transparency.arkansas.gov/",
            "access_mode": "manual-targeted-search",
            "hint": f"Query state vendor payments, grants, and contracts matching \"{name}\".",
        },
        {
            "tier": "state",
            "source": "Arkansas Legislative Audit",
            "url": "https://www.arklegaudit.gov/",
            "access_mode": "public-search",
            "hint": f"Check state audit reports referencing \"{name}\" or linked municipalities.",
        },
        {
            "tier": "federal",
            "source": "ProPublica Nonprofit Explorer (IRS Form 990s)",
            "url": f"https://projects.propublica.org/nonprofits/search?q={q}",
            "access_mode": "open-api",
            "hint": "Inspect Form 990 officers, directors, revenue, compensation, and mailing addresses.",
        },
        {
            "tier": "federal",
            "source": "USAspending.gov Federal Award Search",
            "url": "https://www.usaspending.gov/search",
            "access_mode": "open-api",
            "hint": f"Search federal prime contracts, sub-awards, and grants mentioning \"{name}\".",
        },
        {
            "tier": "federal",
            "source": "FEC Individual & Committee Contributions",
            "url": f"https://www.fec.gov/data/individual-contributions/?contributor_name={q}",
            "access_mode": "open-api",
            "hint": "Check federal campaign finance disclosures by donor or committee.",
        },
        {
            "tier": "national-global",
            "source": "SEC EDGAR Full-Text Filing Search",
            "url": f"https://www.sec.gov/edgar/search/#/q={q}",
            "access_mode": "open-api",
            "hint": "Searches corporate filings, bond prospectuses, and public disclosures.",
        },
        {
            "tier": "national-global",
            "source": "Library of Congress Chronicling America",
            "url": f"https://www.loc.gov/newspapers/?q={q}",
            "access_mode": "open-api",
            "hint": "Cross-checks historical newspaper archives.",
        },
    ]


def _load_documents(evidence_dir: Path) -> list[dict]:
    db_path = evidence_dir / "search.sqlite"
    if not db_path.exists():
        return []
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            "SELECT url, title, content, captured_at, raw_file, sha256, content_type FROM documents"
        ).fetchall()
        docs = []
        for row in rows:
            d = dict(row)
            d["_lower"] = (d.get("content") or "").lower()
            docs.append(d)
        return docs
    except sqlite3.Error:
        return []
    finally:
        connection.close()


def _strip_tags(fragment: str) -> str:
    return _clean_text(re.sub(r"<[^>]+>", " ", fragment))


def _resolve_raw(evidence_dir: Path, raw_file: str) -> Path | None:
    if not raw_file:
        return None
    candidate = Path(raw_file)
    if candidate.is_file():
        return candidate
    if candidate.parts and candidate.parts[0] == "evidence":
        mapped = evidence_dir / candidate.relative_to("evidence")
        if mapped.is_file():
            return mapped
    rel = evidence_dir.parent / raw_file
    return rel if rel.is_file() else None


def _upsert_profile(store: dict[str, dict], item: dict) -> dict:
    pid = item["id"]
    existing = store.get(pid)
    if existing is None:
        base = {
            "id": pid,
            "name": item["name"],
            "category": item.get("category", "person-or-entity"),
            "tier": item.get("tier", "local"),
            "roles": [],
            "departments": [],
            "emails": [],
            "phones": [],
            "addresses": [],
            "identifiers": {},
            "sources": [],
            "metrics": {},
            "anomalies": [],
            "co_occurrences": [],
            "mentions": [],
            "linked_discrepancies": [],
            "document_count": 0,
            "user_searched": bool(item.get("user_searched", False)),
            "notes": item.get("notes", ""),
            "updated_at": _now_iso(),
        }
        store[pid] = base
        existing = base

    for list_key in ("roles", "departments", "emails", "phones", "addresses", "sources"):
        for val in item.get(list_key, []):
            val_clean = _clean_text(val)
            if val_clean and val_clean not in existing[list_key]:
                existing[list_key].append(val_clean)

    for k, v in (item.get("identifiers") or {}).items():
        if v not in (None, "", []):
            existing["identifiers"][k] = v

    for k, v in (item.get("metrics") or {}).items():
        if v not in (None, ""):
            existing["metrics"][k] = v

    if item.get("user_searched"):
        existing["user_searched"] = True
    if item.get("notes") and item["notes"] not in existing.get("notes", ""):
        existing["notes"] = (existing["notes"] + "\n" + item["notes"]).strip() if existing["notes"] else item["notes"]
    existing["updated_at"] = _now_iso()
    return existing


def _extract_directory_and_council(evidence_dir: Path, docs: list[dict], store: dict[str, dict]) -> list[dict]:
    anomalies: list[dict] = []
    # Track singular titles per capture URL to flag duplicate singular role listings
    emp_re = re.compile(
        r'<a[^>]*href="[^"]*/m/directory/employee\?eid=\d+"[^>]*>(.*?)</a>'
        r'(.*?)'
        r'<div class="d-sm-block d-none">(.*?)</div>',
        re.S | re.I,
    )
    li_re = re.compile(r"<li\b[^>]*list-group-item[^>]*>(.*?)</li>", re.S | re.I)
    dept_re = re.compile(r'href="[^"]*/m/directory/department\?did=\d+"[^>]*>(.*?)</a>', re.S | re.I)
    mailto_re = re.compile(r'href="mailto:([^"]+)"', re.I)
    tel_re = re.compile(r'href="tel:([^",]+)', re.I)

    council_re = re.compile(
        r"\b([A-Z][a-z'.-]+\s+[A-Z][A-Za-z'.-]+)\s+"
        r"(Council\s*[Mm]ember\s+Ward\s+\d+\s+Position\s+\d+)",
    )

    seen_role_map: dict[tuple[str, str], list[str]] = defaultdict(list)

    for doc in docs:
        url = doc.get("url", "")
        raw_path = _resolve_raw(evidence_dir, doc.get("raw_file", ""))
        html_text = ""
        if raw_path and "html" in (doc.get("content_type") or "").lower():
            try:
                html_text = raw_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                html_text = ""

        # 1. CivicPlus Staff Directory <li> items
        if html_text and "directory/employee?eid=" in html_text:
            for block in li_re.findall(html_text):
                emp_m = emp_re.search(block)
                if not emp_m:
                    continue
                name = _strip_tags(emp_m.group(1))
                role = _strip_tags(emp_m.group(3))
                depts = [_strip_tags(d) for d in dept_re.findall(block) if _strip_tags(d)]
                emails = [_clean_text(e) for e in mailto_re.findall(block)]
                phones = [_clean_text(p) for p in tel_re.findall(block)]
                if not name:
                    continue
                profile = _upsert_profile(store, {
                    "id": _profile_id("official", name),
                    "name": name,
                    "category": "official",
                    "tier": "local",
                    "roles": [role] if role else [],
                    "departments": depts,
                    "emails": emails,
                    "phones": phones,
                    "sources": [url],
                })
                role_low = _norm(role)
                for singular in SINGULAR_TITLES:
                    if role_low == singular:
                        if name not in seen_role_map[(url, singular)]:
                            seen_role_map[(url, singular)].append(name)

                for dept in depts:
                    if "economic development" in dept.lower() and "chamber of commerce" in role.lower():
                        msg = (
                            f"Official directory entry in '{dept}' lists '{name}' with role/title "
                            f"'{role}' in {url}."
                        )
                        anomalies.append({
                            "id": f"role-overlap-{_norm(name).replace(' ', '-')}",
                            "kind": "public-private-role-overlap",
                            "tier": 2,
                            "profile_id": profile["id"],
                            "name": name,
                            "source": url,
                            "message": msg,
                            "innocent_explanations": [
                                "Municipal economic development offices sometimes co-locate staff or share directors with a regional chamber of commerce under a service agreement."
                            ],
                            "next_action": "Request any municipal contract, MOU, or payroll allocation governing Economic Development Corporation and Chamber of Commerce staffing.",
                        })
                        if msg not in profile["anomalies"]:
                            profile["anomalies"].append(msg)

        # 2. City Council roster pattern (works on clean extracted text or HTML text)
        plain = doc.get("content") or ""
        for name_match, role_match in council_re.findall(plain):
            name = _clean_text(name_match)
            role = _clean_text(role_match)
            if len(name.split()) > 3 or any(w.lower() in {"the", "members", "city", "serves", "terms", "biography", "contact"} for w in name.split()):
                continue
            _upsert_profile(store, {
                "id": _profile_id("official", name),
                "name": name,
                "category": "official",
                "tier": "local",
                "roles": [role],
                "departments": ["City Council"],
                "sources": [url],
            })

    # Emit dual-role anomalies where the exact same singular executive title appears on multiple names
    for (url, title), names in seen_role_map.items():
        if len(names) >= 2:
            msg = (
                f"Staff directory snapshot ({url}) simultaneously lists {len(names)} individuals "
                f"with the title '{title.title()}': {', '.join(names)}."
            )
            anomalies.append({
                "id": f"dual-role-{title.replace(' ', '-')}",
                "kind": "directory-dual-role",
                "tier": 2,
                "profile_id": _profile_id("official", names[0]),
                "names": names,
                "source": url,
                "message": msg,
                "innocent_explanations": [
                    "An outgoing official may remain listed on the web directory during a leadership transition or overlap period, or a prior entry may not have been unpublished yet."
                ],
                "next_action": "Request personnel appointment and separation effective dates for each named individual to clarify when authority transferred.",
            })
            for person_name in names:
                pid = _profile_id("official", person_name)
                if pid in store and msg not in store[pid]["anomalies"]:
                    store[pid]["anomalies"].append(msg)

    return anomalies


def _extract_minutes_and_banks(docs: list[dict], store: dict[str, dict]) -> list[dict]:
    anomalies: list[dict] = []
    # Map unique last names among council/official profiles for roll-call / motion matching
    last_to_pid: dict[str, list[str]] = defaultdict(list)
    for pid, prof in store.items():
        if prof["category"] == "official":
            parts = prof["name"].split()
            if parts:
                last_to_pid[_norm(parts[-1])].append(pid)

    def resolve_member(token: str) -> str | None:
        cleaned = _norm(token)
        if not cleaned:
            return None
        for pid, prof in store.items():
            if _norm(prof["name"]) == cleaned:
                return pid
        parts = cleaned.split()
        matches = last_to_pid.get(parts[-1], [])
        if not matches and len(parts) > 1:
            matches = last_to_pid.get(parts[0], [])
        if len(matches) == 1:
            return matches[0]
        # Prefer Council member if multiple share a surname
        council_matches = [pid for pid in matches if "City Council" in store[pid].get("departments", []) or any("council" in r.lower() for r in store[pid].get("roles", []))]
        if len(council_matches) == 1:
            return council_matches[0]
        return None

    # Initialize council voting/motion counters cleanly
    motion_by_re = re.compile(
        r"(?:Council Member|Alderman)\s+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?)\s+moved|"
        r"motion\b[^.]{0,120}?(?:made|offered)\s+by\s+(?:Council Member|Alderman)\s+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?)|"
        r"(?:offered|adopted)\s+by\s+(?:Council Member|Alderman)\s+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?)",
        re.I,
    )
    second_by_re = re.compile(
        r"seconded\s+by\s+(?:Council Member|Alderman)\s+([A-Z][a-zA-Z'-]+(?:\s+[A-Z][a-zA-Z'-]+)?)",
        re.I,
    )
    present_re = re.compile(r"Those present were\s+([^.]+)\.", re.I)
    absent_re = re.compile(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\s+(?:was|were)\s+absent\b", re.I)
    roll_call_re = re.compile(r"Roll Call:\s*([A-Za-z,;.\s-]+?(?:yes|no|abstain|aye|nay)\b[^A-Z\n]{0,30})", re.I)
    roll_item_re = re.compile(r"([A-Z][a-zA-Z'.-]+)\s*,\s*(yes|no|abstain|aye|nay)\b", re.I)
    bank_signer_re = re.compile(
        r"(RiverBank|First National Bank|Regions Bank|Simmons Bank|Centennial Bank|Southern Bank|Baxter Bank|Fidelity Bank)\b"
        r"[\s\S]{0,320}?authorized signers (?:are|include)[:\s]+([^.\n]+)\.",
        re.I,
    )

    stats: dict[str, Counter] = defaultdict(Counter)

    for doc in docs:
        url = doc.get("url", "")
        text = doc.get("content") or ""
        if "minutes" not in url.lower() and "those present were" not in doc.get("_lower", ""):
            continue

        pres_m = present_re.search(text)
        if pres_m:
            raw_list = re.sub(r"\band\b", ",", pres_m.group(1))
            for piece in raw_list.split(","):
                pid = resolve_member(piece)
                if pid:
                    stats[pid]["meetings_present"] += 1

        for abs_m in absent_re.finditer(text):
            pid = resolve_member(abs_m.group(1))
            if pid:
                stats[pid]["meetings_absent"] += 1

        for m in motion_by_re.finditer(text):
            tok = m.group(1) or m.group(2) or m.group(3)
            pid = resolve_member(tok)
            if pid:
                stats[pid]["motions_made"] += 1

        for m in second_by_re.finditer(text):
            pid = resolve_member(m.group(1))
            if pid:
                stats[pid]["motions_seconded"] += 1

        # Match Roll Call segments cleanly until next capitalized sentence phrase
        for rc_m in re.finditer(r"Roll Call:\s*([^A-Z]{0,10}(?:[A-Z][a-zA-Z'.-]+\s*,\s*(?:yes|no|abstain|aye|nay)[;,. ]*)+)", text, re.I):
            for name_tok, vote_tok in roll_item_re.findall(rc_m.group(1)):
                pid = resolve_member(name_tok)
                if pid:
                    v = vote_tok.lower()
                    if v in {"yes", "aye"}:
                        stats[pid]["votes_yes"] += 1
                    elif v in {"no", "nay"}:
                        stats[pid]["votes_no"] += 1
                    else:
                        stats[pid]["votes_abstain"] += 1

        # Detect Bank depository / CD authorized signers
        for bank_m in bank_signer_re.finditer(text):
            bank_name = _clean_text(bank_m.group(1))
            signers_raw = re.sub(r"\band\b", ",", bank_m.group(2))
            signer_names = [_clean_text(s) for s in signers_raw.split(",") if _clean_text(s)]
            bank_prof = _upsert_profile(store, {
                "id": _profile_id("bank", bank_name),
                "name": bank_name,
                "category": "bank",
                "tier": "local",
                "roles": ["Public Fund Depository / CD Holder"],
                "identifiers": {"authorized_signers": ", ".join(signer_names)},
                "sources": [url],
            })
            for signer in signer_names:
                spid = resolve_member(signer) or _profile_id("official", signer)
                if spid in store:
                    existing_roles = store[spid]["metrics"].setdefault("bank_signatory", [])
                    entry = f"{bank_name} ({url.split('/')[-1]})"
                    if entry not in existing_roles:
                        existing_roles.append(entry)
                if not any(isinstance(c, dict) and c.get("name") == signer for c in bank_prof["co_occurrences"]):
                    bank_prof["co_occurrences"].append({"id": spid, "name": signer, "count": 1, "shared_via": "authorized-cd-signer"})

    for pid, counter in stats.items():
        if pid in store:
            store[pid]["metrics"].update(dict(counter))

    return anomalies


def _extract_pdf_authors(evidence_dir: Path, store: dict[str, dict]) -> list[dict]:
    anomalies: list[dict] = []
    report = accountability_tracker.scan_evidence_pdfs(evidence_dir)
    last_to_official = defaultdict(list)
    for pid, prof in list(store.items()):
        if prof["category"] == "official":
            parts = prof["name"].split()
            if parts:
                last_to_official[_norm(parts[-1])].append(prof["name"])

    author_targets: list[tuple[dict, str]] = []
    seen_authors: set[str] = set()
    for pdf in report.get("pdfs", []):
        author = _clean_text(pdf.get("author", ""))
        if not author or author.lower() in {"unknown", "none", "scanner", "admin", "administrator"}:
            continue
        target = None
        for prof in store.values():
            if _norm(prof["name"]) == _norm(author):
                target = prof
                break
        if target is None:
            target = _upsert_profile(store, {
                "id": _profile_id("official", author),
                "name": author,
                "category": "official",
                "tier": "local",
                "roles": ["Document Metadata Author (/Author)"],
                "sources": [pdf.get("url") or pdf.get("path", "")],
            })
        authored = target["metrics"].setdefault("authored_pdfs", [])
        label = pdf.get("url") or pdf.get("path", "")
        if label and label not in authored:
            authored.append(label)
        if target["id"] not in seen_authors:
            seen_authors.add(target["id"])
            author_targets.append((target, label))

    for target, label in author_targets:
        parts = target["name"].split()
        authored = target["metrics"].get("authored_pdfs", [])
        if parts and target["roles"] == ["Document Metadata Author (/Author)"]:
            surname_matches = [n for n in last_to_official.get(_norm(parts[-1]), []) if _norm(n) != _norm(target["name"])]
            if surname_matches:
                note = (
                    f"PDF /Author metadata '{target['name']}' shares a surname with directory official(s) "
                    f"{', '.join(surname_matches)} across {len(authored)} captured PDF(s)."
                )
                if note not in target["anomalies"]:
                    target["anomalies"].append(note)
                anomalies.append({
                    "id": f"pdf-author-link-{_norm(target['name']).replace(' ', '-')}",
                    "kind": "pdf-author-crossref",
                    "tier": 3,
                    "profile_id": target["id"],
                    "name": target["name"],
                    "source": label,
                    "message": note,
                    "innocent_explanations": [
                        "An employee may use a legal first name in Office software and a shortened name in the public directory, or a shared template/workstation may populate the /Author field."
                    ],
                    "next_action": "Verify whether the PDF /Author corresponds to a listed staff member or a distinct preparer.",
                })
    return anomalies


def _extract_api_records(evidence_dir: Path, store: dict[str, dict]) -> list[dict]:
    anomalies: list[dict] = []
    api_dir = evidence_dir / "api"
    if not api_dir.is_dir():
        return anomalies

    usa_grouped: dict[str, dict] = {}
    address_groups: dict[str, list[tuple[str, str, str]]] = defaultdict(list)

    for json_path in sorted(api_dir.glob("*.json")):
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue

        # ProPublica Nonprofit Explorer single-organization response (rich EIN + address + 990 figures)
        if isinstance(data.get("organization"), dict):
            org = data["organization"]
            name = _clean_text(org.get("name", ""))
            ein = str(org.get("ein", "")).strip()
            if not name:
                continue
            addr_parts = [org.get("address", ""), org.get("city", ""), org.get("state", "")]
            full_addr = _clean_text(", ".join(p for p in addr_parts if p))
            filings = data.get("filings_with_data") or []
            latest = filings[0] if filings and isinstance(filings[0], dict) else {}
            prof = _upsert_profile(store, {
                "id": _profile_id("nonprofit", name),
                "name": name,
                "category": "nonprofit",
                "tier": "federal",
                "roles": [f"IRS Nonprofit (EIN {ein})" if ein else "IRS Nonprofit"],
                "addresses": [full_addr] if full_addr else [],
                "identifiers": {
                    "ein": ein,
                    "ntee_code": org.get("ntee_code") or "",
                    "subseccd": org.get("subseccd") or "",
                    "pdf_url": latest.get("pdf_url") or "",
                },
                "metrics": {
                    "latest_tax_year": latest.get("tax_prd_yr") or "",
                    "latest_revenue": latest.get("totrevenue"),
                    "latest_assets": latest.get("totassetsend"),
                    "officer_comp": latest.get("compnsatncurrofcr"),
                    "filings_count": len(filings),
                },
                "sources": [latest.get("pdf_url") or f"https://projects.propublica.org/nonprofits/organizations/{ein}"],
            })
            street_key = _norm(org.get("address", ""))
            city_key = _norm(org.get("city", ""))
            if street_key and len(street_key) > 3:
                address_groups[f"{street_key}|{city_key}"].append((prof["id"], name, full_addr))

        # ProPublica search results list
        for org in data.get("organizations") or []:
            if not isinstance(org, dict) or not org.get("name"):
                continue
            name = _clean_text(org["name"])
            ein = str(org.get("strein") or org.get("ein") or "").strip()
            city_state = _clean_text(", ".join(p for p in (org.get("city", ""), org.get("state", "")) if p))
            _upsert_profile(store, {
                "id": _profile_id("nonprofit", name),
                "name": name,
                "category": "nonprofit",
                "tier": "federal",
                "roles": [f"IRS Nonprofit ({ein})" if ein else "IRS Nonprofit"],
                "addresses": [city_state] if city_state else [],
                "identifiers": {"ein": ein, "ntee_code": org.get("ntee_code") or ""},
                "sources": [f"https://projects.propublica.org/nonprofits/organizations/{str(org.get('ein', '')).replace('-', '')}"],
            })

        # USAspending rows
        for row in data.get("results") or []:
            if not isinstance(row, dict) or not row.get("Recipient Name"):
                continue
            rname = _clean_text(row["Recipient Name"])
            if rname.upper() in PLACEHOLDER_RECIPIENTS:
                continue  # USAspending placeholders, not real recipients
            key = _norm(rname)
            entry = usa_grouped.setdefault(key, {
                "name": rname,
                "award_count": 0,
                "total_amount": 0.0,
                "agencies": [],
                "award_ids": [],
                "descriptions": [],
            })
            entry["award_count"] += 1
            try:
                entry["total_amount"] += float(row.get("Award Amount") or 0)
            except (TypeError, ValueError):
                pass
            agency = _clean_text(row.get("Awarding Agency", ""))
            if agency and agency not in entry["agencies"]:
                entry["agencies"].append(agency)
            awd_id = _clean_text(row.get("Award ID", ""))
            if awd_id and awd_id not in entry["award_ids"] and len(entry["award_ids"]) < 10:
                entry["award_ids"].append(awd_id)
            desc = _clean_text(row.get("Description", ""))
            if desc and desc not in entry["descriptions"] and len(entry["descriptions"]) < 5:
                entry["descriptions"].append(desc)

    for entry in usa_grouped.values():
        _upsert_profile(store, {
            "id": _profile_id("federal-recipient", entry["name"]),
            "name": entry["name"],
            "category": "federal-recipient",
            "tier": "federal",
            "roles": ["Federal Award / Contract Recipient"],
            "identifiers": {
                "sample_award_ids": ", ".join(entry["award_ids"]),
                "awarding_agencies": ", ".join(entry["agencies"]),
            },
            "metrics": {
                "award_count": entry["award_count"],
                "total_amount": round(entry["total_amount"], 2),
                "sample_descriptions": entry["descriptions"],
            },
            "sources": ["https://api.usaspending.gov/api/v2/search/spending_by_award/"],
        })

    # Flag shared IRS Form 990 mailing addresses (2+ distinct organizations at same PO Box / Street)
    for addr_key, members in address_groups.items():
        unique = list({pid: (pid, nm, full) for pid, nm, full in members}.values())
        if len(unique) < 2:
            continue
        display_addr = unique[0][2]
        names_joined = ", ".join(nm for _, nm, _ in unique)
        msg = f"{len(unique)} IRS-registered organizations share mailing address '{display_addr}': {names_joined}."
        anomalies.append({
            "id": f"shared-addr-{addr_key.replace('|', '-').replace(' ', '-')[:48]}",
            "kind": "shared-address-cluster",
            "tier": 2,
            "names": [nm for _, nm, _ in unique],
            "address": display_addr,
            "source": "ProPublica Nonprofit Explorer / IRS Form 990 captures",
            "message": msg,
            "innocent_explanations": [
                "Affiliated chambers, economic development corporations, and charitable foundations frequently share a suite or PO Box for administrative convenience."
            ],
            "next_action": "Compare Form 990 Part VII officer schedules and check whether public appropriations flow into entities sharing the same administrative address.",
        })
        for pid, _, _ in unique:
            if msg not in store[pid]["anomalies"]:
                store[pid]["anomalies"].append(msg)
            for other_pid, other_name, _ in unique:
                if other_pid != pid:
                    store[pid]["co_occurrences"].append({
                        "id": other_pid,
                        "name": other_name,
                        "count": 1,
                        "shared_via": f"shared-address: {display_addr}",
                    })

    return anomalies


def _snippet(text: str, start: int, end: int, radius: int = 120) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    prefix = "..." if lo > 0 else ""
    suffix = "..." if hi < len(text) else ""
    return prefix + text[lo:hi].strip() + suffix


def _cross_reference_profiles(profiles: list[dict], docs: list[dict], open_flags: list[dict]) -> None:
    """Attach document mentions, co-occurring profiles, linked discrepancies, and hierarchy URLs."""
    # Precompute document match sets per profile
    doc_hits: dict[str, set[int]] = defaultdict(set)
    by_id = {p["id"]: p for p in profiles}

    for prof in profiles:
        name = prof["name"]
        needle = name.lower()
        if len(needle) < 3:
            continue
        pattern = re.compile(r"\b" + re.escape(name) + r"\b", re.I)
        mentions = []
        matched_indices: set[int] = set()
        for idx, doc in enumerate(docs):
            if needle not in doc["_lower"]:
                continue
            content = doc.get("content") or ""
            m = pattern.search(content)
            if not m:
                continue
            matched_indices.add(idx)
            if len(mentions) < 8:
                mentions.append({
                    "title": doc.get("title") or doc.get("url", ""),
                    "url": doc.get("url", ""),
                    "excerpt": _snippet(content, m.start(), m.end()),
                })
        doc_hits[prof["id"]] = matched_indices
        prof["document_count"] = len(matched_indices)
        prof["mentions"] = mentions

        # Linked open discrepancies
        linked = []
        for flag in open_flags:
            haystack = " ".join([
                str(flag.get("message", "")),
                str((flag.get("link") or {}).get("detail", "")),
                " ".join(str(f.get("passage", "")) for f in flag.get("facts", [])),
            ]).lower()
            if needle in haystack and pattern.search(haystack):
                linked.append({
                    "id": flag.get("id", ""),
                    "kind": flag.get("kind", ""),
                    "tier": flag.get("tier", 3),
                    "message": flag.get("message", ""),
                })
        prof["linked_discrepancies"] = linked
        prof["hierarchy_links"] = hierarchy_links(name)

    # Co-occurrences from shared captured documents (preserve existing address/bank co-occurrences)
    for prof in profiles:
        my_docs = doc_hits.get(prof["id"], set())
        existing_co = {
            c["name"]: c for c in prof.get("co_occurrences", []) if isinstance(c, dict) and c.get("name")
        }
        if my_docs:
            counts: Counter = Counter()
            for other in profiles:
                if other["id"] == prof["id"]:
                    continue
                shared = len(my_docs & doc_hits.get(other["id"], set()))
                if shared > 0:
                    counts[other["id"]] = shared
            for other_id, shared_count in counts.most_common(12):
                other_name = by_id[other_id]["name"]
                if other_name in existing_co:
                    existing_co[other_name]["count"] = max(existing_co[other_name].get("count", 0), shared_count)
                else:
                    existing_co[other_name] = {
                        "id": other_id,
                        "name": other_name,
                        "count": shared_count,
                        "shared_via": "co-mentioned in captured records",
                    }
        prof["co_occurrences"] = sorted(existing_co.values(), key=lambda c: c.get("count", 0), reverse=True)[:15]


def _sync_to_places(evidence_dir: Path, profiles: list[dict]) -> int:
    places_path = evidence_dir / "places.json"
    existing = property_map.load_places(places_path)
    seen = {(_norm(p.get("name", "")), _norm(p.get("source", ""))) for p in existing}
    added = 0
    for prof in profiles:
        cat = prof.get("category")
        if cat not in {"nonprofit", "bank", "federal-recipient"}:
            continue
        place_kind = "nonprofit" if cat == "nonprofit" else ("bank" if cat == "bank" else "business")
        source = (prof.get("sources") or [""])[0]
        if not source:
            continue
        key = (_norm(prof["name"]), _norm(source))
        if key in seen:
            continue
        seen.add(key)
        addr = (prof.get("addresses") or [""])[0]
        ids = prof.get("identifiers") or {}
        existing.append({
            "id": str(uuid4()),
            "name": prof["name"],
            "kind": place_kind,
            "tier": prof.get("tier", "federal"),
            "address": addr,
            "parcel_id": "",
            "owner": "",
            "agent": "",
            "officer": ids.get("authorized_signers", ""),
            "lender": "",
            "entity_id": ids.get("ein", ""),
            "grant_or_contract_id": ids.get("sample_award_ids", ""),
            "mailing_address": addr,
            "note": "; ".join(prof.get("roles", [])[:2]),
            "source": source,
            "source_date": "",
            "lat": None,
            "lon": None,
        })
        added += 1
    if added > 0:
        places_path.parent.mkdir(parents=True, exist_ok=True)
        places_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return added


def autopopulate_profiles(evidence_dir: Path | str = "evidence") -> dict:
    """Extract officials, council voting/motion patterns, nonprofits, banks, and contractors into profiles.json."""
    base = Path(evidence_dir)
    profiles_path = base / "profiles.json"

    # Preserve existing user_searched profiles & custom notes cleanly
    store: dict[str, dict] = {}
    if profiles_path.exists():
        try:
            saved = json.loads(profiles_path.read_text(encoding="utf-8"))
            for p in saved.get("profiles", []):
                if isinstance(p, dict) and p.get("id") and p.get("user_searched"):
                    p["anomalies"] = []
                    store[p["id"]] = p
        except (OSError, json.JSONDecodeError):
            pass

    docs = _load_documents(base)
    raw_anomalies: list[dict] = []
    raw_anomalies.extend(_extract_directory_and_council(base, docs, store))
    raw_anomalies.extend(_extract_minutes_and_banks(docs, store))
    raw_anomalies.extend(_extract_pdf_authors(base, store))
    raw_anomalies.extend(_extract_api_records(base, store))

    anomalies: list[dict] = []
    seen_anomaly_keys: set[tuple[str, str]] = set()
    for a in raw_anomalies:
        key = (a.get("kind", ""), a.get("name") or ",".join(sorted(a.get("names", []))) or a.get("address", ""))
        if key not in seen_anomaly_keys:
            seen_anomaly_keys.add(key)
            anomalies.append(a)

    open_flags = [f for f in load_flags(base / "discrepancy-flags.json") if f.get("status") == "open"]
    profiles = list(store.values())
    _cross_reference_profiles(profiles, docs, open_flags)

    # Sort: searched/anomalous first, then document mentions, then revenue/awards
    profiles.sort(key=lambda p: (
        -(1 if p.get("user_searched") else 0),
        -len(p.get("anomalies", [])),
        -p.get("document_count", 0),
        p.get("name", "").lower(),
    ))

    synced_places = _sync_to_places(base, profiles)
    counts = dict(Counter(p.get("category", "other") for p in profiles))
    counts["total"] = len(profiles)
    counts["anomalies"] = len(anomalies)
    counts["synced_places"] = synced_places

    payload = {
        "generated_at": _now_iso(),
        "counts": counts,
        "anomalies": anomalies,
        "profiles": profiles,
    }
    base.mkdir(parents=True, exist_ok=True)
    profiles_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def load_or_build_profiles(evidence_dir: Path | str = "evidence", query: str = "", category: str = "") -> dict:
    """Return profiles.json (building it from evidence/ if missing), optionally filtered."""
    base = Path(evidence_dir)
    profiles_path = base / "profiles.json"
    if not profiles_path.exists():
        data = autopopulate_profiles(base)
    else:
        try:
            data = json.loads(profiles_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = autopopulate_profiles(base)

    profiles = data.get("profiles", [])
    q_clean = _clean_text(query).lower()
    cat_clean = _clean_text(category).lower()

    if q_clean:
        check_adult_query(query)
        profiles = [
            p for p in profiles
            if q_clean in p.get("name", "").lower()
            or q_clean in " ".join(p.get("roles", [])).lower()
            or q_clean in " ".join(p.get("departments", [])).lower()
            or q_clean in json.dumps(p.get("identifiers", {})).lower()
        ]
    if cat_clean and cat_clean != "all":
        if cat_clean == "anomalies":
            profiles = [p for p in profiles if p.get("anomalies")]
        elif cat_clean == "searched":
            profiles = [p for p in profiles if p.get("user_searched")]
        else:
            profiles = [p for p in profiles if p.get("category") == cat_clean]

    return {
        "generated_at": data.get("generated_at", _now_iso()),
        "counts": data.get("counts", {"total": len(data.get("profiles", []))}),
        "anomalies": data.get("anomalies", []),
        "profiles": profiles,
    }


def search_and_register(
    evidence_dir: Path | str,
    query: str,
    tier: str = "local",
    category: str = "person-or-entity",
    role: str = "",
    notes: str = "",
) -> dict:
    """Reverse-search an adult person or entity across all captured tiers and persist in profiles.json."""
    cleaned_name = check_adult_query(query)
    tier_clean = _clean_text(tier).lower() or "local"
    cat_clean = _clean_text(category).lower() or "person-or-entity"
    if tier_clean not in VALID_TIERS:
        raise ValueError(f"Tier must be one of: {', '.join(VALID_TIERS)}.")
    if cat_clean not in VALID_CATEGORIES:
        raise ValueError(f"Category must be one of: {', '.join(VALID_CATEGORIES)}.")

    base = Path(evidence_dir)
    data = load_or_build_profiles(base)
    profiles = data.get("profiles", [])
    store = {p["id"]: p for p in profiles}

    # Check if an existing profile matches by normalized exact name
    norm_q = _norm(cleaned_name)
    exact_match = next((p for p in profiles if _norm(p["name"]) == norm_q), None)
    if exact_match:
        target = exact_match
        target["user_searched"] = True
        if role:
            role_c = _clean_text(role)
            if role_c not in target["roles"]:
                target["roles"].append(role_c)
        if notes:
            notes_c = _clean_text(notes)
            target["notes"] = (target.get("notes", "") + "\n" + notes_c).strip() if target.get("notes") else notes_c
        target["updated_at"] = _now_iso()
    else:
        target = _upsert_profile(store, {
            "id": _profile_id(cat_clean, cleaned_name),
            "name": cleaned_name,
            "category": cat_clean,
            "tier": tier_clean,
            "roles": [_clean_text(role)] if role else [],
            "notes": _clean_text(notes),
            "user_searched": True,
            "sources": ["Investigator reverse-search & hierarchy registration"],
        })
        profiles = list(store.values())

    docs = _load_documents(base)
    open_flags = [f for f in load_flags(base / "discrepancy-flags.json") if f.get("status") == "open"]
    _cross_reference_profiles(profiles, docs, open_flags)

    # Sort and persist updated profiles.json
    profiles.sort(key=lambda p: (
        -(1 if p.get("user_searched") else 0),
        -len(p.get("anomalies", [])),
        -p.get("document_count", 0),
        p.get("name", "").lower(),
    ))
    counts = dict(Counter(p.get("category", "other") for p in profiles))
    counts["total"] = len(profiles)
    counts["anomalies"] = len(data.get("anomalies", []))

    updated_payload = {
        "generated_at": _now_iso(),
        "counts": counts,
        "anomalies": data.get("anomalies", []),
        "profiles": profiles,
    }
    (base / "profiles.json").write_text(json.dumps(updated_payload, indent=2), encoding="utf-8")

    partial_matches = [
        p for p in profiles
        if p["id"] != target["id"] and (norm_q in _norm(p["name"]) or _norm(p["name"]) in norm_q)
    ]
    return {
        "status": "ok",
        "profile": target,
        "related_profiles": partial_matches[:10],
        "counts": counts,
    }
