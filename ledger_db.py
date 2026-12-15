"""The ledger: one normalized SQLite database of people, organizations, roles, addresses, documents and flags.

Everything in it is derived from records already preserved under evidence/ (captured pages and PDFs,
IRS registry and Form 990 files, FDIC bank data, ProPublica/USAspending API captures, minutes-derived profiles,
mapped places), so it can always be rebuilt from scratch: `python3 ledger_db.py`.

What it is for: type a name or an entity and see every place it appears, who it is recorded alongside, and what is
still missing. Two safeguards run through it:
  * A person who appears in two sources with the same first and last name is shown as a NAME MATCH only. Nothing
    here confirms identity; confirm with an address, middle name or filing number before linking anyone.
  * Roles are source records ("Form 990 lists X as director"), never statements about conduct.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import doc_class
import irs990_officers

DEFAULT_CITIES = {"PARAGOULD", "MARMADUKE", "LAFE", "DELAPLAINE", "OAK GROVE HEIGHTS", "WALCOTT", "BEECH GROVE"}
DEFAULT_ZIPS = {"72450", "72451", "72443"}
GENERIC_ADDRESS_LIMIT = 15
KIND_PRIORITY = {"person": 1, "property": 1, "agency": 1, "business": 2, "nonprofit": 3, "church": 4, "bank": 4}

SCHEMA = """
CREATE TABLE entity(id INTEGER PRIMARY KEY, grp TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, norm TEXT NOT NULL,
  key TEXT UNIQUE NOT NULL, ein TEXT, address TEXT, city TEXT, state TEXT, zip TEXT, scope INTEGER DEFAULT 0,
  sources TEXT DEFAULT '[]', attrs TEXT DEFAULT '{}');
CREATE INDEX entity_ein ON entity(ein); CREATE INDEX entity_kind ON entity(kind); CREATE INDEX entity_norm ON entity(norm);
CREATE INDEX idx_entity_kind_scope_norm ON entity(kind, scope, norm);
CREATE TABLE entity_alias(entity_id INTEGER NOT NULL, alias_raw TEXT NOT NULL, alias_norm TEXT NOT NULL,
  resolution_method TEXT NOT NULL, lineage_tier TEXT NOT NULL, confidence REAL NOT NULL, source TEXT,
  UNIQUE(entity_id, alias_norm, lineage_tier));
CREATE INDEX idx_alias_norm ON entity_alias(alias_norm);
CREATE INDEX idx_alias_entity ON entity_alias(entity_id);
CREATE TABLE address(entity_id INTEGER NOT NULL, addr_key TEXT NOT NULL, raw TEXT, label TEXT);
CREATE INDEX address_key ON address(addr_key); CREATE INDEX address_entity ON address(entity_id);
CREATE TABLE role(id INTEGER PRIMARY KEY, member_id INTEGER NOT NULL, org_id INTEGER NOT NULL, kind TEXT NOT NULL, title TEXT,
  year TEXT, comp REAL, amount REAL, detail TEXT, source TEXT, source_url TEXT, basis TEXT);
CREATE INDEX role_member ON role(member_id); CREATE INDEX role_org ON role(org_id);
CREATE INDEX idx_role_member_org ON role(member_id, org_id, kind);
CREATE INDEX idx_role_org_member ON role(org_id, member_id, kind);
CREATE TABLE doc(id INTEGER PRIMARY KEY, sha256 TEXT, url TEXT, host TEXT, title TEXT, doc_class TEXT, content_type TEXT,
  chars INTEGER, captured_at TEXT);
CREATE VIRTUAL TABLE doc_fts USING fts5(title, content, doc_id UNINDEXED);
CREATE TABLE mention(entity_id INTEGER NOT NULL, doc_id INTEGER NOT NULL, excerpt TEXT);
CREATE INDEX mention_entity ON mention(entity_id);
CREATE INDEX idx_mention_entity_doc ON mention(entity_id, doc_id);
CREATE TABLE flag(id TEXT PRIMARY KEY, kind TEXT, tier INTEGER, message TEXT, next_action TEXT, source_url TEXT);
CREATE TABLE flag_entity(flag_id TEXT NOT NULL, entity_id INTEGER NOT NULL);
CREATE INDEX flag_entity_entity ON flag_entity(entity_id);
CREATE VIRTUAL TABLE entity_fts USING fts5(name, norm, entity_id UNINDEXED);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE VIEW v_shared_address AS
  SELECT a.addr_key, COUNT(DISTINCT a.entity_id) AS entities, GROUP_CONCAT(DISTINCT e.name) AS names
  FROM address a JOIN entity e ON e.id = a.entity_id GROUP BY a.addr_key HAVING COUNT(DISTINCT a.entity_id) > 1;
"""

LINEAGE_RANK = {
    "deterministic-registry": (4, 1.0),
    "structured-html-directory": (3, 0.95),
    "pdf-text-layer": (2, 0.85),
    "ocr-heuristic": (1, 0.60),
}


def classify_lineage(source: str, basis: str = "") -> tuple[str, float]:
    """Return (lineage_tier, confidence_score) separating deterministic registries from OCR/heuristic extractions."""
    s_low = str(source or "").lower()
    b_low = str(basis or "").lower()
    if b_low in {"ein-filing", "registry-record"} or any(k in s_low for k in ("irs ", "form 990", "business master file", "fdic", "usaspending", "propublica")):
        return "deterministic-registry", 1.0
    if any(k in s_low for k in ("directory", "council page", "mapped place")):
        return "structured-html-directory", 0.95
    if "ocr" in s_low or b_low == "ocr":
        return "ocr-heuristic", 0.60
    return "pdf-text-layer", 0.85

ORG_WORDS = re.compile(r"\b(inc|llc|l l c|corp|corporation|company|co|ltd|lp|llp|bank|church|ministries|ministry|foundation|association|club|"
                       r"society|trust|partners|properties|holdings|enterprises|services|school|district|city of|county|department|authority|group|"
                       r"fund|temple|chapel|baptist|methodist|lodge|union|league|council|committee|board|chamber|commerce|corporation|clinic|hospital|"
                       r"realty|appraisals|flipping|construction|electric|insurance|college|university)\b", re.IGNORECASE)
CHURCH_WORDS = re.compile(r"\b(church|chapel|ministr\w+|baptist|methodist|presbyterian|pentecostal|assembly of god|congregation|temple|"
                          r"cathedral|parish|synagogue|mosque|tabernacle|fellowship|apostolic|lutheran|catholic|worship|gospel)\b", re.IGNORECASE)
FRATERNAL_WORDS = re.compile(r"\b(knights|lodge|club|legion|masons?|rotary|lions|kiwanis|veterans|association|society|order of|fraternal|auxiliary)\b", re.IGNORECASE)
SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "md", "dds", "phd", "esq", "mr", "mrs", "ms", "dr", "rev", "pastor", "hon"}
SMALL = {"of", "the", "and", "for", "in", "on", "at", "to", "a", "an"}
KEEP_UPPER = {"llc", "inc", "lp", "llp", "po", "usa", "pc", "pa", "ii", "iii", "iv", "edc", "ar", "us", "usda", "hud", "fbo", "tx"}
ABBREVIATIONS = {"STREET": "ST", "ROAD": "RD", "HIGHWAY": "HWY", "DRIVE": "DR", "AVENUE": "AVE", "BOULEVARD": "BLVD", "LANE": "LN",
                 "COURT": "CT", "SOUTH": "S", "NORTH": "N", "EAST": "E", "WEST": "W", "CIRCLE": "CIR", "PLACE": "PL"}

COVERAGE_NOTES = {
    "church": "Churches are not required to file Form 990, so officers and finances are usually not public. The IRS registry shows registration, "
              "address and any 'in care of' name. Officers or a registered agent may appear in Secretary of State filings and property records (search by hand and save the page).",
    "nonprofit": "Form 990 filings list officers, directors, top-paid staff, contractors and insider transactions. Small organizations file a postcard (990-N) with no names.",
    "bank": "FDIC data shows branches and holding company. Directors and officers are not in FDIC data; public holding companies list them in SEC proxy filings, "
            "otherwise check Secretary of State filings and Arkansas Ethics Commission disclosures.",
    "person": "Shown only where the name appears in preserved records. Check Secretary of State filings, property records, CourtConnect and ethics filings for this exact name, and confirm identity before linking.",
    "business": "Check Secretary of State for officers and registered agent, and the Arkansas Ethics Commission for contributions.",
}
IDENTITY_NOTE = ("A matching name is not a confirmed identity. People are linked here by first and last name only. "
                 "Confirm with an address, middle name, filing number or other detail before treating two records as one person.")


# ------------------------------------------------------------------ normalizers

def norm_name(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", str(text or "").lower().replace("&", " and "))).strip()


def person_key(name: str) -> str | None:
    s = str(name or "").lower().strip()
    if "," in s:
        last, _, first = s.partition(",")
        s = f"{first} {last}"
    tokens = [t.strip("'") for t in re.sub(r"[^a-z' -]", " ", s).replace("-", " ").split()]
    tokens = [t for t in tokens if t and t not in SUFFIXES]
    core = [t for t in tokens if len(t) > 1]
    return f"{core[0]} {core[-1]}" if len(core) >= 2 else None


def looks_like_org(name: str) -> bool:
    return bool(ORG_WORDS.search(name)) or any(ch.isdigit() for ch in name) or "&" in name or person_key(name) is None


def display(text: str) -> str:
    text = " ".join(str(text or "").split())
    if not text or not (text.isupper() or text.islower()):
        return text
    words = []
    for index, word in enumerate(text.lower().split()):
        bare = re.sub(r"[^a-z]", "", word)
        if bare in KEEP_UPPER:
            words.append(word.upper())
        elif index and bare in SMALL:
            words.append(word)
        else:
            words.append(re.sub(r"(^|[-'/])([a-z])", lambda m: m.group(1) + m.group(2).upper(), word))
    return " ".join(words)


def addr_key(street: str, city: str = "") -> str:
    s = re.sub(r"\bP\.?\s?O\.?\s*BOX\b", "PO BOX", str(street or "").upper())
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\b(STE|SUITE|UNIT|APT|BLDG|ROOM|RM)\s*\w*\s*$", "", s.strip())
    s = " ".join(ABBREVIATIONS.get(t, t) for t in s.split())
    if not re.search(r"\d", s):
        return ""
    return f"{s}|{' '.join(str(city or '').upper().split())}"


def ein_digits(value) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return digits.zfill(9) if digits else ""


# ------------------------------------------------------------------ scope

def load_scope(evidence_dir: Path) -> dict:
    scope = {"cities": set(DEFAULT_CITIES), "zips": set(DEFAULT_ZIPS)}
    try:
        data = json.loads((evidence_dir / "scope.json").read_text(encoding="utf-8"))
        scope["cities"] = {str(c).upper() for c in data.get("cities", scope["cities"])}
        scope["zips"] = {str(z)[:5] for z in data.get("zips", scope["zips"])}
    except (OSError, json.JSONDecodeError):
        pass
    return scope


def in_scope(scope: dict, city: str, zip_code: str) -> bool:
    return str(city or "").upper().strip() in scope["cities"] or str(zip_code or "")[:5] in scope["zips"]


# ------------------------------------------------------------------ builder

class Builder:
    def __init__(self, connection: sqlite3.Connection, scope: dict) -> None:
        self.db, self.scope = connection, scope
        self.by_key: dict[str, int] = {}
        self.by_org_norm: dict[str, int] = {}
        self.role_seen: set[tuple] = set()
        self.stats = defaultdict(int)

    def _insert(self, grp, kind, name, norm, key, ein="", address="", city="", state="", zip_code="", scope=0, source="", attrs=None) -> int:
        cursor = self.db.execute(
            "INSERT INTO entity(grp,kind,name,norm,key,ein,address,city,state,zip,scope,sources,attrs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (grp, kind, name, norm, key, ein, address, city, state, zip_code, int(scope), json.dumps([source] if source else []), json.dumps(attrs or {})))
        self.by_key[key] = cursor.lastrowid
        return cursor.lastrowid

    def _touch(self, entity_id: int, source: str, kind: str | None = None, attrs: dict | None = None, scope: int = 0,
               address: str = "", city: str = "", state: str = "", zip_code: str = "", ein: str = "") -> None:
        row = self.db.execute("SELECT sources, attrs, kind, scope, address, ein FROM entity WHERE id=?", (entity_id,)).fetchone()
        sources = json.loads(row[0])
        if source and source not in sources:
            sources.append(source)
        merged = json.loads(row[1])
        for key, value in (attrs or {}).items():
            if value not in (None, "", [], {}):
                merged[key] = value
        new_kind = kind if kind and KIND_PRIORITY.get(kind, 0) > KIND_PRIORITY.get(row[2], 0) else row[2]
        self.db.execute("UPDATE entity SET sources=?, attrs=?, kind=?, scope=MAX(scope,?), address=COALESCE(NULLIF(address,''),?), "
                        "city=COALESCE(NULLIF(city,''),?), state=COALESCE(NULLIF(state,''),?), zip=COALESCE(NULLIF(zip,''),?), ein=COALESCE(NULLIF(ein,''),?) WHERE id=?",
                        (json.dumps(sources), json.dumps(merged), new_kind, int(scope), address, city, state, zip_code, ein, entity_id))

    def record_alias(self, entity_id: int, raw_name: str, method: str, source: str, basis: str = "") -> None:
        cleaned = " ".join(str(raw_name or "").split())
        alias_n = norm_name(cleaned)
        if not cleaned or not alias_n:
            return
        tier, conf = classify_lineage(source, basis)
        self.db.execute(
            "INSERT OR IGNORE INTO entity_alias(entity_id, alias_raw, alias_norm, resolution_method, lineage_tier, confidence, source) VALUES (?,?,?,?,?,?,?)",
            (entity_id, cleaned, alias_n, method, tier, conf, source or ""),
        )

    def person(self, name: str, source: str, attrs=None, scope=0) -> int | None:
        key = person_key(name)
        if not key:
            return None
        full = f"p:{key}"
        if full in self.by_key:
            eid = self.by_key[full]
            self._touch(eid, source, attrs=attrs, scope=scope)
            self.record_alias(eid, display(name), "person-first-last-key", source)
            return eid
        self.stats["people"] += 1
        eid = self._insert("person", "person", display(name), key, full, scope=scope, source=source, attrs=attrs)
        self.record_alias(eid, display(name), "person-first-last-key", source)
        return eid

    def org(self, name: str, kind: str, source: str, ein: str = "", address="", city="", state="", zip_code="", scope=0, attrs=None, key: str = "") -> int:
        norm = norm_name(name)
        ein = ein_digits(ein)
        method = "fdic-cert-canonical" if key else ("ein-canonical" if ein else "org-normalized-name")
        entity_id = None
        for candidate in ([f"o:cert:{key}"] if key else []) + ([f"o:ein:{ein}"] if ein else []):
            entity_id = self.by_key.get(candidate)
            if entity_id:
                break
        if entity_id is None and norm in self.by_org_norm:
            candidate = self.by_org_norm[norm]
            candidate_ein = self.db.execute("SELECT ein FROM entity WHERE id=?", (candidate,)).fetchone()[0] or ""
            if not (ein and candidate_ein and candidate_ein != ein):  # two EINs are two organizations, whatever they are called
                entity_id = candidate
        if entity_id is not None:
            self._touch(entity_id, source, kind=kind, attrs=attrs, scope=scope, address=address, city=city, state=state, zip_code=zip_code, ein=ein)
            if ein:
                self.by_key.setdefault(f"o:ein:{ein}", entity_id)
        else:
            full = f"o:cert:{key}" if key else (f"o:ein:{ein}" if ein else f"o:{norm}")
            if full in self.by_key:
                entity_id = self.by_key[full]
            else:
                self.stats["orgs"] += 1
                entity_id = self._insert("org", kind, display(name), norm, full, ein=ein, address=address, city=city, state=state, zip_code=zip_code,
                                         scope=scope, source=source, attrs=attrs)
            self.by_org_norm.setdefault(norm, entity_id)
        self.record_alias(entity_id, display(name), method, source)
        if address:
            self.add_address(entity_id, address, city, "primary")
        return entity_id

    def add_address(self, entity_id: int, street: str, city: str = "", label: str = "") -> None:
        key = addr_key(street, city)
        if key and (entity_id, key) not in self.role_seen:
            self.role_seen.add((entity_id, key))
            self.db.execute("INSERT INTO address VALUES (?,?,?,?)", (entity_id, key, f"{street}, {city}".strip(", "), label))

    def entity_for(self, name: str, source: str, scope=0) -> int | None:
        """A person or an organization, whichever the name looks like."""
        name = " ".join(str(name or "").split())
        if not name:
            return None
        if looks_like_org(name):
            return self.org(name, "business", source, scope=scope)
        return self.person(name, source, scope=scope)

    def role(self, member_id: int | None, org_id: int | None, kind: str, source: str, title="", year="", comp=None, amount=None,
             detail="", source_url="", basis="") -> None:
        if not member_id or not org_id or member_id == org_id:
            return
        fingerprint = (member_id, org_id, kind, title, year, comp, amount, detail[:60])
        if fingerprint in self.role_seen:
            return
        self.role_seen.add(fingerprint)
        self.stats["roles"] += 1
        self.db.execute("INSERT INTO role(member_id,org_id,kind,title,year,comp,amount,detail,source,source_url,basis) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (member_id, org_id, kind, title, str(year or ""), comp, amount, detail, source, source_url, basis))


# ------------------------------------------------------------------ loaders

def _read_manifest(evidence_dir: Path) -> list[dict]:
    items = []
    for path in sorted(evidence_dir.glob("*manifest*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("status") == "collected" and item.get("raw_file"):
                items.append(item)
    return items


def _resolve(evidence_dir: Path, raw_file: str) -> Path | None:
    path = Path(raw_file)
    rel = evidence_dir / path.relative_to("evidence") if path.parts and path.parts[0] == "evidence" else evidence_dir / path
    for candidate in (path, rel, evidence_dir.parent / raw_file, evidence_dir / path.name):
        if candidate.is_file():
            return candidate
    return None


def _latest(items: list[dict], family: str, content_type: str, contains: str = "") -> list[dict]:
    chosen = [i for i in items if i.get("source_family") == family and i.get("content_type") == content_type and contains in i.get("url", "")]
    return sorted(chosen, key=lambda i: i.get("captured_at", ""))


def load_bmf(builder: Builder, evidence_dir: Path, manifest: list[dict]) -> dict:
    captures = _latest(manifest, "nonprofit-registry", "text/csv")
    if not captures:
        return {"rows": 0}
    capture = captures[-1]
    path = _resolve(evidence_dir, capture["raw_file"])
    if not path:
        return {"rows": 0}
    source = f"IRS Exempt Organizations Business Master File ({capture.get('captured_at', '')[:10]})"
    rows = in_scope_orgs = churches = 0
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            ein, name = ein_digits(row.get("EIN")), (row.get("NAME") or "").strip()
            if not ein or not name:
                continue
            rows += 1
            city, zip5 = (row.get("CITY") or "").strip(), (row.get("ZIP") or "")[:5]
            scoped = in_scope(builder.scope, city, zip5)
            is_church = bool(CHURCH_WORDS.search(name)) or (row.get("NTEE_CD") or "").startswith("X") or \
                (row.get("FOUNDATION") == "10" and not FRATERNAL_WORDS.search(name))
            attrs = {key: row.get(col) for key, col in (("ntee", "NTEE_CD"), ("subsection", "SUBSECTION"), ("foundation_code", "FOUNDATION"), ("group_exemption", "GROUP"),
                                                       ("ruling", "RULING"), ("status", "STATUS"), ("assets", "ASSET_AMT"), ("income", "INCOME_AMT"),
                                                       ("revenue", "REVENUE_AMT"), ("tax_period", "TAX_PERIOD"), ("filing_requirement", "FILING_REQ_CD"))}
            if row.get("GROUP") and row.get("GROUP") != "0000":
                attrs["group_exemption_note"] = f"Listed under IRS group exemption {row['GROUP']}: may be a local chapter of a larger organization."
            org_id = builder.org(name, "church" if is_church else "nonprofit", source, ein=ein, address=(row.get("STREET") or "").strip(), city=city,
                                 state=(row.get("STATE") or "").strip(), zip_code=zip5, scope=int(scoped), attrs=attrs)
            in_scope_orgs += scoped
            churches += is_church and scoped
            ico = re.sub(r"^\s*(%|C/O|CO\b|ATTN:?|ATTENTION:?)\s*", "", (row.get("ICO") or "").strip(), flags=re.IGNORECASE).strip()
            if ico:
                member = builder.entity_for(ico, source, scope=int(scoped))
                builder.role(member, org_id, "care-of", source, title="Listed 'in care of' on IRS registry", year=(row.get("TAX_PERIOD") or "")[:4],
                             source_url=capture["url"], basis="registry-record")
    return {"rows": rows, "scope_orgs": in_scope_orgs, "scope_churches": churches, "captured_at": capture.get("captured_at", "")}


def load_fdic(builder: Builder, evidence_dir: Path, manifest: list[dict]) -> dict:
    banks = 0
    institutions: dict[str, dict] = {}
    for capture in _latest(manifest, "bank-registry", "application/json", "/institutions"):
        path = _resolve(evidence_dir, capture["raw_file"])
        if path:
            for row in json.loads(path.read_text(encoding="utf-8")).get("data", []):
                data = row.get("data", {})
                institutions[str(data.get("CERT", ""))] = data
    for capture in _latest(manifest, "bank-registry", "application/json", "/locations"):
        path = _resolve(evidence_dir, capture["raw_file"])
        if not path:
            continue
        source = f"FDIC BankFind ({capture.get('captured_at', '')[:10]})"
        branches: dict[str, list[dict]] = defaultdict(list)
        names: dict[str, str] = {}
        for row in json.loads(path.read_text(encoding="utf-8")).get("data", []):
            data = row.get("data", {})
            cert = str(data.get("CERT", ""))
            if cert:
                names.setdefault(cert, data.get("NAME", ""))
                branches[cert].append({"address": data.get("ADDRESS", ""), "city": data.get("CITY", ""), "zip": data.get("ZIP", ""), "main_office": bool(data.get("MAINOFF"))})
        for cert, name in names.items():
            inst = institutions.get(cert, {})
            primary = next((b for b in branches[cert] if b["main_office"]), branches[cert][0])
            bank_id = builder.org(inst.get("NAME") or name, "bank", source, address=primary["address"], city=primary["city"], state="AR", zip_code=primary["zip"], scope=1,
                                  attrs={"fdic_cert": cert, "branches_in_county": branches[cert], "assets_thousands": inst.get("ASSET"), "established": inst.get("ESTYMD"),
                                         "active": inst.get("ACTIVE"), "website": inst.get("WEBADDR")}, key=cert)
            for branch in branches[cert]:
                builder.add_address(bank_id, branch["address"], branch["city"], "branch")
            if inst.get("NAMEHCR"):
                holding = builder.org(inst["NAMEHCR"], "business", source, scope=1)
                builder.role(bank_id, holding, "subsidiary-of", source, title="Bank holding company (FDIC)", source_url=capture["url"], basis="registry-record")
            banks += 1
    return {"banks": banks}


def load_990(builder: Builder, evidence_dir: Path, manifest: list[dict]) -> dict:
    url_by_sha = {i.get("sha256"): i.get("url") for i in manifest if i.get("content_type") == "application/xml"}
    filings = irs990_officers.load_filings(evidence_dir)
    orgs = set()
    for filing in filings:
        ein = ein_digits(filing["ein"])
        source = f"IRS Form {filing['form']} e-file, tax year {filing['tax_year']}"
        link = url_by_sha.get(filing["sha256"], filing["file"])
        org_id = builder.org(filing["name"] or f"EIN {ein}", "nonprofit", source, ein=ein)
        orgs.add(ein)
        scoped = bool(builder.db.execute("SELECT scope FROM entity WHERE id=?", (org_id,)).fetchone()[0])
        for officer in filing["officers"]:
            member = builder.entity_for(officer["name"], source, scope=int(scoped))
            kinds = officer["flags"] or ["officer"]
            builder.role(member, org_id, "officer-director", source, title=officer["title"], year=filing["tax_year"], comp=officer["comp"],
                         detail=", ".join(kinds) + (f"; {officer['hours']} hrs/week" if officer["hours"] else ""), source_url=link, basis="ein-filing")
        for contractor in filing["contractors"]:
            member = builder.entity_for(contractor["name"], source, scope=int(scoped))
            builder.role(member, org_id, "paid-contractor", source, title=contractor["services"], year=filing["tax_year"], amount=contractor["comp"], source_url=link, basis="ein-filing")
        for insider in filing["insiders"]:
            member = builder.entity_for(insider["name"], source, scope=int(scoped))
            builder.role(member, org_id, f"insider-{insider['kind']}", source, title=insider["relationship"], year=filing["tax_year"], amount=insider["amount"],
                         detail=insider["description"], source_url=link, basis="ein-filing")
        for related in filing["related_orgs"]:
            builder.role(builder.org(related, "nonprofit", source, scope=int(scoped)), org_id, "related-organization", source, year=filing["tax_year"], source_url=link, basis="ein-filing")
    return {"filings": len(filings), "orgs_with_filings": len(orgs)}


def load_profiles(builder: Builder, evidence_dir: Path) -> dict:
    path = evidence_dir / "profiles.json"
    if not path.exists():
        return {"profiles": 0}
    profiles = json.loads(path.read_text(encoding="utf-8")).get("profiles", [])
    placeholders = {"MULTIPLE RECIPIENTS", "REDACTED DUE TO PII"}
    city_hall = builder.org("City of Paragould", "agency", "Captured city directory", scope=1)
    council = builder.org("Paragould City Council", "agency", "Captured city council page", scope=1)
    count = 0
    for profile in profiles:
        name, category = profile.get("name", ""), profile.get("category", "")
        if not name or name.upper() in placeholders:
            continue
        source = (profile.get("sources") or ["Signal Ledger profile"])[0]
        attrs = {"metrics": profile.get("metrics"), "identifiers": profile.get("identifiers"), "anomalies": profile.get("anomalies"),
                 "pinned_by_investigator": profile.get("user_searched") or None, "notes": profile.get("notes") or None}
        if category in {"official", "person"} or (category == "person-or-entity" and not looks_like_org(name)):
            entity_id = builder.person(name, source, attrs=attrs, scope=1)
            if entity_id is None:
                continue
            roles = profile.get("roles") or []
            depts = profile.get("departments") or []
            if "City Council" in depts:
                builder.role(entity_id, council, "council", "Captured city council page", title=roles[0] if roles else "Council member", source_url=source, basis="public-record")
            elif roles and "Document Metadata Author" not in roles[0]:
                builder.role(entity_id, city_hall, "public-office", "Captured city directory", title=roles[0], detail=", ".join(depts), source_url=source, basis="public-record")
            for entry in (profile.get("metrics") or {}).get("bank_signatory", []) or []:
                bank_name = entry.split("(")[0].strip()
                bank_id = builder.org(bank_name, "bank", "Council minutes", scope=1)
                builder.role(entity_id, bank_id, "authorized-signer", "Council minutes", title="Authorized signer on a municipal certificate of deposit",
                             detail=entry, source_url=source, basis="public-record")
        else:
            kind = {"nonprofit": "nonprofit", "bank": "bank", "federal-recipient": "business", "business": "business", "agency": "agency"}.get(category, "business")
            builder.org(name, kind, source, ein=(profile.get("identifiers") or {}).get("ein", ""), address=(profile.get("addresses") or [""])[0].split(",")[0],
                        scope=1, attrs=attrs)
        count += 1
    return {"profiles": count}


def load_places(builder: Builder, evidence_dir: Path) -> dict:
    path = evidence_dir / "places.json"
    if not path.exists():
        return {"properties": 0}
    properties = 0
    for place in json.loads(path.read_text(encoding="utf-8")):
        if place.get("kind") != "property":
            continue
        address, source = place.get("address") or place.get("name", ""), place.get("source") or "Mapped place"
        key = addr_key(address, "Paragould") or addr_key(address)
        if not key:
            continue
        prop = builder.org(address, "property", source, address=address, scope=1, attrs={"note": place.get("note"), "parcel_id": place.get("parcel_id") or None})
        builder.db.execute("UPDATE entity SET grp='property' WHERE id=?", (prop,))
        properties += 1
        for field, kind in (("owner", "owner-of-record"), ("agent", "registered-agent"), ("officer", "officer"), ("lender", "lender")):
            value = (place.get(field) or "").strip()
            if value and not value.startswith("Owner not extracted"):
                builder.role(builder.entity_for(value, source, scope=1), prop, kind, source, detail=place.get("note", ""), source_url=source, basis="public-record")
    return {"properties": properties}


def _name_pattern(name: str, is_person: bool) -> re.Pattern | None:
    if is_person:
        key = person_key(name)
        if not key:
            return None
        first, last = key.split()
        return re.compile(rf"\b{re.escape(first)}\s+(?:[a-z]\.?\s+)?{re.escape(last)}\b", re.IGNORECASE)
    cleaned = " ".join(name.split())
    return re.compile(rf"\b{re.escape(cleaned)}\b", re.IGNORECASE) if len(cleaned) >= 6 else None


def load_documents(builder: Builder, evidence_dir: Path) -> dict:
    database = evidence_dir / "search.sqlite"
    if not database.exists():
        return {"documents": 0}
    source = sqlite3.connect(database)
    try:
        rows = source.execute("SELECT url, title, content, content_type, sha256, captured_at FROM documents").fetchall()
    except sqlite3.Error:
        return {"documents": 0}
    finally:
        source.close()
    classes = doc_class.classify_captures(
        [{"url": r[0], "content_type": r[3], "sha256": r[4], "captured_at": r[5]} for r in rows], {r[4]: len(r[2] or "") for r in rows})
    from urllib.parse import urlparse
    docs = []
    for url, title, content, content_type, sha, captured in rows:
        kind = classes.get(sha, "reference")
        cursor = builder.db.execute("INSERT INTO doc(sha256,url,host,title,doc_class,content_type,chars,captured_at) VALUES (?,?,?,?,?,?,?,?)",
                                    (sha, url, urlparse(url).netloc, title, kind, content_type, len(content or ""), captured))
        if kind in {"evidence", "reference"}:
            builder.db.execute("INSERT INTO doc_fts(title, content, doc_id) VALUES (?,?,?)", (title, content or "", cursor.lastrowid))
        if kind == "evidence":
            docs.append((cursor.lastrowid, content or ""))
    eligible = builder.db.execute(
        "SELECT id, name, grp, kind FROM entity WHERE scope=1 AND grp IN ('person','org') AND kind NOT IN ('agency')").fetchall()
    mentions = 0
    for entity_id, name, grp, kind in eligible:
        pattern = _name_pattern(name, grp == "person")
        if not pattern:
            continue
        needle = (person_key(name) or name).split()[-1].lower() if grp == "person" else name.lower()[:12]
        found = 0
        for doc_id, text in docs:
            if needle not in text.lower():
                continue
            match = pattern.search(text)
            if match:
                excerpt = " ".join(text[max(0, match.start() - 110):match.end() + 110].split())
                builder.db.execute("INSERT INTO mention VALUES (?,?,?)", (entity_id, doc_id, excerpt))
                mentions += 1
                found += 1
                if found >= 12:
                    break
    counts = defaultdict(int)
    for kind in classes.values():
        counts[kind] += 1
    return {"documents": len(rows), "by_class": dict(counts), "mentions": mentions}


def load_flags(builder: Builder, evidence_dir: Path) -> dict:
    from discrepancy_engine import load_flags as read_flags
    flags = [f for f in read_flags(evidence_dir / "discrepancy-flags.json") if f.get("status", "open") == "open"]
    eligible = [(i, n, g) for i, n, g in builder.db.execute("SELECT id, name, grp FROM entity WHERE scope=1 AND grp IN ('person','org') AND kind NOT IN ('agency')")]
    patterns = [(i, _name_pattern(n, g == "person")) for i, n, g in eligible]
    for flag in flags:
        passages = " ".join(str(f.get("passage", "")) for f in flag.get("facts", []))
        text = f"{flag.get('message', '')} {(flag.get('link') or {}).get('detail', '')} {passages}"
        url = ((flag.get("facts") or [{}])[0].get("source") or {}).get("ref", "")
        builder.db.execute("INSERT OR REPLACE INTO flag VALUES (?,?,?,?,?,?)", (flag.get("id"), flag.get("kind"), flag.get("tier"), flag.get("message"), flag.get("next_action", ""), url))
        for entity_id, pattern in patterns:
            if pattern and pattern.search(text):
                builder.db.execute("INSERT INTO flag_entity VALUES (?,?)", (flag.get("id"), entity_id))
    return {"flags": len(flags)}


# ------------------------------------------------------------------ build / connect

def build(evidence_dir: Path | str = "evidence", database: Path | str | None = None) -> dict:
    evidence_dir = Path(evidence_dir)
    target = Path(database) if database else evidence_dir / "ledger.sqlite"
    temporary = target.with_suffix(".building")
    temporary.unlink(missing_ok=True)
    connection = sqlite3.connect(temporary)
    try:
        connection.executescript(SCHEMA)
        builder = Builder(connection, load_scope(evidence_dir))
        manifest = _read_manifest(evidence_dir)
        summary = {"bmf": load_bmf(builder, evidence_dir, manifest), "fdic": load_fdic(builder, evidence_dir, manifest),
                   "form_990": load_990(builder, evidence_dir, manifest), "profiles": load_profiles(builder, evidence_dir),
                   "places": load_places(builder, evidence_dir)}
        summary["documents"] = load_documents(builder, evidence_dir)
        summary["flags"] = load_flags(builder, evidence_dir)
        connection.execute("INSERT INTO entity_fts(name, norm, entity_id) SELECT name, norm, id FROM entity")
        for key, value in (("built_at", datetime.now(timezone.utc).isoformat()), ("summary", json.dumps(summary))):
            connection.execute("INSERT INTO meta VALUES (?,?)", (key, value))
        summary["entities"] = connection.execute("SELECT COUNT(*) FROM entity").fetchone()[0]
        summary["roles"] = connection.execute("SELECT COUNT(*) FROM role").fetchone()[0]
        connection.commit()
    finally:
        connection.close()
    temporary.replace(target)
    return summary


def connect(evidence_dir: Path | str = "evidence", rebuild_if_missing: bool = True) -> sqlite3.Connection:
    path = Path(evidence_dir) / "ledger.sqlite"
    if not path.exists() and rebuild_if_missing:
        build(evidence_dir)
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


# ------------------------------------------------------------------ queries

def _tokens(query: str) -> list[str]:
    return [t for t in norm_name(query).split() if t]


def search_page(
    connection: sqlite3.Connection,
    query: str,
    kinds: list[str] | None = None,
    scope_only: bool = False,
    limit: int = 30,
    offset: int = 0,
) -> dict:
    tokens = _tokens(query)
    if not tokens:
        return {"results": [], "total": 0, "limit": limit, "offset": offset, "has_more": False}
    match = " ".join(f'"{t}"*' for t in tokens)
    fts_ids = [r[0] for r in connection.execute("SELECT entity_id FROM entity_fts WHERE entity_fts MATCH ? LIMIT 500", (match,))]
    wanted = " ".join(tokens)
    try:
        alias_ids = [r[0] for r in connection.execute("SELECT DISTINCT entity_id FROM entity_alias WHERE alias_norm LIKE ? LIMIT 200", (f"%{wanted}%",))]
    except sqlite3.Error:
        alias_ids = []
    ids = list(dict.fromkeys(fts_ids + alias_ids))
    if not ids:
        return {"results": [], "total": 0, "limit": limit, "offset": offset, "has_more": False}
    marks = ",".join("?" * len(ids))
    where, params = [f"e.id IN ({marks})"], list(ids)
    if kinds:
        where.append(f"e.kind IN ({','.join('?' * len(kinds))})")
        params += kinds
    if scope_only:
        where.append("e.scope=1")
    rows = connection.execute(
        f"SELECT e.id, e.kind, e.name, e.norm, e.ein, e.address, e.city, e.scope, "
        f"(SELECT COUNT(*) FROM role r WHERE r.member_id=e.id OR r.org_id=e.id) AS roles, "
        f"(SELECT COUNT(*) FROM mention m WHERE m.entity_id=e.id) AS mentions, "
        f"(SELECT COUNT(*) FROM flag_entity f WHERE f.entity_id=e.id) AS flags "
        f"FROM entity e WHERE {' AND '.join(where)}", params).fetchall()

    def rank(row):
        norm = row["norm"]
        exact = 0 if norm == wanted else (1 if norm.startswith(wanted) else 2)
        return (exact, -row["scope"], -(row["roles"] + row["mentions"]), row["name"])

    ordered = [dict(r) for r in sorted(rows, key=rank)]
    total = len(ordered)
    safe_offset = max(0, int(offset))
    safe_limit = max(1, min(int(limit), 200))
    sliced = ordered[safe_offset:safe_offset + safe_limit]
    return {
        "results": sliced,
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
        "has_more": (safe_offset + safe_limit) < total,
    }


def search(connection: sqlite3.Connection, query: str, kinds: list[str] | None = None, scope_only: bool = False, limit: int = 30, offset: int = 0) -> list[dict]:
    return search_page(connection, query, kinds=kinds, scope_only=scope_only, limit=limit, offset=offset)["results"]


def entity_detail(connection: sqlite3.Connection, entity_id: int) -> dict | None:
    row = connection.execute("SELECT * FROM entity WHERE id=?", (entity_id,)).fetchone()
    if not row:
        return None
    entity = dict(row)
    entity["sources"], entity["attrs"] = json.loads(entity["sources"]), json.loads(entity["attrs"])

    def roles(sql: str) -> list[dict]:
        return [dict(r) for r in connection.execute(sql, (entity_id,))]
    affiliations = roles("SELECT r.kind, r.title, r.year, r.comp, r.amount, r.detail, r.source, r.source_url, r.basis, o.id AS other_id, o.name AS other_name, o.kind AS other_kind "
                         "FROM role r JOIN entity o ON o.id=r.org_id WHERE r.member_id=? ORDER BY r.year DESC, o.name")
    members = roles("SELECT r.kind, r.title, r.year, r.comp, r.amount, r.detail, r.source, r.source_url, r.basis, m.id AS other_id, m.name AS other_name, m.kind AS other_kind "
                    "FROM role r JOIN entity m ON m.id=r.member_id WHERE r.org_id=? ORDER BY r.year DESC, m.name")
    buddies = [dict(r) for r in connection.execute(
        "SELECT p.id AS buddy_id, p.name AS buddy_name, p.kind AS buddy_kind, o.id AS org_id, o.name AS org_name, o.kind AS org_kind, GROUP_CONCAT(DISTINCT r2.kind) AS their_roles "
        "FROM role r1 JOIN role r2 ON r1.org_id=r2.org_id AND r2.member_id<>r1.member_id JOIN entity p ON p.id=r2.member_id JOIN entity o ON o.id=r1.org_id "
        "WHERE r1.member_id=? GROUP BY p.id, o.id ORDER BY o.kind='agency', p.name", (entity_id,))]
    grouped: dict[int, dict] = {}
    for b in buddies:
        item = grouped.setdefault(b["buddy_id"], {"id": b["buddy_id"], "name": b["buddy_name"], "kind": b["buddy_kind"], "shared": []})
        item["shared"].append({"org_id": b["org_id"], "org": b["org_name"], "org_kind": b["org_kind"], "their_roles": b["their_roles"]})
    buddy_list = sorted(grouped.values(), key=lambda b: (-sum(s["org_kind"] != "agency" for s in b["shared"]), -len(b["shared"]), b["name"]))
    neighbors = [dict(r) for r in connection.execute(
        "SELECT o.id, o.name, o.kind, COUNT(DISTINCT r2.member_id) AS shared_people, GROUP_CONCAT(DISTINCT p.name) AS people "
        "FROM role r1 JOIN role r2 ON r1.member_id=r2.member_id AND r2.org_id<>r1.org_id JOIN entity o ON o.id=r2.org_id JOIN entity p ON p.id=r1.member_id "
        "WHERE r1.org_id=? GROUP BY o.id ORDER BY shared_people DESC LIMIT 25", (entity_id,))]
    shared_addresses = []
    for r in connection.execute("SELECT DISTINCT addr_key, raw FROM address WHERE entity_id=?", (entity_id,)).fetchall():
        others = connection.execute("SELECT DISTINCT e.id, e.name, e.kind FROM address a JOIN entity e ON e.id=a.entity_id WHERE a.addr_key=? AND e.id<>? ORDER BY e.name", (r["addr_key"], entity_id)).fetchall()
        if others:
            shared_addresses.append({"address": r["raw"], "generic": len(others) >= GENERIC_ADDRESS_LIMIT, "count": len(others),
                                     "entities": [dict(o) for o in others[:GENERIC_ADDRESS_LIMIT]]})
    mentions = [dict(r) for r in connection.execute("SELECT d.url, d.title, d.captured_at, m.excerpt FROM mention m JOIN doc d ON d.id=m.doc_id WHERE m.entity_id=? ORDER BY d.captured_at DESC", (entity_id,))]
    flags = [dict(r) for r in connection.execute("SELECT f.id, f.kind, f.message, f.next_action, f.source_url FROM flag_entity fe JOIN flag f ON f.id=fe.flag_id WHERE fe.entity_id=?", (entity_id,))]
    aliases = []
    try:
        aliases = [dict(r) for r in connection.execute(
            "SELECT alias_raw, alias_norm, resolution_method, lineage_tier, confidence, source FROM entity_alias WHERE entity_id=? ORDER BY confidence DESC, alias_raw",
            (entity_id,),
        )]
    except sqlite3.Error:
        aliases = []
    tiers_present = sorted({a["lineage_tier"] for a in aliases}, key=lambda t: -LINEAGE_RANK.get(t, (0, 0.0))[0])
    if not tiers_present:
        inferred_tiers = [classify_lineage(src)[0] for src in entity["sources"]] or ["pdf-text-layer"]
        tiers_present = sorted(set(inferred_tiers), key=lambda t: -LINEAGE_RANK.get(t, (0, 0.0))[0])
    primary_tier = tiers_present[0]
    confidence = max((a["confidence"] for a in aliases), default=LINEAGE_RANK.get(primary_tier, (2, 0.85))[1])
    provenance_lineage = {
        "canonical_key": entity["key"],
        "primary_tier": primary_tier,
        "confidence": confidence,
        "tiers": tiers_present,
        "is_deterministic": primary_tier == "deterministic-registry",
        "alias_count": len({a["alias_raw"] for a in aliases}) or 1,
    }
    from person_entity_search import hierarchy_links
    return {"entity": entity, "aliases": aliases, "provenance_lineage": provenance_lineage,
            "affiliations": affiliations, "members": members, "buddies": buddy_list, "related_organizations": neighbors,
            "shared_addresses": shared_addresses, "mentions": mentions, "flags": flags, "lookups": hierarchy_links(entity["name"]),
            "coverage_note": COVERAGE_NOTES.get(entity["kind"], COVERAGE_NOTES["person"] if entity["grp"] == "person" else COVERAGE_NOTES["business"]),
            "identity_note": IDENTITY_NOTE if entity["grp"] == "person" else ""}


def stats(connection: sqlite3.Connection) -> dict:
    count = lambda sql: connection.execute(sql).fetchone()[0]
    summary = json.loads(connection.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0])
    return {
        "built_at": connection.execute("SELECT value FROM meta WHERE key='built_at'").fetchone()[0],
        "entities_by_kind": {r[0]: r[1] for r in connection.execute("SELECT kind, COUNT(*) FROM entity GROUP BY kind ORDER BY 2 DESC")},
        "roles_by_kind": {r[0]: r[1] for r in connection.execute("SELECT kind, COUNT(*) FROM role GROUP BY kind ORDER BY 2 DESC")},
        "documents_by_class": {r[0]: r[1] for r in connection.execute("SELECT doc_class, COUNT(*) FROM doc GROUP BY doc_class ORDER BY 2 DESC")},
        "shared_addresses": count("SELECT COUNT(*) FROM v_shared_address"),
        "coverage": {
            "registry_orgs": summary["bmf"].get("rows", 0), "local_orgs": summary["bmf"].get("scope_orgs", 0), "local_churches": summary["bmf"].get("scope_churches", 0),
            "banks_in_county": summary["fdic"].get("banks", 0), "form_990_filings_read": summary["form_990"].get("filings", 0),
            "local_orgs_with_officer_data": count("SELECT COUNT(DISTINCT r.org_id) FROM role r JOIN entity o ON o.id=r.org_id WHERE o.scope=1 AND r.kind='officer-director'"),
        },
        "still_manual": [
            "Arkansas Secretary of State business search (officers, registered agents): blocks automated tools; search by hand and save the page with Add your own record.",
            "Arkansas CourtConnect (case parties): informational and gated; search by exact name and save the result.",
            "Transparency.Arkansas.gov (state vendor payments): use its CSV export button and upload the file.",
            "County assessor and circuit clerk land records: search by hand and save the page.",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
