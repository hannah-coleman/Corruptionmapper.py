# Legal Notice, Disclaimers & Terms of Responsible Use

*Please read this notice carefully before running, testing, modifying, or sharing outputs from Signal Ledger / Corruption Mapper ("the Software").*

---

## 1. Software License & "AS IS" Warranty Disclaimer

The Software is licensed under the [MIT License](LICENSE) (`Copyright (c) 2026 Hannah Coleman`).

> **THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.** In no event shall the author or copyright holder be liable for any claim, damages, or other liability arising from, out of, or in connection with the Software, its automated outputs, or the use or sharing of any reports generated with it.

---

## 2. Not Legal Advice; No Attorney-Client Relationship

The Software is an open-source, local-first public-records organization and cross-referencing workbench.
- Nothing in the Software—including its discrepancy flags, 5W1H breakdowns, "Questions to Ask" prompts, or Freedom of Information Act (FOIA) request templates—constitutes legal advice, a legal opinion, or an official audit finding.
- Using the Software does not create an attorney-client, investigator-client, or fiduciary relationship.
- Always consult a qualified attorney licensed in your jurisdiction before publishing allegations, filing formal complaints, or relying on research outputs in any legal proceeding.

---

## 3. Defamation, False Light & "Leads, Not Findings" Guardrail

1. **Automated Discrepancies Are Questions, Not Conclusions:**
   - The Software compares public documents (such as municipal agendas, meeting minutes, staff directories, IRS Form 990 filings, FDIC bank registries, and federal grant disclosures) using deterministic rules and experimental text/OCR heuristics.
   - When two records differ, when an agenda item is not repeated verbatim in published minutes, when a PDF shows a later modification timestamp, or when an official appears on multiple boards, the Software flags a **research lead to verify**—**never** a finding of wrongdoing, illegality, corruption, bad faith, or intent.
2. **Innocent Explanations Must Be Considered First:**
   - Routine administrative practices (such as unpaid ex-officio service on civic/nonprofit boards, cost-sharing PO Boxes between chambers and development corporations, biweekly minutes approval cycles, batch PDF archiving, or tabled agenda items) frequently explain patterns in public records.
3. **Name Matches Are Not Confirmed Identities:**
   - Where the SQLite Ledger (`ledger.sqlite`) or Reverse-Search links records sharing a first and last name, it records a **name string match only**. More than one person in a city or state can share the same name. Users must independently confirm identity using a middle name, business address, EIN, or official disclosure before treating two records as the same individual.
4. **OCR & Heuristic Limitations (`v0.1.0-beta`):**
   - Optical Character Recognition (OCR) on scanned PDFs and automated regex extraction can misread characters, numbers, or layout columns. Every lead must be checked by a human reviewer against the preserved original file (`Open preserved copy`) or a certified copy from the official records custodian before being shared externally.

---

## 4. Public-Record Provenance & Fair Report Context

- All pre-populated records in the beta workspace are unmodified captures or structured indexes of publicly available government and registry filings (including the IRS Exempt Organizations Business Master File, IRS Form 990 e-file XMLs, FDIC BankFind API, USAspending.gov API, and public Arkansas municipal/county web pages).
- Every record is pinned to its original source URL, capture timestamp, and SHA-256 cryptographic hash so that any user or reviewer can inspect the exact underlying public document in full context.

---

## 5. Lawful Collection & Access-Control Compliance (CFAA / Terms of Service)

The Software is engineered to operate strictly within lawful public-access boundaries:
1. **No Circumvention of Access Controls:** The collector checks and honors `robots.txt` rules, rate-limits requests, refuses non-public network addresses, and never bypasses authentication, logins, paywalls, CAPTCHAs, or anti-bot firewalls (`HTTP 403`).
2. **User Responsibility:** Users must not modify or use the Software to scrape restricted portals in violation of applicable law or website terms of service. Where an official portal blocks automated scripts, users must use lawful manual lookup routes or submit a formal public-records request (e.g., under the Arkansas Freedom of Information Act, `Ark. Code Ann. § 25-19-105`).

---

## 6. Privacy & Protection of Minors

1. **Minors & Juveniles:** The Software blocks search queries targeting minors or juveniles. Users must never upload, index, or publish personally identifiable information (PII) of minors.
2. **Private Individuals:** Keep research focused on official government acts, public funds, tax-exempt organizations, and public filings. Do not publish private home addresses, personal phone numbers, or unredacted private case files to public repositories.
3. **Local-Only Operation:** The local server binds exclusively to `127.0.0.1` (loopback on the user's own computer) with no multi-user authentication or encryption at rest. Do not expose the local server port to the public internet or a shared network.

---

## 7. 50-State Adult Personal-Safety & Public Background Check Guidelines (FCRA Notice)

Signal Ledger includes clickable links to official federal and 50-state public portals (including state courts, state bars, Secretaries of State, NSOPW, Federal BOP, and VINELink) so adults can verify who they are dealing with in business, civic life, or personal safety:

1. **Not a Consumer Reporting Agency (FCRA Compliance):** Signal Ledger is **not** a "consumer reporting agency" and its outputs are **not** a "consumer report" under the Fair Credit Reporting Act (`15 U.S.C. § 1681 et seq.`). You must **not** use this Software to make decisions about employment, tenant/housing screening, credit, or insurance.
2. **Adults Only:** Never search, upload, or index records targeting minors or juveniles.
3. **Confirm Identity Before Acting:** Many adults share the same first and last name. Never assume a court docket, registry entry, or news item belongs to a specific individual without verifying a second identifier (middle name, approximate age/DOB, city/state, license number, or official photo).
4. **Follow Each State Portal's Terms:** Automated scraping of state court and registry portals is disabled; use the clickable manual links in your own browser in accordance with each state's public-access rules.

