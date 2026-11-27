# Corruption Mapper

*Experimental OSINT collection, structural auditing, and data governance framework.*

## Overview

Corruption Mapper is a modular Python and JavaScript application engineered for public-record ingestion, cross-hierarchy structural auditing, discrepancy detection, and provenance-backed evidence mapping. It is built to trace public records and institutional connections across all levels of government and oversight—from **local** and **county** bodies through **state** agencies up to **federal**, **national**, and **global** funding and corporate networks—connecting sectors such as municipal governance, law enforcement and courts, medical/healthcare and child welfare, workplace/layoff records, and corporate/property filings, as well as thematic public databases (cold cases and specific genres of public corruption or administrative failure).

## Project Status

🚧 **Active development, under line-by-line review.** Core collectors, search, verification, and discrepancy-mapping features work and are covered by an automated test suite. The code was written with an AI coding assistant under my direction (requirements, design rules, testing and review are mine). I am reading and checking each module myself, so expect changes. It is a personal tool and is not offered for use by others yet.

**Architectural direction:** Corruption Mapper is focusing strictly on **public entities, public filings, and cross-institutional discrepancy mapping**. The individual/personal legal-prep workflow (organizing private personal files and recollections for an attorney via `/cases.html`) is slated to be split into a separate standalone application so this codebase remains dedicated to public-record investigations and public case databases.

**What I decided and checked:** every claim must cite a saved record; wording stays neutral (records are compared, intent and guilt are never asserted); recollections are shown as given, not as established; private individuals are redacted in exports; nothing is sent or filed automatically; case data stays local and is blocked from commits by a pre-commit guard.

This is a research workspace, not a law-enforcement system or a finding that wrongdoing occurred. Treat leads as unverified, preserve source material, document contrary evidence and alternative explanations, and have consequential conclusions reviewed by qualified people.

### `v0.1.0-beta` Scope: Deterministic Core vs. Experimental Heuristics

* **Deterministic Core (Production-Ready):**
  * **SHA-256 Provenance & Append-Only Audit Chain:** Every captured file is hashed on ingest, stored locally, and served directly from `evidence/` via `/api/evidence-file`.
  * **Normalized SQLite Entity & Role Ledger (`ledger.sqlite`):** Structured XML, CSV, and JSON parsing for IRS Form 990 Part VII officers/directors/contractors, IRS Business Master File (`eo_ar.csv`), FDIC BankFind, and USAspending.gov.
  * **Abstention-Aware Roll-Call & Cohort Math:** Separates `yes`, `no`, `abstain`, `recused`, and `absent` votes and reconciles aggregate cohort tables deterministically.
* **Intentionally Experimental (`v0.1` Lead Generators — Verify Against Original File):**
  * **OCR on Scanned Municipal PDFs:** Degraded or multi-column scanned council packets can produce imperfect OCR text. Every OCR-derived flag is labeled and remains unverified until checked against the preserved page image.
  * **Automated Discrepancy & Metadata Heuristics:** Missing agenda-to-minutes address repetitions and PDF `ModDate` checks are automated cues to rule out innocent explanations or file a public-records request—never automatic conclusions.

## Core Components

* **Ingestion & Collectors:** Automated pipelines designed to gather and catalog public records across local, county, state, and federal/national public sources.
* **Audit & Discrepancy Engines:** Validation workflows executing compliance checks, cross-document comparison, and anomaly detection across records.
* **Cross-Hierarchy & Sector Mapping:** Tools to connect public institutions and filings across sectors (city/county government, law enforcement and court dockets, medical/healthcare and child-welfare oversight, workplace and layoff logs, property/condemnation records, and federal grant/contract flows) and organize thematic public databases (such as cold cases and specific corruption genres).
* **Question-driven research:** Lead reports suggest follow-up questions from open record discrepancies. “Ask the records” searches captured public pages and lets you save a question to the research ledger; matches are evidence leads, not generated answers. Historical Archive Discovery searches the public Arkansas State Archives Digital Archives CONTENTdm collections and digitized U.S. newspaper OCR in the Library of Congress Chronicling America API, preserves matching text with provenance, then indexes it for cross-reference. This does not search every archive; other catalogs and inaccessible collections are listed as coverage gaps.
* **Accountability matrix:** Public, open discrepancy leads show their comparison basis, fact-review status, source-independence limits, values, page references, passages and hashes when recorded. HTTP(S) references link to the original source; a link does not guarantee that the source remains available or that two records describe the same item. Missing details are shown as not recorded.
* **Structured Facts:** Dates, amounts, and vote tallies are extracted from preserved documents by deterministic rules, pinned to their exact passage and source hash, and confirmed or rejected by a named reviewer. Only confirmed facts feed the comparison and hypothesis engines. Your own uploads are restricted by default; run `python3 server.py --allow-protected` locally to review them.
* **Entity ledger:** A rebuildable local SQLite index connects organizations, people, roles, addresses, public profiles, and evidence mentions. IRS Form 990 XML preserved under `evidence/irs990/` is parsed into source-backed officers, contractors, and related-party records. The guided collection workflow discovers up to 25 nonprofits from the selected city/state search and fetches up to two recent 990-series filings per organization; this is a bounded lead search, not complete coverage. Rebuilding the ledger itself is offline: run `python3 ledger_db.py`.
* **Text and CSV captures:** Collected plain-text and CSV responses are searchable and eligible for proposed fact extraction even when the saved file has a `.bin` extension. CSV is treated as flattened text, not a structured table: verify any proposed fact against the original rows and columns. This does not guarantee complete dataset coverage.
* **Governance:** Responsible-use rules, a pre-commit guard that blocks case data, and an append-only audit log (see below).

## Tech Stack

* **Backend:** Python 3, SQLite, Custom Audit Engines
* **Frontend:** JavaScript, HTML5, CSS3
* **Testing:** Pytest suite (`tests/`)

## Responsible use

- **Keep case data local.** Names, evidence, notes and maps live in `evidence/` and `.private-terms.txt`, which are git-ignored. Run `python3 scripts/check_no_case_data.py --install` to add a pre-commit check that blocks case files and any term you list in `.private-terms.txt`. Never publish case data to a public repository.
- **Leads, not findings.** The app reports where public records disagree. It does not determine intent or wrongdoing, and it does not infer family, religious, or social relationships.
- **Use lawful sources only.** Follow each source's terms, robots rules and Arkansas law. Do not bypass access controls. Use records requests for anything not public.
- **Be careful with people.** Private individuals deserve privacy; focus on official acts and public filings. Check names against a second identifier before linking anyone. Get legal advice before sharing results, especially if you are a party to a legal matter.
- **No warranty.** This software is provided as described in the [LICENSE](LICENSE) and is not legal advice.

## Local Execution

Keep real case data on your own computer for now. This application has no user sign-in, encryption at rest, or per-user access controls; do not deploy it to a public host or expose its local server to your network.

```bash
git clone https://github.com/hannah-coleman/Corruptionmapper.py.git
cd Corruptionmapper.py
python3 -m pip install -r requirements.txt
python3 run_local.py --demo                                                      # launch with synthetic beta demo dataset (zero real PII)
python3 run_local.py --new-case "My case title" --places "Town, County, State"   # or create an empty evidence/casefile.json for a new review
python3 run_local.py            # every later run: uses evidence/casefile.json and a local SQLite index
```

Each person runs their own copy with their own `evidence/` folder; nothing is shared between copies.

Open the printed `http://127.0.0.1:...` address in your browser. Stop the app with Ctrl-C. The server binds to loopback only. The launcher finds project assets and default data paths even if started from another directory.

By default, restricted, counsel-protected, and unlabeled records are hidden. To review them in your local session, stop the app and explicitly restart:

```bash
python3 run_local.py --allow-protected
```

Anyone or any software running under your computer account may be able to access local files or the loopback app; this option is not a substitute for authentication. Keep the casefile and evidence directory private and backed up. Do not put originals in Git, email, or a public demo.

Turn open leads into action with `python3 lead_actions.py`. For explicitly identified Paragould, Arkansas cases, it queues neutral draft records requests (never sent automatically) in `evidence/requests.json` and writes `evidence/verification-checklist.md` for sources that block automated access, such as the Secretary of State business search. Indexing and collection no longer queue request drafts on their own; the guided home screen provides a separate draft action. Review drafts and their factual basis before submitting. Search restricted-automation sources by hand, save the result with *Preserve local file*, and confirm identity before linking any name.

On the **Automated Collection Audit** screen, set a city, state code, county, county FIPS code, and date range, then run **Run collection and analysis**. The background pipeline collects the configured approved public URLs and connected open-data sources, including USAspending, IRS nonprofit registry/filings, ProPublica Nonprofit Explorer, and FDIC. It preserves responses and source hashes, then indexes, extracts proposed facts, compares records, and rebuilds the entity ledger. The API searches use the selected place. The approved URL list in `targets.txt` is currently Arkansas-specific and must be reviewed/updated for a different jurisdiction. The FIPS field is the three-digit county portion used by USAspending; verify it for the selected county, or leave it blank to skip that connector. The FEC individual-contribution connector is opt-in because it contains donor names and amounts, and also requires a researcher-provided `FEC_API_KEY`. Credentials are not stored in evidence.

The date range applies to USAspending, not uniformly to every source: some provide current snapshots or a bounded set of filing years and FEC cycles. Results are limited and incomplete, not an exhaustive search. Verify each source's coverage, access terms and jurisdiction. No requests are submitted automatically.

Some IRS bulk ZIP files use compression methods unsupported by Python's standard library, including Deflate64 (method 9). Affected filings are reported as skipped; other filings in the same archive continue. Use an authorized public download with a compatible archive tool if you need a skipped filing.

The collection audit shows recent open-data API search attempts. The local `evidence/api-search-history.jsonl` records the sanitized request URL, time, response hash, available result and pagination counts, and the exact USAspending POST body and its hash. FEC API keys are omitted. Search terms remain in this local history, so protect it as case data. A received-response entry is not itself proof the response was retained or that all results were collected; match its hash to a capture in `api-manifest.jsonl` and check pagination and coverage. Searches made before this feature cannot be reconstructed, and the log currently covers the open-data API collector, not every archive or web collection workflow.

Third-party research products are supported only through their documented, terms-permitted APIs or user-supplied exports. The pipeline does not automate account sign-in, bypass paywalls or access controls, or scrape a service merely because a record can be viewed there. Sources marked manual-only or terms-review-required stay in the coverage report for a researcher to handle lawfully.

The source catalog also lists general manual research routes for state business registries, procurement, courts, news archives, and oversight reports. These are starting points, not connected nationwide searches or legal determinations; identify the correct jurisdiction and check its access and reuse rules. The **Chronology** view lists public statements entered in Collection Audit with stored comparison leads, source passages and possible explanations. The current comparisons check selected amounts, identifiers, categorical wording and date proximity; they do not prove a contradiction, motive or wrongdoing, and are not an exhaustive semantic comparison. Run **Index and compare collected pages** to refresh the leads, and check each quote against its original source. Public statement comparisons use explicitly public facts only.

Verify each lead against the original page with `POST /api/discrepancies/<id>/verify` (method, result, reviewer, note, page). A lead counts as verified only if a person recorded the check, and the check is voided if the extracted text later changes. `python3 lead_packet.py` writes `evidence/lead-packet.md` and `.json`: leads grouped by verification level, each with source URL, capture date, SHA-256 (re-hashed at build time), the quoted passage, innocent explanations and next step, plus the request log and an up-front statement of limits. Leads not marked public are left out.

Open `http://127.0.0.1:8000/start.html` for the guided home screen: status, the lead verification panel, the place map (`/map.html`) and the layoff log (`/layoffs.html`). The layoff log checks timing and count patterns (short notice, repeated small cuts, reposted positions, headcount vs. logged layoffs) from records you enter; it cannot show who was chosen or why. Layoff and map data are stored in git-ignored files under `evidence/`.

**Adding your own records.** On the home screen, *Add your own record* saves a file with a SHA-256 and timestamp. If you mark it a public record (PDF, HTML or plain text), it is indexed and compared with everything else; anything not marked public is preserved but never indexed or compared. Indexing and comparison run in one background worker (`jobs.py`) so long runs never block the page or overlap; the home screen shows progress. Scanned PDFs and images (png, jpg, tiff) are read by local OCR on macOS (Apple Vision; nothing leaves the computer); on other systems they need to be transcribed by hand. OCR text is marked as such and every lead built from it stays unverified until you check it against the page image. Word (.docx) and Excel (.xlsx) files are read directly (formulas are not evaluated; older .doc/.xls must be saved as the newer format).

For development:

```bash
python3 -m pytest -q          # run the test suite
```

## Security Posture

The local server is designed to be safe by default. These controls are implemented and covered by tests (`tests/test_server_security.py`, `tests/test_web_security.py`):

* Binds to loopback only; rejects unexpected `Host` headers (DNS rebinding).
* State-changing requests must be same-origin and carry an `X-Signal-Ledger` header (cross-site request protection).
* Static files are served from an explicit allowlist only (no path traversal).
* Request bodies are size-limited; uploads are parsed without the deprecated `cgi` module.
* Web-triggered collection is limited to hosts in `targets.txt` / `source_registry.json`; the collector refuses non-public addresses and validates every redirect (SSRF protection).
* Restricted, counsel-protected, and unlabeled evidence is withheld from the API by default. The local launcher requires `--allow-protected` to expose it.

Known limitations: no user authentication or per-user access control, no encryption at rest, and the audit log is tamper-evident but not externally anchored. Case data lives in `evidence/` and `backups/`, which are git-ignored and must never be committed. “Government-grade” certification or compliance is not claimed.


## Case review (neutral record comparison)

> **Note on scope:** The personal/client legal-prep parts of `/cases.html` (organizing private records and personal recollections for an attorney) are planned to move into a separate standalone application, keeping Corruption Mapper dedicated to public records, public entities, cold cases, and public corruption tracks.

`/cases.html` lets you enter the records for a case (reports, booking records, policies or SOPs, news or public statements, and a person's recollection), each with its source. It shows a timeline, labelled values that differ between records (times, charge, statute, location, people present), each policy requirement beside the record passages that use the same terms, and wording features (indirect phrasing, actions with no named actor).

- It never says which record is accurate, why records differ, or whether anyone broke a rule or law. Recollections are shown as given, not as established. Policies are shown beside records for a reviewer or attorney to weigh.
- Reports replace private individuals with codes (Person-A) unless they are marked as having agreed to be named. People acting in an official role keep their names. The screen view on your own computer is not redacted; exports are. Check any export before sharing it.
- The cross-case view lists officials who appear in two or more entered cases. Counts come from self-selected entries, are not rates, and say nothing about conduct.
- Attorney-packet controls and public server endpoints have been removed from this app. Existing case data and packet implementation files remain untouched for a possible future local-first personal app.
- "Ask an agency for its policies" queues an unsent FOIA draft in the request queue.
- Entries are stored in `evidence/case-review.json`, which is git-ignored and blocked by the commit guard.
- This is a records-organizing tool, not legal advice. If it is used for other people's cases, get a lawyer to review your client terms, confidentiality and data handling first.

## Accountability matrix and unknowns

The **Accountability matrix** lists explicitly public, open comparison leads with source passages, alternative explanations, questions and possible custodians. A registry host match is a candidate, not proof of the correct custodian; confirm the agency and applicable law before using a draft. Linked request details appear only when the request is explicitly public. A lead is not a finding of wrongdoing, and this tool does not give legal advice. Contact an appropriate oversight body or participate in public meetings only after verifying the relevant process.

The bundled `casefile.example.json` is illustrative, not verified evidence. New casefiles start with empty sample-dependent lists and unknown scope dates (`null`); unknowns should remain unknown until supported by records. Different URLs or hashes do not establish independent sourcing. Legacy independence labels are shown as unverified. The older Paragould-specific thread templates and draft queue are unavailable unless the local casefile explicitly names both Paragould and Arkansas; review all drafts and fill in the relevant period before sending.
