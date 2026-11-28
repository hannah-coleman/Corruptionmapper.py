#!/usr/bin/env python3
"""Plain-English 5W1H Breakdown & Q&A Assistant for Signal Ledger.

Translates technical public-records data (IRS Form 990 XMLs, BMF registries, municipal minutes,
PDF metadata crumbs, FDIC bank records, and cross-board overlaps) into everyday language:
- WHO is involved and what hats they wear
- WHAT the public records show
- WHEN and WHERE it was recorded
- WHY IT MATTERS (and innocent explanations to keep inquiries fair and lawful)
- HOW TO VERIFY & SPECIFIC QUESTIONS TO ASK (at council meetings, to clerks, or via FOIA)
- Plain-English troubleshooting for common issues like HTTP 403 Forbidden blocks.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import accountability_tracker
import investigation_threads
import ledger_db
import person_entity_search


GLOSSARY: dict[str, dict[str, str]] = {
    "403": {
        "term": "HTTP 403 Forbidden / Blocked Government Website",
        "what": (
            "An HTTP 403 error means a website's firewall (like Cloudflare or CivicPlus) blocked an automated "
            "download script, even though the web page or PDF is public when you open it in a normal web browser."
        ),
        "why": (
            "Many city, county, and court portals block bulk automated scrapers to prevent server overload. "
            "Signal Ledger strictly obeys website access controls and never hacks or bypasses blocks."
        ),
        "how": (
            "10-Second Legal Fix: (1) Click 'Open live URL' to open the page in your normal browser (Chrome, Safari, Edge). "
            "(2) Press Cmd+S (Mac) or Ctrl+S (Windows) — or Print -> Save as PDF — to save the file to your computer. "
            "(3) Scroll to 'Add Your Own Record' on the Command Center and upload that file. Signal Ledger will hash it, "
            "read the text and metadata, and link it into your database automatically."
        ),
    },
    "990": {
        "term": "IRS Form 990 & Part VII (Tax-Exempt Nonprofit Return)",
        "what": (
            "Form 990 is the annual public tax return that tax-exempt nonprofits (501(c)(3) charities, 501(c)(6) chambers "
            "of commerce, economic development corporations, and hospital boards) must file with the IRS. Part VII of Form 990 "
            "lists every Officer, Director, Trustee, Key Employee, and highest-paid independent contractor."
        ),
        "why": (
            "Comparing Form 990 Part VII board rosters against City Hall directories and City Council rosters reveals "
            "when public officials also sit on the boards of private nonprofits or hospitals that receive city funds, land, or contracts."
        ),
        "how": (
            "Click any nonprofit in Ledger Search (`ledger.html`) to view its Part VII officers, directors, and contractors, "
            "or click 'Open preserved copy' to read the raw IRS XML filing."
        ),
    },
    "pobox": {
        "term": "Shared PO Box / 'In Care Of' (%) Address",
        "what": (
            "On the IRS Business Master File, organizations list a mailing address and sometimes an 'In Care Of' (`% NAME`) person. "
            "When multiple separate organizations share the same PO Box or street suite, Signal Ledger groups them together."
        ),
        "why": (
            "When a government department, a chamber of commerce, a 501(c)(3) foundation, and an economic development corporation "
            "all operate out of the exact same PO Box or staff member's desk, the line between public taxpayer business and private "
            "board business can blur."
        ),
        "how": (
            "Ask for the written Cost-Sharing or Memorandum of Understanding (MOU) agreement showing how rent, staff hours, "
            "and public funds are separated between the entities sharing that address."
        ),
    },
    "sha256": {
        "term": "SHA-256 Cryptographic Fingerprint (Hash)",
        "what": (
            "A SHA-256 hash is a unique 64-character digital fingerprint computed from the exact bytes of a saved PDF, HTML, or XML file."
        ),
        "why": (
            "If an agency later edits, deletes, or replaces a PDF on their website after you ask questions, your SHA-256 hash proves "
            "the exact byte-for-byte file that was published on the date you captured it."
        ),
        "how": (
            "Every file in the Evidence Index (`index.html`) shows its capture date and SHA-256 fingerprint, plus an 'Open preserved copy' link."
        ),
    },
    "metadata": {
        "term": "PDF Metadata Crumbs (Creation Date, ModDate, Author, Producer)",
        "what": (
            "Inside almost every PDF file are hidden document properties written by Microsoft Word, Adobe Acrobat, or a clerk's scanner: "
            "who authored the file, what software produced it, when it was first created, and when it was last modified."
        ),
        "why": (
            "If a city council meeting happened on July 13, 2026, but the agenda PDF shows a Modification Date weeks later, "
            "it shows the file was re-saved or altered after initial creation. It doesn't prove bad intent, but it tells you to ask "
            "for the original version and check what changed."
        ),
        "how": (
            "Check the 'Accountability, Cohort & Metadata Crumb Scanner' table on the Command Center (`start.html`) to see every PDF's timestamps."
        ),
    },
    "church": {
        "term": "Why Churches Often Have No Form 990 Officers Listed",
        "what": (
            "Under federal tax law (IRC § 6033(a)(3)(A)(i)), churches and church auxiliaries are exempt from filing annual Form 990 returns."
        ),
        "why": (
            "Because they don't file Form 990s, the IRS registry shows their name, EIN, and address (or pastor 'in care of'), "
            "but usually not their board of trustees."
        ),
        "how": (
            "To find a church's legal trustees or property deeds lawfully, use the 5-tier lookup links on its Ledger page to check "
            "the Arkansas Secretary of State corporate registry and the County Circuit Clerk / Recorder deed index."
        ),
    },
    "foia": {
        "term": "Arkansas Freedom of Information Act (Ark. Code Ann. § 25-19-105)",
        "what": (
            "The Arkansas FOIA gives any citizen the legal right to inspect and copy public records of city councils, county courts, "
            "police departments, and private entities supported by or expending public funds."
        ),
        "why": (
            "Public records in the app show *where* a discrepancy or overlap exists; a targeted FOIA request gets the underlying contract, "
            "bank bid sheet, conflict-of-interest recusal form, or missing minutes."
        ),
        "how": (
            "Click 'Auto-Generate & Queue Arkansas FOIA Drafts' on the Command Center or visit `requests.html` to copy ready-to-send request letters."
        ),
    },
}


def _connect_ledger_if_exists(evidence_dir: Path):
    db_path = evidence_dir / "ledger.sqlite"
    if not db_path.exists():
        return None
    return ledger_db.connect(evidence_dir)


def explain_entity_detail(detail: dict[str, Any]) -> dict[str, Any]:
    """Turn a raw ledger_db.entity_detail payload into a plain-English 5W1H breakdown."""
    e = detail.get("entity") or {}
    name = e.get("name") or "Unknown Record"
    kind = e.get("kind") or "entity"
    grp = e.get("grp") or kind
    city = e.get("city") or ""
    state = e.get("state") or ""
    address = ", ".join(p for p in [e.get("address"), city, state, e.get("zip")] if p)
    ein = e.get("ein") or ""
    attrs = e.get("attrs") or {}

    affiliations = detail.get("affiliations") or []
    members = detail.get("members") or []
    buddies = detail.get("buddies") or []
    shared_addresses = detail.get("shared_addresses") or []
    mentions = detail.get("mentions") or []
    flags = detail.get("flags") or []
    related_orgs = detail.get("related_organizations") or []

    # 1. WHO
    if grp == "person":
        org_names = list(dict.fromkeys(f"{a.get('other_name')} ({a.get('title') or a.get('kind')})" for a in affiliations))
        co_people = [b.get("name") for b in buddies[:8] if b.get("name")]
        who_text = (
            f"{name} is recorded as an adult individual / official connected to {len(org_names)} distinct organization role(s): "
            + (", ".join(org_names[:6]) if org_names else "no formal board/office role extracted yet")
            + ("." if len(org_names) <= 6 else f", plus {len(org_names) - 6} more.")
        )
        if co_people:
            who_text += f" They appear on the same boards or public bodies alongside: {', '.join(co_people)}."
    else:
        member_names = list(dict.fromkeys(f"{m.get('other_name')} ({m.get('title') or m.get('kind')})" for m in members))
        who_text = (
            f"{name} is a {kind} record"
            + (f" (EIN {ein})" if ein else "")
            + f" with {len(members)} recorded officer(s), director(s), signer(s), or contractor(s)"
            + (f": {', '.join(member_names[:8])}." if member_names else " on file so far.")
        )
        if related_orgs:
            rel_names = [f"{o.get('name')} (shares {o.get('people')})" for o in related_orgs[:5]]
            who_text += f" It shares board members or officers with: {'; '.join(rel_names)}."

    # 2. WHAT
    what_points: list[str] = []
    if grp == "person":
        kinds_set = {a.get("other_kind") for a in affiliations if a.get("other_kind")}
        if len(affiliations) > 1:
            what_points.append(
                f"Holds {len(affiliations)} documented roles across {', '.join(sorted(kinds_set)) or 'multiple'} organizations."
            )
        elif len(affiliations) == 1:
            a0 = affiliations[0]
            what_points.append(f"Recorded as {a0.get('title') or a0.get('kind')} at {a0.get('other_name')}.")
    else:
        if attrs.get("revenue") is not None or attrs.get("assets") is not None:
            rev = f"${int(attrs['revenue']):,}" if str(attrs.get("revenue", "")).isdigit() else str(attrs.get("revenue") or "N/A")
            assets = f"${int(attrs['assets']):,}" if str(attrs.get("assets", "")).isdigit() else str(attrs.get("assets") or "N/A")
            what_points.append(f"IRS filings report revenue of {rev} and assets of {assets}.")
        if attrs.get("holding_company"):
            what_points.append(f"FDIC records list parent holding company: {attrs['holding_company']}.")
        if related_orgs:
            what_points.append(f"Overlaps with {len(related_orgs)} other organization(s) through shared officers or directors.")

    non_generic_addr = [s for s in shared_addresses if not s.get("generic")]
    if non_generic_addr:
        for s in non_generic_addr[:2]:
            others = ", ".join(o.get("name", "") for o in (s.get("entities") or [])[:5])
            what_points.append(f"Shares address '{s.get('address')}' with: {others}.")
    if flags:
        for f in flags[:3]:
            what_points.append(f"Flagged lead ({f.get('kind')}): {f.get('message')}")
    if mentions:
        what_points.append(f"Named verbatim in {len(mentions)} preserved public document(s).")
    if not what_points:
        what_points.append("Indexed from official registry records; no cross-agency discrepancy flag is attached yet.")

    # 3. WHEN
    years = sorted({str(x.get("year")) for x in (affiliations + members) if x.get("year")})
    cap_dates = sorted({str(m.get("captured_at", ""))[:10] for m in mentions if m.get("captured_at")})
    if attrs.get("tax_period"):
        years.append(f"Tax period {attrs['tax_period']}")
    when_parts = []
    if years:
        when_parts.append(f"Filing / role years on record: {', '.join(years)}")
    if cap_dates:
        when_parts.append(f"Preserved document captures from: {', '.join(cap_dates[:4])}")
    when_text = "; ".join(when_parts) if when_parts else "Current public registry snapshot in local database."

    # 4. WHERE
    where_parts = []
    if address:
        where_parts.append(f"Recorded address: {address}")
    for s in non_generic_addr[:2]:
        if s.get("address") and s.get("address") not in address:
            where_parts.append(f"Shared address cluster: {s.get('address')}")
    if e.get("sources"):
        where_parts.append(f"Data sources: {', '.join((e.get('sources') or [])[:4])}")
    where_text = " · ".join(where_parts) if where_parts else "Paragould / Greene County & Arkansas public registries."

    # 5. WHY IT MATTERS & INNOCENT EXPLANATIONS
    if grp == "person" and len(affiliations) >= 2:
        why_text = (
            "When the same person holds a public office (or bank signatory role) while also sitting on the board of "
            "an economic development corporation, hospital, or community fund, citizens have a right to verify whether "
            "they recuse themselves when those boards apply for city funds, land, deposits, or contracts."
        )
    elif non_generic_addr:
        why_text = (
            "Sharing a PO Box or street address across multiple legal entities often means they share executive staff, "
            "bookkeeping, or office space. That matters when one entity receives public tax dollars or grants and transfers "
            "funds or contracts to a sister entity at the same address."
        )
    elif kind == "bank":
        why_text = (
            "Municipalities deposit millions of taxpayer dollars into local banks via Certificates of Deposit (CDs) and "
            "depository accounts. Knowing which public officials are authorized signers—and who owns or directs the bank—"
            "helps verify that deposits were competitively bid."
        )
    elif kind == "church":
        why_text = (
            "Churches are exempt from filing annual IRS Form 990 officer rosters, so public oversight relies on checking "
            "county property deeds, state corporate filings, and whether any public grants or property transfers involved "
            "board members who also hold public office."
        )
    else:
        why_text = (
            "Tracking who governs, funds, and contracts with this organization helps verify that public money, tax exemptions, "
            "and official votes follow state conflict-of-interest and open-meetings laws."
        )

    innocent = (
        "In small and mid-sized towns, civic leaders frequently volunteer on multiple nonprofit or hospital boards without "
        "compensation, and sister nonprofits often share a Chamber of Commerce PO Box to save administrative costs. "
        "An overlap is a reason to check recusal and procurement records—not proof of wrongdoing."
    )

    # 6. HOW TO VERIFY & QUESTIONS TO ASK
    questions: list[str] = []
    if grp == "person" and len(affiliations) >= 2:
        org_list = ", ".join(a.get("other_name", "") for a in affiliations[:4])
        questions.append(
            f"\"Can the clerk provide any written conflict-of-interest disclosures or recusal minutes filed by {name} "
            f"for votes or contracts involving {org_list}?\""
        )
        questions.append(
            f"\"Did {name} participate in any discussion, motion, or vote where one of their affiliated boards "
            f"({org_list}) had a financial interest or contract?\""
        )
    if non_generic_addr:
        addr_str = non_generic_addr[0].get("address")
        questions.append(
            f"\"Is there a written Memorandum of Understanding (MOU) or cost-sharing agreement governing how staff time, "
            f"public funds, and records are separated among the organizations sharing {addr_str}?\""
        )
    if kind == "bank" or any(a.get("other_kind") == "bank" for a in affiliations):
        questions.append(
            "\"Can the City Treasurer provide the competitive bid log showing all banks solicited and the interest rates "
            "offered before public funds were placed at this depository?\""
        )
    if flags:
        for f in flags[:2]:
            if f.get("next_action"):
                questions.append(f"Action step from flagged lead: {f['next_action']}")
    if not questions:
        questions.extend([
            f"\"Has {name} received any direct or indirect payments, grants, property transfers, or contracts from the city or county in the past 3 fiscal years?\"",
            f"\"Who are the current voting board members and authorized bank signers for {name}, and do any of them hold municipal or county office?\"",
        ])

    sources: list[dict[str, str]] = []
    for m in mentions[:4]:
        if m.get("url"):
            sources.append({"label": m.get("title") or m.get("url"), "url": m["url"]})
    for a in (affiliations + members)[:4]:
        if a.get("source_url") and not any(s["url"] == a["source_url"] for s in sources):
            sources.append({"label": a.get("source") or a["source_url"], "url": a["source_url"]})

    return {
        "title": f"Plain-English Breakdown: {name}",
        "kind": kind,
        "headline": f"{name} ({kind}) — {what_points[0]}",
        "who": who_text,
        "what": what_points,
        "when": when_text,
        "where": where_text,
        "why_it_matters": why_text,
        "innocent_explanations": innocent,
        "questions_to_ask": questions,
        "how_to_verify": (
            "1. Click any 'Open preserved copy' link below to read the exact saved PDF, HTML, or IRS Form 990 XML on your computer. "
            "2. Use the 5-Tier Official Lookup links to check Arkansas Secretary of State, CourtConnect, or County Assessor deeds. "
            "3. Use the questions above at a public meeting or in an Arkansas FOIA request."
        ),
        "sources": sources,
    }


def explain_thread(thread: dict[str, Any]) -> dict[str, Any]:
    """Turn an investigation thread from investigation_threads.py into a 5W1H breakdown."""
    title = thread.get("title") or "Investigation Thread"
    entities = thread.get("entities") or []
    evidence = thread.get("evidence") or []
    passages = [f"{ev.get('label', 'Record')}: {ev.get('passage', '')}" for ev in evidence if ev.get("passage")]
    sources = [{"label": ev.get("label") or ev.get("source"), "url": ev.get("source")} for ev in evidence if ev.get("source")]

    questions = []
    tid = thread.get("id") or ""
    if "edc" in tid or "chamber" in title.lower():
        questions = [
            "\"Can the City provide the written agreement or contract governing transfers between the EDC fund, the General Fund, and the Economic Development Corporation of Paragould?\"",
            "\"Why does a city directory entry list a Chamber of Commerce / EDC role sharing PO Box 124 with private 501(c)(3) and 501(c)(6) corporations?\"",
            "\"Did officials who sit on both City leadership and the EDC or Hospital boards file conflict-of-interest recusals before voting on fund transfers?\"",
        ]
    elif "condemn" in tid or "condemn" in title.lower():
        questions = [
            "\"Why did the condemnation resolutions listed on the July 13, 2026 agenda disappear from the published roll-call minutes without a recorded vote to table or withdraw them?\"",
            "\"Were the property owners given notice, and have any subsequent liens, sales, or developer transfers occurred on those parcels?\"",
        ]
    elif "riverbank" in tid or "depository" in title.lower() or "cd" in title.lower():
        questions = [
            "\"Which other local banks were solicited for competitive interest-rate quotes before placing the $5,000,000 Street Department CD at RiverBank?\"",
            "\"Who serves on the newly established City Depository Board, and what conflict-of-interest rules apply to bank directors or officers?\"",
        ]
    elif "police" in tid or "minutes" in title.lower():
        questions = [
            "\"Can the City Clerk provide the approved minutes and roll-call votes for the March 23, 2026 meeting whose agenda is posted without minutes?\"",
            "\"What was the exact effective date of the Police Chief transition, and why did the official directory list two Chiefs of Police simultaneously?\"",
        ]
    else:
        questions = [
            f"\"Can the custodian provide the complete underlying records, votes, and agreements referenced in '{title}'?\""
        ]
    if thread.get("next_action"):
        questions.append(f"Recommended FOIA / verification step: {thread['next_action']}")

    return {
        "title": f"Thread Breakdown: {title}",
        "kind": thread.get("tier_scope") or "investigation-thread",
        "headline": thread.get("summary") or title,
        "who": "Key people & entities connected in this thread: " + (", ".join(entities) if entities else "See evidence passages below."),
        "what": passages or [thread.get("summary") or "Cross-document discrepancy thread."],
        "when": "Captured from recent 2024–2026 municipal agendas, minutes, IRS Form 990 filings, and federal grant disclosures.",
        "where": f"Scope: {thread.get('tier_scope', 'Local -> State -> Federal')} (Paragould / Greene County public records).",
        "why_it_matters": (
            "This thread connects multiple official records that normally sit in separate silos (City Council minutes, "
            "staff directories, IRS Form 990 tax filings, and federal award databases). Seeing them side-by-side shows where "
            "public money, board authority, or official process has a gap that citizens can ask about."
        ),
        "innocent_explanations": " ".join(thread.get("innocent_explanations") or ["Clerical delay or routine administrative overlap."]),
        "questions_to_ask": questions,
        "how_to_verify": (
            "Click 'Open preserved copy' on any evidence quote below to inspect the exact PDF/HTML/XML file, "
            "or click 'Auto-Generate & Queue Arkansas FOIA Drafts' to prepare a formal records request."
        ),
        "sources": sources,
    }


def answer_question(evidence_dir: Path, question: str) -> dict[str, Any]:
    """Answer a user's plain-English question using local evidence and built-in guides."""
    q_raw = (question or "").strip()
    if not q_raw:
        raise ValueError("Type a question, a person's name, an organization, or a topic to break down.")
    person_entity_search.check_adult_query(q_raw)
    q_low = q_raw.lower()

    # 1. Check for troubleshooting / jargon / glossary questions first
    if any(k in q_low for k in ("403", "forbidden", "blocked", "access denied", "cloudflare", "error", "won't load", "cant download")):
        g = GLOSSARY["403"]
        return {
            "query": q_raw,
            "mode": "guide",
            "breakdown": {
                "title": g["term"],
                "kind": "troubleshooting",
                "headline": g["what"],
                "who": "Government web hosts (CivicPlus, Cloudflare, Tyler Technologies, state portals) vs. automated scripts.",
                "what": [g["what"]],
                "when": "Happens whenever an automated collector requests a page guarded by a bot firewall.",
                "where": "External government or court websites.",
                "why_it_matters": g["why"],
                "innocent_explanations": "This is a standard security setting on government web servers, not someone targeting your computer.",
                "questions_to_ask": [
                    "Did you open the live link in your regular browser and save the PDF/HTML to upload into 'Add Your Own Record'?",
                    "If the document isn't online at all, have you queued an Arkansas FOIA request on the Requests page?",
                ],
                "how_to_verify": g["how"],
                "sources": [],
            },
        }

    if any(k in q_low for k in ("social", "facebook", "linkedin", "instagram", "tiktok", "twitter", "x.com", "youtube", "reddit", "background check", "safety check")):
        return {
            "query": q_raw,
            "mode": "guide",
            "breakdown": {
                "title": "How to Search Public Socials & Run a 50-State Adult Safety Check",
                "kind": "osint-concierge",
                "headline": "Signal Ledger generates direct, lawful search links for public social profiles, 50-state courts, state bars, and national safety registries—without scraping or invading privacy.",
                "who": "Any adult subject (officials, attorneys, contractors, or personal-safety checks). Minors/juveniles are strictly blocked.",
                "what": [
                    "1. Go to the 'Reverse-Search Any Adult Person...' box on the Command Center (`start.html`).",
                    "2. Type the adult's name, pick any U.S. State (or 'All 50 States + National Portals'), and click 'Reverse-Search & Pin to Database'.",
                    "3. In the Dossier that opens, scroll to the lookup cards to click LinkedIn, Facebook, X/Twitter, Instagram, TikTok, YouTube, Reddit, GitHub, plus NSOPW, BOP, VINELink, CourtListener, State Courts, State Bar, and Secretary of State.",
                ],
                "when": "Runs live in your browser whenever you search an adult name.",
                "where": "Command Center (`start.html`) -> Reverse-Search & 50-State Directory, or Ledger Search (`ledger.html`).",
                "why_it_matters": (
                    "Keeping everything on one screen lets you cross-check public social profiles against official court dockets, corporate filings, and attorney/business licenses—all legally."
                ),
                "innocent_explanations": "Name matches are not confirmed identities. Always verify a middle name, city/state, age range, or photo before assuming two profiles belong to the same adult.",
                "questions_to_ask": [
                    "Does the city/state and employer on their public LinkedIn or corporate filing match what they told you?",
                    "Do they have an active license on the State Bar / Secretary of State portal?",
                    "Reminder (FCRA): Never use public-records searches for employment, tenant screening, or credit decisions.",
                ],
                "how_to_verify": "Save any public page or docket PDF via Ctrl+S / Cmd+S and upload it under 'Add Your Own Record' to hash it into your local casefile.",
                "sources": [],
            },
        }

    # 1b. Check for civic rules / FOIA / open-meetings / SOP / public-rights questions
    import civic_rules
    rules_hit = civic_rules.answer_rules_question(q_raw)
    if rules_hit is not None:
        return rules_hit

    if any(k in q_low for k in ("navigate", "which tab", "difference between", "where is", "how do i verify", "rule out", "networkx", "pandas", "spacy", "dedupe")):
        return {
            "query": q_raw,
            "mode": "guide",
            "breakdown": {
                "title": "Navigation Concierge: Which Page Should I Use?",
                "kind": "navigation-help",
                "headline": "Here is a quick map of every tab in Signal Ledger and how the deep-OSINT engines fit together.",
                "who": "Designed for both first-time testers and deep-OSINT investigators.",
                "what": [
                    "• Command Center (`start.html`): Best starting point — shows Active Investigation Threads, 50-State + Public Social Reverse-Search, Network Graph, and 1-Click Legal Routes for restricted URLs.",
                    "• Ledger Search (`ledger.html`): Best for searching any person, nonprofit, church, bank, or address across 26,786+ normalized entities and IRS Form 990 XMLs.",
                    "• Connection Map & Full Workspace (`index.html`): Follow the 3-step workflow (1. Collect & Import -> 2. Inspect Signals & Rule-Outs -> 3. Log Verification & FOIA).",
                    "• Deep-OSINT Engines (`osint_analytics.py`): Integrates NetworkX (bridge-entity centrality), Pandas (CSV export at `/api/osint/export.csv`), spaCy (NER), and Dedupe (fuzzy duplicate detection) with built-in fallbacks.",
                ],
                "when": "Available anytime from the left sidebar or this floating Guide.",
                "where": "100% local on `127.0.0.1`.",
                "why_it_matters": "Each page serves one clear job: Command Center connects the story, Ledger Search looks up names, and the Full Workspace logs human verification.",
                "innocent_explanations": "You do not need to use every tab—start on Command Center or Ledger Search and only open the Full Workspace when you want to verify a lead or file a FOIA.",
                "questions_to_ask": [
                    "Want to check an adult across all 50 states or public socials? Use the Reverse-Search form on `start.html`.",
                    "Want to verify a flagged discrepancy? Open `index.html` -> Prioritised next steps -> expand a lead -> Save check.",
                ],
                "how_to_verify": "Click any quick-topic chip at the top of this drawer for a guided walkthrough.",
                "sources": [],
            },
        }

    if any(k in q_low for k in ("how do i use", "own town", "my own investigation", "another city", "upload", "add file", "get started", "where do i start", "how does this work")):
        threads_data = investigation_threads.build_threads_and_graph(evidence_dir)
        threads = threads_data.get("threads") or []
        return {
            "query": q_raw,
            "mode": "guide",
            "breakdown": {
                "title": "How to Use Signal Ledger (Quick Start & Your Own Investigation)",
                "kind": "guide",
                "headline": (
                    f"You have {len(threads)} active investigation threads pre-loaded right now. "
                    "Everything runs privately on your computer (127.0.0.1)."
                ),
                "who": "Built for everyday citizens, journalists, and researchers investigating institutions using official public records.",
                "what": [
                    "Step 1 — Explore Active Threads (`start.html`): Scroll to 'Active Investigation Threads' and click 'Break It Down (5W1H)' on any thread to see Who, What, Why it matters, and Questions to Ask.",
                    "Step 2 — Search Any Name, Church, Nonprofit, or Bank (`ledger.html`): Type any name in Ledger Search to see every board seat, shared PO Box, contractor payment, and co-serving official.",
                    "Step 3 — Open the Actual Proof: Click 'Open preserved copy' next to any record to view the saved PDF, HTML, or IRS Form 990 XML directly in your browser.",
                    "Step 4 — Add Your Own Files or Town: Use 'Add Your Own Record' at the bottom of the Command Center to drop in any PDF/HTML/XML you saved from a government website.",
                ],
                "when": "All extracted facts are pinned to their capture date and SHA-256 fingerprint.",
                "where": "100% local on your machine — nothing you search or upload is sent to any cloud server.",
                "why_it_matters": (
                    "Institutions count on public records being scattered across dozens of clunky PDFs, tax XMLs, and directories. "
                    "Putting them in one searchable database gives regular people concrete, verifiable questions backed by official citations."
                ),
                "innocent_explanations": "Every flag in this app is a lead to verify—not an accusation. Always check the original document and ask for the official explanation.",
                "questions_to_ask": [
                    "Try asking me: 'What are the top leads?'",
                    "Try asking me: 'What questions should I ask officials?'",
                    "Try asking me: 'Break down Josh Agee' or 'Break down Allison Hestand'",
                    "Try asking me: 'Explain Form 990s and PO Boxes'",
                ],
                "how_to_verify": "Click any of the starter buttons in this assistant drawer or click 'Break It Down (5W1H)' on any card on the page.",
                "sources": [],
            },
        }

    if any(k in q_low for k in ("what questions", "questions to ask", "ask at council", "ask officials", "ammo", "what should i ask")):
        threads_data = investigation_threads.build_threads_and_graph(evidence_dir)
        all_questions: list[str] = []
        for th in threads_data.get("threads") or []:
            tb = explain_thread(th)
            for q_item in tb["questions_to_ask"][:2]:
                if not q_item.startswith("Recommended FOIA"):
                    all_questions.append(f"[{th['title']}] {q_item}")
        return {
            "query": q_raw,
            "mode": "questions",
            "breakdown": {
                "title": "Ready-to-Use Questions for Public Meetings, Clerks & FOIA Requests",
                "kind": "questions-checklist",
                "headline": "Calm, specific, record-backed questions you can ask based on the public files currently in your database.",
                "who": "Directed to the City Clerk, City Treasurer, Mayor, City Attorney, Council Members, or Nonprofit Boards.",
                "what": [
                    "When asking questions at a council meeting or in writing, stay factual and cite the exact meeting date, EIN, or document.",
                    "Never accuse anyone of a crime; simply ask for the public record (the recusal form, the bid log, the missing minutes, or the MOU).",
                ],
                "when": "Covers 2024–2026 Paragould & Greene County agendas, minutes, bank deposits, and Form 990 filings.",
                "where": "City Council public comment, written clerk inquiries, or Arkansas FOIA requests (`Ark. Code Ann. § 25-19-105`).",
                "why_it_matters": (
                    "Specific questions about a missing roll-call vote, a $5M CD bid sheet, or a shared PO Box are much harder "
                    "for an institution to brush off than general complaints."
                ),
                "innocent_explanations": "Giving officials a fair chance to provide the missing minutes, bid sheet, or recusal record either resolves the question or documents that the record does not exist.",
                "questions_to_ask": all_questions or [
                    "\"Can the City Clerk provide the approved minutes for all agendas currently posted without matching minutes?\"",
                    "\"Can the City Treasurer provide the competitive bid log for the $5,000,000 Street Department CD?\"",
                ],
                "how_to_verify": "Visit the FOIA Deadline Queue (`requests.html`) to copy the full formal Arkansas FOIA letters for each of these questions.",
                "sources": [],
            },
        }

    if any(k in q_low for k in ("top leads", "biggest leads", "summarize", "what did we find", "what is going on", "summary of leads")):
        threads_data = investigation_threads.build_threads_and_graph(evidence_dir)
        threads = threads_data.get("threads") or []
        what_list = [f"{i+1}. {th.get('title')}: {th.get('summary')}" for i, th in enumerate(threads)]
        return {
            "query": q_raw,
            "mode": "summary",
            "breakdown": {
                "title": f"Executive Breakdown: {len(threads)} Active Investigation Threads",
                "kind": "overview",
                "headline": "Here is what Signal Ledger automatically connected across your preserved municipal, banking, and IRS Form 990 records.",
                "who": "Municipal officials, City Council members, RiverBank, Economic Development Corp of Paragould, Paragould Chamber, Arkansas Methodist Medical Center, and Greene County Community Fund.",
                "what": what_list or ["No threads built yet. Run autopopulate or upload public records."],
                "when": "2024–2026 public filings and council sessions.",
                "where": "Paragould & Greene County, Arkansas (spanning local, county, state, and federal records).",
                "why_it_matters": (
                    "Each thread highlights where decision-making authority, public funds, or required public documentation "
                    "(like meeting minutes or condemnation votes) has an overlap or a gap."
                ),
                "innocent_explanations": "Overlaps in small communities can reflect unpaid civic board service; missing minutes can reflect clerk posting backlogs.",
                "questions_to_ask": [
                    "Click 'Break It Down (5W1H)' on any individual thread card on the Command Center for exact questions to ask on that thread.",
                    "Or type any official's or organization's name below (e.g., 'Josh Agee', 'Robert Thompson', 'Allison Hestand', 'RiverBank').",
                ],
                "how_to_verify": "Every thread on the Command Center has clickable 'Open preserved copy' links to the exact PDF or XML proof.",
                "sources": [],
            },
        }

    if any(k in q_low for k in ("990", "po box", "p.o. box", "sha-256", "sha256", "hash", "metadata", "foia", "why churches")):
        for key, item in GLOSSARY.items():
            if key in q_low or (key == "pobox" and ("po box" in q_low or "p.o. box" in q_low)):
                return {
                    "query": q_raw,
                    "mode": "glossary",
                    "breakdown": {
                        "title": item["term"],
                        "kind": "explainer",
                        "headline": item["what"],
                        "who": "Applies to all public records and filings in Signal Ledger.",
                        "what": [item["what"], f"Why it matters: {item['why']}"],
                        "when": "Checked automatically every time Signal Ledger ingests a record.",
                        "where": "Available across Command Center (`start.html`), Ledger Search (`ledger.html`), and Evidence Index (`index.html`).",
                        "why_it_matters": item["why"],
                        "innocent_explanations": "Understanding how public filings work keeps your investigation accurate and credible.",
                        "questions_to_ask": [item["how"]],
                        "how_to_verify": item["how"],
                        "sources": [],
                    },
                }

    # 2. Clean conversational prefixes so we can search the SQLite Ledger & Threads for a person or entity
    cleaned = q_raw
    for prefix in (
        "break down ", "breakdown ", "who is ", "what is ", "tell me about ",
        "explain ", "search ", "look up ", "show me ", "check ", "info on ",
    ):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix):].strip(" ?.!\"'")
            break

    # Check if it matches an active thread title or ID
    threads_data = investigation_threads.build_threads_and_graph(evidence_dir)
    for th in threads_data.get("threads") or []:
        if cleaned.lower() == (th.get("id") or "").lower() or cleaned.lower() in (th.get("title") or "").lower():
            return {"query": q_raw, "mode": "thread", "breakdown": explain_thread(th)}

    # Search SQLite Ledger for matching person / organization
    conn = _connect_ledger_if_exists(evidence_dir)
    if conn is not None:
        try:
            hits = ledger_db.search(conn, cleaned, limit=5)
            if not hits and len(cleaned.split()) > 1:
                # Try first/last token fallback
                hits = ledger_db.search(conn, cleaned.split()[0], limit=5)
            if hits:
                detail = ledger_db.entity_detail(conn, int(hits[0]["id"]))
                if detail:
                    bd = explain_entity_detail(detail)
                    if len(hits) > 1:
                        others = ", ".join(f"{h['name']} ({h['kind']})" for h in hits[1:5])
                        bd["what"].append(f"Other matching records in Ledger: {others}.")
                    return {"query": q_raw, "mode": "entity", "entity_id": hits[0]["id"], "breakdown": bd}
        finally:
            conn.close()

    # Fallback: check person_entity_search profiles
    prof_data = person_entity_search.load_or_build_profiles(evidence_dir, query=cleaned)
    profiles = prof_data.get("profiles") or []
    if profiles:
        p = profiles[0]
        return {
            "query": q_raw,
            "mode": "profile",
            "breakdown": {
                "title": f"Plain-English Breakdown: {p.get('name')}",
                "kind": p.get("category") or "profile",
                "headline": f"{p.get('name')} ({p.get('category')}) — {', '.join(p.get('roles') or ['Indexed record'])}",
                "who": f"{p.get('name')} ({p.get('category')}, tier: {p.get('tier')}). Roles: {', '.join(p.get('roles') or ['none listed'])}.",
                "what": (p.get("anomalies") or []) + [f"Appears in {p.get('document_count', 0)} captured document(s)."],
                "when": "Extracted from current captured public documents.",
                "where": ", ".join(p.get("addresses") or p.get("departments") or ["Local public records"]),
                "why_it_matters": "Cross-referencing officials, board members, and vendors shows where responsibilities or contracts intersect.",
                "innocent_explanations": "Shared appearances in public documents often reflect normal official duties.",
                "questions_to_ask": [
                    f"\"What contracts, votes, or board roles connect {p.get('name')} across agencies?\""
                ],
                "how_to_verify": "Use the 5-Tier Lookup links in the Profile Spotlight on the Command Center to check official state and county registries.",
                "sources": [{"label": m.get("title") or m.get("url"), "url": m.get("url")} for m in (p.get("mentions") or [])[:4] if m.get("url")],
            },
        }

    # If no match in local database yet, explain clearly what to do next
    return {
        "query": q_raw,
        "mode": "not-found",
        "breakdown": {
            "title": f"No Local Record Yet for \"{cleaned}\"",
            "kind": "not-in-ledger-yet",
            "headline": f"\"{cleaned}\" is not in the currently loaded local files yet — here is how to look them up and add them.",
            "who": f"Search term: {cleaned}",
            "what": [
                "Signal Ledger only reports what is inside your preserved local files (it never makes up facts or guesses from the internet).",
                f"Right now, \"{cleaned}\" did not match an entity name in `ledger.sqlite`.",
            ],
            "when": "Checked against current local database.",
            "where": "Local SQLite Ledger (`evidence/ledger.sqlite`).",
            "why_it_matters": "If you are investigating a new person, business, church, or agency, you can pull them into your database in two clicks.",
            "innocent_explanations": "A name may be spelled differently on official filings (e.g., middle initial or corporate LLC name), or you may need to save a filing that names them.",
            "questions_to_ask": [
                f"1. Scroll to 'Reverse-Search & Pin Any Adult Person, Official, Business, Bank or Nonprofit' on the Command Center and search \"{cleaned}\" to generate direct 5-Tier official lookup links (CourtConnect, AR Secretary of State, Ethics, ProPublica 990s).",
                "2. Save any PDF or web page you find from those official portals and upload it under 'Add Your Own Record' so Signal Ledger hashes and indexes it.",
            ],
            "how_to_verify": "Try a shorter last name or keyword in Ledger Search (`ledger.html`), or pin the name in the Reverse-Search box on the Command Center.",
            "sources": [],
        },
    }


def breakdown_by_reference(evidence_dir: Path, kind: str, ref_id: str) -> dict[str, Any]:
    """Build a 5W1H breakdown for a specific entity ID, thread ID, anomaly, or accountability flag."""
    kind_low = (kind or "").strip().lower()
    ref_clean = (ref_id or "").strip()
    if kind_low == "entity" and ref_clean.isdigit():
        conn = _connect_ledger_if_exists(evidence_dir)
        if conn is not None:
            try:
                detail = ledger_db.entity_detail(conn, int(ref_clean))
                if detail:
                    return {"mode": "entity", "entity_id": int(ref_clean), "breakdown": explain_entity_detail(detail)}
            finally:
                conn.close()
    if kind_low == "thread":
        threads_data = investigation_threads.build_threads_and_graph(evidence_dir)
        for th in threads_data.get("threads") or []:
            if th.get("id") == ref_clean or th.get("title") == ref_clean:
                return {"mode": "thread", "breakdown": explain_thread(th)}
    return answer_question(evidence_dir, ref_clean)
