# Signal Ledger — Investigation Roadmap & Two-App Architecture

## 1. Two Separated Products (Public Accountability vs. Personal Legal Prep)

| Dimension | **App 1: Signal Ledger (This Repo)** | **App 2: Personal Case Binder (Future Standalone App)** |
| --- | --- | --- |
| **Core Mission** | Cross-tier public accountability & record discrepancy mapping across municipalities, counties, state agencies, nonprofits, contractors, banks, and federal grants. | Private, client-owned legal & medical evidence organizer built to prepare clean chronologies and exhibit packets for an attorney. |
| **Data Scope** | Official public records, meeting agendas & minutes, public directories, procurement bids, IRS Form 990s, USAspending grants, public statements, and aggregate cohort counts. | Private medical charts, workplace emails/reviews, personal journals, CPS/court filings involving private individuals or minors, and privileged client notes. |
| **Privacy & Defamation Model** | Local loopback server (`127.0.0.1`), `public` vs. `restricted` lane separation, hard block on minor/juvenile queries, zero accusations of intent or guilt — only source-pinned discrepancies and innocent explanations. | Encrypted/local-only vault designed strictly for confidential attorney-client review with automatic PII redaction and Bates-numbered PDF export. |
| **Outputs** | Cross-tier entity maps, roll-call & motion patterns, PDF metadata crumb trails, interactive network graphs, Markdown lead packets, and ready-to-send state/federal FOIA drafts. | Chronological timeline by incident, witness/provider index, contradiction tables against personal records, and litigation-ready exhibit binders. |

---

## 2. The 5-Tier Public Accountability Workflow in Signal Ledger

1. **Local Tier (`local`):** City Council agendas vs. minutes, roll-call tallies vs. announced votes, missing minutes, ordinance sequence gaps, PDF `/Author` & `ModDate` crumbs, staff directory listings, and local code enforcement condemnation agendas.
2. **County Tier (`county`):** Quorum Court minutes, county elected officials, legislative audits, annual financial reports, county bids/grants, coroner & sheriff policy records, and assessor parcel ownership cross-checks.
3. **State Tier (`state`):** Arkansas Legislative Audit (`arklegaudit.gov`), Transparency.Arkansas.gov checkbook/vendor payments, Arkansas Ethics Commission Statements of Financial Interest (`arkansasethics.com`), Secretary of State corporate/registered-agent filings (via targeted manual lookup & saved PDFs), and Arkansas CourtConnect party searches.
4. **Federal Tier (`federal`):** ProPublica Nonprofit Explorer (IRS Form 990 revenue, assets, officer compensation, shared PO Boxes/suites) and USAspending.gov (prime contracts, grants, sub-awards).
5. **National / Global Tier (`national-global`):** SEC EDGAR bond/corporate disclosures and Library of Congress historical newspaper archives to establish multi-year patterns of practice.

---

## 3. Working the 4 Active Investigative Threads Step-by-Step

1. **Inspect the Cross-Tier Schematic (`/start.html#threads-graph`):**
   - Click any node in the SVG network graph to highlight connected officials, council members, depository banks, shared-address nonprofits, condemned properties, and federal award recipients.
2. **Audit Every Lead Against the Original PDF (`/start.html#leads`):**
   - Remember OCR reads can drop or misread digits/names. Open each source PDF link, compare the roll call / passage directly against the page image, and record a verification check (`Matches`, `Record differs`, or `Not supported`).
3. **Cross-Reference People & Entities Across Gated Portals (`/start.html#people-db`):**
   - Use the built-in 5-tier lookup cards (`Arkansas CourtConnect`, `Secretary of State`, `Ethics Commission`, `Transparency.Arkansas.gov`) to lawfully query specific adult officials, registered agents, LLC owners, or nonprofits by name, upload any downloaded public filing via **Add your own record**, and click **Re-index**.
4. **Send & Track Targeted FOIA / Public Records Requests (`/requests.html`):**
   - Open the pre-drafted FOIA queue generated for all active threads, review/edit each request, copy or send it from your own email to the records custodian, and log your **Date sent** to start the statutory 3-working-day (Arkansas FOIA) deadline countdown.
