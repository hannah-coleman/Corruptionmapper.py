"""Informational guide to public-records rules, open-meetings duties, and official SOPs across all 50 states."""
from __future__ import annotations

from typing import Any

import us_portals

DISCLAIMER = (
    "Informational public-records and procedural reference only — not legal advice. "
    "Exact rules, dollar thresholds, and exemptions vary by state statute and municipal charter; "
    "confirm with the cited statute, your state Attorney General / Public Access office, or a licensed attorney."
)

CIVIC_RULE_TOPICS: list[dict[str, Any]] = [
    {
        "id": "foia",
        "title": "Public Records & FOIA Rules",
        "summary": "How citizens request public records, statutory response deadlines, allowable fees, and lawful appeal paths.",
        "what_officials_must_do": [
            "Acknowledge or respond within the state's statutory window (for example, 3 business days under Arkansas FOIA Ark. Code Ann. § 25-19-101 et seq.; federal agencies under 5 U.S.C. § 552).",
            "Separate non-exempt public parts of a document from exempt fields (redacting only what statute allows rather than withholding the whole record).",
            "Charge only actual reproduction/copying costs allowed by statute rather than punitive search fees for routine electronic records.",
            "State the specific statutory exemption in writing if any portion of a request is denied.",
        ],
        "what_to_look_for": [
            "Blanket denials that fail to cite a specific statutory exemption.",
            "Unanswered requests past the state's business-day deadline.",
            "Claims that contracts, check registers, or meeting packets paid with public funds are 'private' without an exemption.",
        ],
        "how_citizens_can_verify": [
            "Submit requests in writing (email or certified mail) with a clear date range, custodian, and 'electronic PDF/CSV preferred' note.",
            "Track statutory response deadlines in Signal Ledger's FOIA Queue (`requests.html`).",
            "If denied or ignored, check your state's statutory appeal path (Attorney General opinion, state Public Access Counselor, or Circuit/District Court).",
        ],
        "sample_questions": [
            "How long does my city or county have to answer a FOIA request?",
            "Can an agency withhold a whole document because one line is exempt?",
        ],
    },
    {
        "id": "open-meetings",
        "title": "Open Meetings, Agendas & Sunshine SOPs",
        "summary": "Rules governing advance public notice, open voting, roll-call tallies, and strict limits on closed/executive sessions.",
        "what_officials_must_do": [
            "Give advance public notice of regular and special meetings so the public and press can attend.",
            "Hold deliberations and formal votes on public business in open session, not via private text/email chains ('walking quorums').",
            "Limit closed/executive sessions strictly to narrow statutory topics (such as specific personnel or pending litigation) and take any binding vote back in open session.",
            "Record accurate roll-call votes and keep official minutes matching the items voted on.",
        ],
        "what_to_look_for": [
            "Agenda items that vanish from minutes without a recorded vote or tabling motion.",
            "Executive sessions convened without stating the specific statutory purpose on the record.",
            "Vote-tally arithmetic mismatches (for example, announcing 6-2 when roll call recorded 6 yes and 1 no).",
        ],
        "how_citizens_can_verify": [
            "Compare published agendas against signed minutes in Signal Ledger's Network & Archive (`index.html`).",
            "Request the official audio/video recording or signed minutes if an announced vote tally conflicts with the roll call.",
            "Exercise your right to attend and, where state law permits, openly record public meetings.",
        ],
        "sample_questions": [
            "Can a city council vote in executive session?",
            "What if a vote tally in the minutes doesn't match the roll call?",
        ],
    },
    {
        "id": "conflicts",
        "title": "Conflicts of Interest, Recusal & Board Overlap SOPs",
        "summary": "Disclosure and recusal standards when public officials, boards, banks, or nonprofits intersect on public money.",
        "what_officials_must_do": [
            "File required Statements of Financial Interest / ethics disclosures listing outside board seats, employers, and business interests.",
            "Disclose a personal, family, or affiliated-organization interest on the record before participating in discussion or voting.",
            "Abstain/recuse from voting or influencing contracts, grants, depositories, or property deals involving an entity where they serve as an officer, director, or paid principal.",
        ],
        "what_to_look_for": [
            "Same individuals serving as city/county officials while sitting on the board of a nonprofit, EDC, chamber, or bank receiving public funds.",
            "Multiple tax-exempt organizations sharing the exact same PO Box, street address, or signing officers.",
            "Votes approving city bank deposits, grants, or land transfers without recorded abstentions by affiliated board members.",
        ],
        "how_citizens_can_verify": [
            "Inspect IRS Form 990 Part VII officer schedules alongside local minutes in Ledger Search (`ledger.html`).",
            "Look up official ethics disclosures, campaign filings, and Secretary of State corporate officers via the 50-State Portals.",
            "Submit a public-records request for signed conflict-of-interest disclosures or recusal minutes.",
        ],
        "sample_questions": [
            "What is the SOP for conflict of interest and recusal on a board vote?",
            "Why do multiple nonprofits share the same PO Box or board members?",
        ],
    },
    {
        "id": "procurement",
        "title": "Procurement, Competitive Bidding & Grant Spending SOPs",
        "summary": "Public-purchasing safeguards designed to prevent no-bid favoritism, split contracts, and unapproved spending.",
        "what_officials_must_do": [
            "Solicit sealed competitive bids or formal RFPs above the state/municipal dollar threshold.",
            "Document a narrow statutory justification in writing before awarding a sole-source or emergency no-bid contract.",
            "Obtain council or governing-board appropriation approval before transferring restricted funds or signing major change orders.",
        ],
        "what_to_look_for": [
            "Repeated payments to the same vendor just below competitive-bidding thresholds ('contract splitting').",
            "Large fund transfers, change orders, or real-estate acquisitions with no supporting bid tabulation in the packet.",
            "Federal or state pass-through grants where sub-recipient deliverables aren't documented in public minutes.",
        ],
        "how_citizens_can_verify": [
            "Check vendor payments and grant awards in Open Data (`usaspending.gov`, state transparency portals) and saved CSVs.",
            "Request the bid solicitation, vendor responses, evaluation score sheet, and executed contract under public-records law.",
        ],
        "sample_questions": [
            "What SOP governs competitive bidding and no-bid contracts?",
            "How do I check if a city contract required competitive bids?",
        ],
    },
    {
        "id": "retention",
        "title": "Records Retention, Ordinance Registers & Audit SOPs",
        "summary": "Sequential numbering, preservation, and audit-trail rules that keep public records verifiable over time.",
        "what_officials_must_do": [
            "Maintain sequential ordinance and resolution registers without unexplained gaps or skipped numbers.",
            "Preserve agendas, signed minutes, financial statements, and official correspondence according to state records-retention schedules.",
            "Maintain clear audit trails for tax assessments, property deeds, utility/budget transfers, and legislative audits.",
        ],
        "what_to_look_for": [
            "Missing resolution or ordinance numbers between two consecutive meetings ('instrument gaps').",
            "Signed minutes or financial exhibits missing from online archives across multiple months.",
            "Repeated legislative or state audit findings left unresolved across multiple fiscal years.",
        ],
        "how_citizens_can_verify": [
            "Check Discrepancy Engine flags for instrument gaps and archive gaps.",
            "Request the Clerk's complete ordinance/resolution index or the latest State Legislative Audit report.",
        ],
        "sample_questions": [
            "Why does an ordinance or resolution number gap matter?",
            "What records-retention SOP applies to city minutes and financial ledgers?",
        ],
    },
]


def build_rules_guide(state_code: str = "AR") -> dict[str, Any]:
    """Return all 5 civic-rule pillars plus the selected state's FOIA statute."""
    code = (state_code or "AR").strip().upper()
    if code == "ALL" or not code:
        code = "AR"
    foia = us_portals.foia_law_for(code)
    return {
        "disclaimer": DISCLAIMER,
        "state": code,
        "foia_law": foia,
        "federal_foia": us_portals.foia_law_for("FEDERAL"),
        "states": us_portals.all_states_catalog(),
        "topics": CIVIC_RULE_TOPICS,
    }


def _match_topic(q_low: str) -> dict[str, Any] | None:
    if any(k in q_low for k in ("foia", "public record", "sunshine law", "redact", "withhold", "exemption", "deadline", "business day")):
        return CIVIC_RULE_TOPICS[0]
    if any(k in q_low for k in ("open meeting", "executive session", "closed session", "quorum", "roll call", "vote tally", "minutes", "public comment", "record meeting")):
        return CIVIC_RULE_TOPICS[1]
    if any(k in q_low for k in ("conflict of interest", "recus", "ethics", "nepotism", "board overlap", "financial interest")):
        return CIVIC_RULE_TOPICS[2]
    if any(k in q_low for k in ("bid", "bidding", "procurement", "sole source", "no-bid", "rfp", "vendor", "contract splitting", "change order")):
        return CIVIC_RULE_TOPICS[3]
    if any(k in q_low for k in ("sop", "policy", "retention", "ordinance", "resolution gap", "instrument gap", "audit", "rights", "entitled", "advocate")):
        return CIVIC_RULE_TOPICS[4] if any(k in q_low for k in ("retention", "ordinance", "gap", "audit")) else CIVIC_RULE_TOPICS[0]
    return None


def answer_rules_question(question: str, state_code: str = "AR") -> dict[str, Any] | None:
    """Return a plain-English breakdown for a civic rules / SOP / public-records rights question, or None."""
    q_low = (question or "").lower()
    topic = _match_topic(q_low)
    if topic is None:
        return None
    foia = us_portals.foia_law_for(state_code or "AR")
    return {
        "query": question,
        "mode": "civic-rules",
        "breakdown": {
            "title": f"{topic['title']} ({foia.get('code', state_code or 'AR')})",
            "kind": "civic-rules",
            "headline": f"{topic['summary']} ({foia.get('law', '')}: {foia.get('note', '')})",
            "who": "Public bodies, elected officials, clerks, boards, and custodians — and citizens exercising public-records or open-meeting rights.",
            "what": [
                "Expected agency SOP / legal standard:",
                *[f"• {item}" for item in topic["what_officials_must_do"]],
                "Common record signs to check:",
                *[f"• {item}" for item in topic["what_to_look_for"]],
            ],
            "when": f"Applicable statute reference: {foia.get('law', '')} ({foia.get('note', '')}).",
            "where": "Rules & Official SOPs page (`rules.html`), FOIA Queue (`requests.html`), and 50-State Portals (`start.html`).",
            "why_it_matters": DISCLAIMER,
            "innocent_explanations": "Procedural mistakes, clerical numbering typos, or delayed uploads happen in busy clerk offices — checking the written policy and underlying record verifies whether an issue is clerical or systemic.",
            "questions_to_ask": topic["sample_questions"],
            "how_to_verify": " ".join(topic["how_citizens_can_verify"]),
            "sources": [],
        },
    }
