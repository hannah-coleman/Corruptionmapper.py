"""Synthesize active cross-tier investigation threads, interactive network graphs, and targeted FOIA drafts.

Draws strictly from already-collected public records, extracted profiles, open discrepancy flags,
and open-data JSON captures under ``evidence/``. Every node, edge, thread summary, and FOIA draft
cites its underlying source record using neutral, non-accusatory language.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

from discrepancy_engine import load_flags
import person_entity_search as pes
import property_map
from request_queue import add_request, list_requests

LAW = "Arkansas Freedom of Information Act, Ark. Code Ann. § 25-19-101 et seq."
FOOTER = (
    "Please provide electronic copies where available. If any part is withheld, please identify "
    "the statutory exemption relied on and release the remainder. Please notify me in advance if "
    "copying costs will exceed $25."
)
OWNER_PASSAGE_RE = re.compile(
    r"property is located at\s+([A-Za-z0-9 .,#&-]{4,80}?)\s+and is owned by\s+([A-Za-z0-9 .,&'()-]{3,90}?)(?:\.|Item|Motion|A Resolution|$)",
    re.I,
)
TRANSFER_RE = re.compile(
    r"transfer\s+(\$[\d,]+(?:\.\d{2})?)\s+from\s+(?:the\s+)?([^.]{3,60}?)\s+to\s+(?:the\s+)?([^.]{3,60}?)(?:\.|for\s+([^.]{3,120}))",
    re.I,
)
CD_DEPOSIT_RE = re.compile(
    r"(\$[\d,]+(?:\.\d+)?\s*(?:million)?\s*CD)\b[\s\S]{0,240}?(RiverBank|First National Bank|Regions Bank|Simmons Bank|Centennial Bank|Southern Bank)[^.]{0,180}",
    re.I,
)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _load_sql_docs(evidence_dir: Path) -> list[dict]:
    db_path = evidence_dir / "search.sqlite"
    if not db_path.exists():
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT url, title, content FROM documents").fetchall()]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _extract_condemned_properties(open_flags: list[dict], docs: list[dict]) -> list[dict]:
    """Extract property addresses and owners of record from agenda-only discrepancy flags and agendas."""
    found: dict[str, dict] = {}
    addr_re = re.compile(r"property at\s+(.+?)\s+that the minutes never mention", re.I)

    # First index all agenda passages stating address -> owner
    owner_by_addr: dict[str, str] = {}
    for doc in docs:
        content = doc.get("content") or ""
        for m in OWNER_PASSAGE_RE.finditer(content):
            addr = _norm_ws(m.group(1)).rstrip(".")
            owner = _norm_ws(m.group(2)).rstrip(".,;")
            owner_by_addr[pes._norm(addr)] = owner

    for flag in open_flags:
        if flag.get("kind") != "agenda-only":
            continue
        detail = _norm_ws((flag.get("link") or {}).get("detail", ""))
        meeting_date = detail[:10]
        # Extract each property from the flag's underlying facts (supports both single and consolidated multi-property flags)
        matched_any = False
        for fact in flag.get("facts", []):
            passage = _norm_ws(fact.get("passage", ""))
            src_url = _norm_ws((fact.get("source") or {}).get("ref", ""))
            for om in OWNER_PASSAGE_RE.finditer(passage):
                matched_any = True
                address = _norm_ws(om.group(1)).rstrip(".")
                owner = _norm_ws(om.group(2)).rstrip(".,;")
                owner_by_addr[pes._norm(address)] = owner
                key = pes._norm(address)
                item = found.setdefault(key, {
                    "address": address,
                    "owner": owner,
                    "dates": set(),
                    "source": src_url or "council agenda",
                    "passage": passage,
                })
                if owner and not item["owner"]:
                    item["owner"] = owner
                if meeting_date:
                    item["dates"].add(meeting_date)
        if matched_any:
            continue
        msg = str(flag.get("message", ""))
        m = addr_re.search(msg)
        if not m:
            continue
        address = _norm_ws(m.group(1)).rstrip(".")
        detail = _norm_ws((flag.get("link") or {}).get("detail", ""))
        meeting_date = detail[:10]
        passage = ""
        src_url = ""
        for fact in flag.get("facts", []):
            passage = _norm_ws(fact.get("passage", ""))
            src_url = _norm_ws((fact.get("source") or {}).get("ref", ""))
            om = OWNER_PASSAGE_RE.search(passage)
            if om:
                owner_by_addr[pes._norm(om.group(1))] = _norm_ws(om.group(2)).rstrip(".,;")
            if src_url:
                break

        owner = owner_by_addr.get(pes._norm(address), "")
        key = pes._norm(address)
        item = found.setdefault(key, {
            "address": address,
            "owner": owner,
            "dates": set(),
            "source": src_url or "council agenda",
            "passage": passage,
        })
        if owner and not item["owner"]:
            item["owner"] = owner
        if meeting_date:
            item["dates"].add(meeting_date)

    return [
        {
            "address": v["address"],
            "owner": v["owner"] or "Owner not extracted (inspect agenda PDF)",
            "dates": sorted(v["dates"]),
            "source": v["source"],
            "passage": v["passage"],
        }
        for v in found.values()
    ]


def _sync_properties_to_places(evidence_dir: Path, properties: list[dict]) -> int:
    places_path = evidence_dir / "places.json"
    existing = property_map.load_places(places_path)
    seen = {(pes._norm(p.get("name", "")), pes._norm(p.get("source", ""))) for p in existing}
    added = 0
    for prop in properties:
        source = prop.get("source") or "council agenda"
        key = (pes._norm(prop["address"]), pes._norm(source))
        if key in seen:
            continue
        seen.add(key)
        existing.append({
            "id": str(uuid4()),
            "name": prop["address"],
            "kind": "property",
            "tier": "local",
            "address": prop["address"],
            "parcel_id": "",
            "owner": prop["owner"] if not prop["owner"].startswith("Owner not extracted") else "",
            "agent": "",
            "officer": "",
            "lender": "",
            "entity_id": "",
            "grant_or_contract_id": "",
            "mailing_address": "",
            "note": f"Condemnation / lien item listed on agenda ({', '.join(prop['dates'])}) with no corresponding action in collected minutes.",
            "source": source,
            "source_date": (prop["dates"] or [""])[0],
            "lat": None,
            "lon": None,
        })
        added += 1
    if added:
        places_path.parent.mkdir(parents=True, exist_ok=True)
        places_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return added


def _foia_text(description: str) -> str:
    return f"Under the {LAW}, I request copies of the following public records: {description} {FOOTER}"


def build_threads_and_graph(evidence_dir: Path | str = "evidence") -> dict:
    """Build active investigation threads, FOIA drafts, and interactive network graph data."""
    base = Path(evidence_dir)
    profile_data = pes.load_or_build_profiles(base)
    profiles = profile_data.get("profiles", [])
    anomalies = profile_data.get("anomalies", [])
    open_flags = [f for f in load_flags(base / "discrepancy-flags.json") if f.get("status", "open") == "open"]
    docs = _load_sql_docs(base)

    condemned = _extract_condemned_properties(open_flags, docs)
    synced_props = _sync_properties_to_places(base, condemned)

    # Scan minutes for inter-fund transfers & CD details
    transfers: list[dict] = []
    cd_records: list[dict] = []
    for doc in docs:
        url = doc.get("url", "")
        text = doc.get("content") or ""
        if "minutes" not in url.lower():
            continue
        for tm in TRANSFER_RE.finditer(text):
            transfers.append({
                "amount": _norm_ws(tm.group(1)),
                "from_fund": _norm_ws(tm.group(2)),
                "to_fund": _norm_ws(tm.group(3)),
                "passage": _norm_ws(text[max(0, tm.start() - 60):min(len(text), tm.end() + 140)]),
                "source": url,
            })
        for cm in CD_DEPOSIT_RE.finditer(text):
            cd_records.append({
                "amount": _norm_ws(cm.group(1)),
                "bank": _norm_ws(cm.group(2)),
                "passage": _norm_ws(text[max(0, cm.start() - 80):min(len(text), cm.end() + 180)]),
                "source": url,
            })

    by_id = {p["id"]: p for p in profiles}
    shared_clusters = [a for a in anomalies if a.get("kind") == "shared-address-cluster"]
    role_overlaps = [a for a in anomalies if a.get("kind") == "public-private-role-overlap"]
    dual_roles = [a for a in anomalies if a.get("kind") == "directory-dual-role"]
    author_links = [a for a in anomalies if a.get("kind") == "pdf-author-crossref"]
    missing_minutes = sorted({
        str((f.get("link") or {}).get("detail", ""))[:10]
        for f in open_flags if f.get("kind") == "no-minutes"
    })
    vote_tallies = [f for f in open_flags if f.get("kind") == "vote-tally"]
    meta_flags = [f for f in open_flags if str(f.get("kind", "")).startswith("metadata-")]

    # Federal recipients mentioning economic development or housing/city
    fed_edc = [
        p for p in profiles
        if p.get("category") == "federal-recipient" and ("economic" in p["name"].lower() or "paragould" in p["name"].lower() or "housing" in p["name"].lower())
    ]

    threads: list[dict] = []

    # Thread 1: EDC / Chamber / PO Box 124 / Inter-fund transfer / Federal grants
    t1_entities = []
    for cl in shared_clusters:
        t1_entities.extend(cl.get("names", []))
    for ro in role_overlaps:
        if ro.get("name"):
            t1_entities.append(ro["name"])
    for p in fed_edc:
        if p["name"] not in t1_entities:
            t1_entities.append(p["name"])
    t1_evidence = [
        {"label": a.get("kind"), "passage": a.get("message"), "source": a.get("source", "")}
        for a in [*shared_clusters, *role_overlaps]
    ] + [
        {"label": "minutes-transfer", "passage": tr["passage"], "source": tr["source"]}
        for tr in transfers[:4]
    ]
    t1_summary = (
        f"Connects {len(shared_clusters)} shared IRS Form 990 mailing cluster(s), "
        f"{len(role_overlaps)} municipal-chamber directory overlap(s), "
        f"{len(transfers)} recorded municipal fund transfer(s), and federal award recipients."
    )
    t1_foia = [{
        "agency": "City Treasurer / Finance Department, City of Paragould",
        "law": LAW,
        "basis": "Thread 1: Economic Development Fund transfers, Chamber/EDC service agreements, and IRS 990 shared-address entities.",
        "description": (
            "All contracts, memoranda of understanding, invoices, check/ACH registers, and fund-transfer "
            "journal entries between the City of Paragould (including the Economic Development Fund and General Fund) "
            "and the Economic Development Corporation of Paragould or Paragould Regional Chamber of Commerce "
            "for the period identified by the researcher."
        ),
    }]
    t1_foia[0]["request_text"] = _foia_text(t1_foia[0]["description"])
    threads.append({
        "id": "thread-edc-overlap",
        "title": "Municipal / Chamber / Nonprofit Overlap & Inter-Fund Transfers",
        "tier_scope": "Local -> Federal",
        "severity": "high",
        "summary": t1_summary,
        "entities": list(dict.fromkeys(t1_entities))[:12],
        "evidence": t1_evidence,
        "innocent_explanations": [
            "Cities routinely contract with a regional Chamber or non-profit EDC for industrial recruitment and staff co-location, and may reimburse General Fund advances from dedicated sales-tax funds."
        ],
        "next_action": "Compare written Chamber/EDC agreements and Form 990 Part VII compensation schedules against municipal fund transfers.",
        "foia_drafts": t1_foia,
    })

    # Thread 2: Vanished Condemnation & Lien Agenda Items
    t2_entities = [f"{p['address']} ({p['owner']})" for p in condemned]
    t2_evidence = [
        {"label": f"agenda-only ({', '.join(p['dates'])})", "passage": p["passage"] or p["address"], "source": p["source"]}
        for p in condemned[:12]
    ]
    t2_foia = []
    if condemned:
        listing = "; ".join(f"{p['address']} (owner noted: {p['owner']}; agenda {', '.join(p['dates'])})" for p in condemned[:15])
        desc = (
            f"All resolutions, condemnation orders, inspection notices, hearing logs, postponement/withdrawal notes, "
            f"and lien releases concerning these properties on collected City Council agendas; "
            f"confirm the relevant dates and disposition: {listing}."
        )
        t2_foia.append({
            "agency": "City Clerk & Code Enforcement, City of Paragould",
            "law": LAW,
            "basis": "Thread 2: Agenda condemnation/lien properties absent from collected council minutes.",
            "description": desc,
            "request_text": _foia_text(desc),
        })
    threads.append({
        "id": "thread-condemnation-agendas",
        "title": f"Agenda items requiring disposition review ({len(condemned)} parcels)",
        "tier_scope": "Local -> County",
        "severity": "high",
        "summary": f"{len(condemned)} property condemnation or lien item(s) appeared on collected Council agendas without a matching resolution or recorded disposition in collected minutes.",
        "entities": t2_entities[:15],
        "evidence": t2_evidence,
        "innocent_explanations": [
            "Code enforcement condemnation items are frequently removed prior to vote if the owner repairs the structure, sells the parcel, or requests a continuance between agenda publication and the meeting."
        ],
        "next_action": "Cross-check each owner (e.g., corporate LLCs or repeat owners) in Arkansas Secretary of State filings and County property records, and inspect clerk disposition logs.",
        "foia_drafts": t2_foia,
    })

    # Thread 3: Public Depository & Bank CD Signatories
    bank_profs = [p for p in profiles if p.get("category") == "bank"]
    t3_entities = [p["name"] for p in bank_profs]
    for bp in bank_profs:
        for co in bp.get("co_occurrences", []):
            if co.get("name") and co["name"] not in t3_entities:
                t3_entities.append(co["name"])
    t3_evidence = [{"label": "depository-cd", "passage": c["passage"], "source": c["source"]} for c in cd_records[:4]]
    t3_foia = [{
        "agency": "City Treasurer & City Clerk, City of Paragould",
        "law": LAW,
        "basis": "Thread 3: Public depository rate quotes, CD signature cards, and Depository Board authorization dates.",
        "description": (
            "Competitive rate quotes, signature cards, CD certificates or agreements, and ordinances or "
            "Depository Board minutes governing municipal Certificates of Deposit for the period identified by the researcher."
        ),
    }]
    t3_foia[0]["request_text"] = _foia_text(t3_foia[0]["description"])
    threads.append({
        "id": "thread-depository-cd",
        "title": "Public Depository, Bank CD Placements & Authorized Signers",
        "tier_scope": "Local -> State",
        "severity": "medium",
        "summary": f"Reviews {len(bank_profs)} bank profile(s) and possible CD references in collected records; roles and signatories require verification.",
        "entities": t3_entities,
        "evidence": t3_evidence,
        "innocent_explanations": [
            "Municipalities routinely transfer maturing CDs to local institutions offering higher APY quotes and codify existing informal depository boards by formal ordinance upon Municipal League guidance."
        ],
        "next_action": "Review competitive APY rate sheets from competing local banks and confirm collateralization/pledged securities on deposits exceeding FDIC limits.",
        "foia_drafts": t3_foia,
    })

    # Thread 4: Command Roster, Missing Minutes & Metadata Trail
    t4_entities = []
    for d in dual_roles:
        t4_entities.extend(d.get("names", []))
    for al in author_links:
        if al.get("name"):
            t4_entities.append(al["name"])
    t4_evidence = (
        [{"label": a.get("kind"), "passage": a.get("message"), "source": a.get("source", "")} for a in [*dual_roles, *author_links]]
        + [{"label": f.get("kind"), "passage": f.get("message"), "source": (f.get("facts") or [{}])[0].get("source", {}).get("ref", "")} for f in vote_tallies[:4]]
        + [{"label": f.get("kind"), "passage": f.get("message"), "source": (f.get("facts") or [{}])[0].get("source", {}).get("ref", "")} for f in meta_flags[:4]]
    )
    t4_foia = [
        {
            "agency": "Human Resources & Police Department, City of Paragould",
            "law": LAW,
            "basis": "Thread 4: Effective appointment/separation dates where two individuals hold the same executive title in captured directories.",
            "description": (
                "Personnel appointment dates, oaths of office, and separation or title-change effective dates "
                "clarifying the respective Chief of Police tenures for any individual listed as Chief of Police on the "
                "City of Paragould or Paragould Police Department staff directories during the period identified by the researcher."
            ),
        },
        {
            "agency": "Greene County Clerk & Quorum Court, Greene County Arkansas",
            "law": LAW,
            "basis": "Next-tier county cross-reference: Quorum Court minutes, county grant/bid ledgers, and state legislative audit responses.",
            "description": (
                "Greene County Quorum Court meeting agendas and approved minutes, county depository agreements, "
                "procurement bid tabulations, and responses to Arkansas Legislative Audit findings for the period identified by the researcher."
            ),
        },
    ]
    for d in t4_foia:
        d["request_text"] = _foia_text(d["description"])
    threads.append({
        "id": "thread-roster-custody",
        "title": f"Command Roster, Missing Minutes ({len(missing_minutes)}) & Document Metadata Trail",
        "tier_scope": "Local -> County -> State",
        "severity": "high",
        "summary": (
            f"Combines {len(dual_roles)} dual-title directory listing(s), {len(missing_minutes)} collected agenda(s) missing minutes, "
            f"{len(vote_tallies)} roll-call vs. announced vote mismatch(es), and {len(meta_flags)} PDF metadata revision flag(s)."
        ),
        "entities": list(dict.fromkeys(t4_entities)),
        "evidence": t4_evidence,
        "innocent_explanations": [
            "Directory updates often lag personnel transitions, minutes for special meetings may not be posted online, and Clerk software exports can re-stamp PDF ModDates during batch archiving."
        ],
        "next_action": "Obtain signed original minutes, meeting audio/video, and personnel effective-date records to verify chain of custody.",
        "foia_drafts": t4_foia,
    })

    # Build Interactive Follow-the-Money & Authority Graph (curated high-signal nodes + edges)
    nodes_map: dict[str, dict] = {}
    edges: list[dict] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_node(nid: str, label: str, group: str, tier: str = "local", metric: str = "") -> None:
        if nid not in nodes_map:
            nodes_map[nid] = {"id": nid, "label": label, "group": group, "tier": tier, "metric": metric}

    def add_edge(src: str, dst: str, relation: str, source: str = "") -> None:
        if src == dst or src not in nodes_map or dst not in nodes_map:
            return
        k = (src, dst, relation)
        if k not in seen_edges:
            seen_edges.add(k)
            edges.append({"source": src, "target": dst, "relation": relation, "evidence": source})

    # Add key executive officials & council members
    for p in profiles:
        if p.get("category") != "official":
            continue
        is_council = "City Council" in p.get("departments", [])
        roles_str = ", ".join(p.get("roles", []))
        is_key_exec = any(k in roles_str.lower() for k in ("mayor", "treasurer", "clerk", "attorney", "chief of police", "chamber", "accounting")) or bool(p.get("anomalies")) or bool(p.get("metrics", {}).get("bank_signatory"))
        if not (is_council or is_key_exec):
            continue
        m = p.get("metrics") or {}
        metric = (
            f"Present {m.get('meetings_present', 0)}, Motions {m.get('motions_made', 0)}, Seconds {m.get('motions_seconded', 0)}, Yes {m.get('votes_yes', 0)}"
            if is_council
            else (roles_str or "Official")
        )
        add_node(p["id"], p["name"], "council" if is_council else "official", p.get("tier", "local"), metric)

    # Co-occurrence does not establish a signatory relationship.
    for p in bank_profs:
        add_node(p["id"], p["name"], "bank", "local", "Bank profile")
        for co in p.get("co_occurrences", []):
            cid = co.get("id")
            if cid and cid in by_id:
                if cid not in nodes_map:
                    add_node(cid, by_id[cid]["name"], "official", "local", ", ".join(by_id[cid].get("roles", [])))
                add_edge(cid, p["id"], "co-mentioned; relationship unverified", co.get("source", ""))

    # Add Shared-Address Nonprofits + Cluster Hub
    for cl in shared_clusters:
        hub_id = f"cluster:{pes._norm(cl.get('address', 'shared')).replace(' ', '-')}"
        add_node(hub_id, cl.get("address", "Shared PO Box"), "nonprofit", "state", "Shared IRS Mailing Address")
        for member_name in cl.get("names", []):
            pid = pes._profile_id("nonprofit", member_name)
            p = by_id.get(pid)
            rev = p["metrics"].get("latest_revenue") if p else None
            metric = f"990 Rev ${rev:,.0f}" if isinstance(rev, (int, float)) else "IRS 990 Entity"
            add_node(pid, member_name, "nonprofit", "federal", metric)
            add_edge(pid, hub_id, "shares IRS address", cl.get("source", ""))

    # Add Dual Chief node bridge
    if dual_roles:
        hub_role = "role:police-chief-title"
        add_node(hub_role, "Title: Chief of Police (Directory)", "official", "local", "Dual-listed executive role")
        for d in dual_roles:
            for nm in d.get("names", []):
                pid = pes._profile_id("official", nm)
                if pid in nodes_map:
                    add_edge(pid, hub_role, "listed simultaneously as", d.get("source", ""))

    # Add Federal Recipients (top 8 by dollar amount) + awarding agency hub
    feds = sorted(
        [p for p in profiles if p.get("category") == "federal-recipient"],
        key=lambda p: p.get("metrics", {}).get("total_amount", 0),
        reverse=True,
    )[:8]
    for fp in feds:
        amt = fp.get("metrics", {}).get("total_amount")
        add_node(fp["id"], fp["name"], "federal", "federal",
                 f"${amt:,.0f} federal awards" if isinstance(amt, (int, float)) else "Award amount not recorded")

    # Add Condemned Properties + Owners (up to 10 distinct parcels)
    if condemned:
        hub_cond = "hub:condemnation-agendas"
        add_node(hub_cond, "Unrecorded Agenda Condemnations", "property", "local", f"{len(condemned)} agenda-only parcels")
        for prop in condemned[:10]:
            prop_id = f"prop:{pes._norm(prop['address']).replace(' ', '-')[:40]}"
            add_node(prop_id, prop["address"], "property", "local", f"Owner: {prop['owner']}")
            add_edge(prop_id, hub_cond, f"agenda {', '.join(prop['dates'])}", prop["source"])

    from lead_actions import is_paragould_case
    localized = is_paragould_case(base)
    return {
        "threads": threads if localized else [],
        "note": "" if localized else "Paragould-specific thread templates are unavailable until the case jurisdiction explicitly identifies Paragould, Arkansas.",
        "condemned_properties": condemned,
        "synced_places_added": synced_props,
        "graph": {
            "nodes": list(nodes_map.values()),
            "edges": edges,
        },
    }


def _sync_requests_sqlite(evidence_dir: Path, requests: list[dict]) -> None:
    db_path = evidence_dir / "signal-ledger.sqlite"
    if not db_path.exists():
        return
    con = sqlite3.connect(db_path)
    try:
        row = con.execute("SELECT id FROM cases ORDER BY id LIMIT 1").fetchone()
        if not row:
            return
        case_id = row[0]
        known_desc = {
            _norm_ws(r[0]) for r in con.execute("SELECT description FROM requests").fetchall()
        }
        for req in requests:
            desc = _norm_ws(req.get("description", ""))
            if not desc or desc in known_desc:
                continue
            known_desc.add(desc)
            con.execute(
                "INSERT OR IGNORE INTO requests (id, case_id, jurisdiction, custodian, description, status, submitted_at, deadline) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    req.get("id", str(uuid4())),
                    case_id,
                    req.get("law", "Arkansas FOIA"),
                    req.get("agency", ""),
                    desc,
                    req.get("status", "draft"),
                    req.get("sent_on"),
                    req.get("deadline"),
                ),
            )
        con.commit()
    except sqlite3.Error:
        pass
    finally:
        con.close()


def queue_thread_foia_requests(evidence_dir: Path | str = "evidence") -> dict:
    """Auto-generate and queue neutral Arkansas FOIA request drafts for all open leads & threads."""
    import lead_actions

    base = Path(evidence_dir)
    queue_path = base / "requests.json"
    if not lead_actions.is_paragould_case(base):
        return {"added": 0, "added_ids": [], "total_requests": len(list_requests(queue_path)),
                "note": "Paragould-specific request drafts were skipped: case jurisdiction is not explicitly Paragould, Arkansas."}
    lead_actions.run(base)

    bundle = build_threads_and_graph(base)
    known = {_norm_ws(r.get("description", "")) for r in list_requests(queue_path)}
    added_ids: list[str] = []

    for thread in bundle["threads"]:
        for draft in thread.get("foia_drafts", []):
            norm_desc = _norm_ws(draft.get("description", ""))
            if norm_desc and norm_desc not in known:
                known.add(norm_desc)
                saved = add_request(queue_path, draft)
                added_ids.append(saved["id"])

    all_requests = list_requests(queue_path)
    _sync_requests_sqlite(base, all_requests)
    return {"added": len(added_ids), "added_ids": added_ids, "total_requests": len(all_requests)}
