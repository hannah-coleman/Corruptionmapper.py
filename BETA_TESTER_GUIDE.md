# Signal Ledger — Pre-Release Beta Tester Guide

Welcome to the pre-release beta of **Signal Ledger**, a local-first public-records accountability and cross-reference workbench.

Everything in this package runs **100% locally on your own computer (`127.0.0.1`)**. Nothing you search, upload, or annotate is sent to any cloud server. Every extracted fact is tied to a SHA-256 cryptographic hash of an official public record.

---

## v0.1.0-beta Scope: What Is Deterministic vs. Experimental

Signal Ledger separates **provable provenance** from **automated lead discovery** so you can judge the architecture fairly during beta testing:

1. **Deterministic & Verified (Production Core):**
   - **SHA-256 Cryptographic Provenance & Append-Only Audit Log:** Every captured PDF, HTML page, CSV, and XML filing is hashed byte-for-byte on capture and served locally via `Open preserved copy`.
   - **Normalized SQLite Ledger (`ledger.sqlite`):** Structured XML/CSV/JSON ingestion from the IRS Business Master File (`eo_ar.csv`), IRS Form 990 Part VII Officer/Director/Contractor schedules, FDIC BankFind, and USAspending.gov.
   - **Abstention-Aware Roll-Call & Cohort Math:** Separates `yes`, `no`, `abstain`, `recused`, and `absent` votes and reconciles aggregate cohort tables deterministically.
2. **Intentionally Experimental (`v0.1` Heuristics — Always Verify Against the Original File):**
   - **OCR-Heavy Scanned Municipal PDFs:** Some older or scanned council packets have degraded OCR layers or non-standard layouts. Signal Ledger tags OCR-derived items and requires human verification against the preserved page image before a lead is treated as confirmed.
   - **Automated Discrepancy & Metadata Heuristics:** When an agenda property is not repeated verbatim in the minutes, or a PDF shows a post-creation `ModDate` edit, the engine surfaces it as a **lead to rule out** (alongside innocent explanations), never an automatic finding of wrongdoing.

---

## 1. Launch in 10 Seconds (No Coding Required)

1. **Unzip** `signal-ledger-beta.zip` to any folder on your computer.
2. **Start the app:**
   - **Mac:** Double-click **`Start_Mac.command`** (or open Terminal in this folder and run `python3 run_local.py --open`).
     *(Tip: If macOS Gatekeeper asks to confirm opening a script, right-click `Start_Mac.command` -> **Open**).*
   - **Windows:** Double-click **`Start_Windows.bat`** (requires Python 3 installed from [python.org](https://www.python.org/)).
   - **Linux / Terminal:** Run `python3 run_local.py --open`
3. Your browser will open **`http://127.0.0.1:8000/start.html`**.

---

## 2. What Is Pre-Loaded (Starter Pack Reference Casefile)

Signal Ledger is a **universal** public-records verification tool—you can plug in any U.S. city, county, FIPS code, or your own local PDFs/CSVs. To let you test everything immediately without starting from an empty screen, this beta package ships with a working **Paragould & Greene County, Arkansas** starter pack (`511` preserved public records, `26,786` entities, `11,412` role connections):

- **Investigator Command Center (`start.html`):**
  - **Active Investigation Threads & Interactive Network Schematic:** Visualizes board/authority overlaps across municipal offices, economic development boards, hospital boards, banks, and funds.
  - **5-Tier People, Authority & Entity Reverse-Search:** Search by any person's name, board/entity, title, street address, or EIN to see every public role they hold across agencies and nonprofits.
  - **Accountability & Metadata Scanner:** Flags agendas missing published minutes, late/post-dated PDF edits, unlinked PDF crumbs (ordinances, resolutions, dollar amounts, parcel IDs), and mathematical cohort discrepancies.
  - **Arkansas FOIA Request Queue:** Ready-to-send, statute-cited (`Ark. Code Ann. § 25-19-105`) public-records request drafts generated directly from gaps in the record.
- **SQLite Ledger Search (`ledger.html`):**
  - Search across `26,786` normalized entities (`person`, `nonprofit`, `church`, `bank`, `government`, `vendor`), `68` IRS Form 990 XML officer/director/contractor schedules, `18` FDIC bank records, `135` local tax-exempt organizations, and `35` local churches.
- **Professional Case Workbench (`index.html`):**
  - **Clickable Evidence Index:** Every row has **`Open preserved copy`** (views the local PDF/HTML/XML/CSV snapshot right in your browser), **`Open live URL`**, and **`Extract / review facts`**.

---

## 3. How to Use Signal Ledger for Your Own Investigation

You can test the tool on your own records or your own town/agency in three ways:

### A. Drop In Your Own PDFs, Minutes, Audits, or Agendas
1. Copy any public PDFs, HTML pages, CSVs, or XML filings into `evidence/raw/`.
2. In your terminal (or via the UI **Rebuild Ledger** button on `ledger.html`), run:
   ```bash
   python3 autopopulate.py --evidence-dir evidence
   ```
3. Signal Ledger will automatically classify the documents, extract PDF author/modification metadata, flag missing minutes or number discrepancies, parse names/roles/dollar amounts, and update the SQLite Ledger.

### B. Pull Public Nonprofits, Churches, IRS 990 Boards, Banks & Federal Grants for Another Town
To pivot or expand the collector to another Arkansas city or ZIP code:
1. Edit `evidence/scope.json` with the city names and ZIP codes you are investigating, for example:
   ```json
   {
     "cities": ["JONESBORO", "PARAGOULD"],
     "zips": ["72401", "72450"]
   }
   ```
2. Run the open-data collector and ledger builder:
   ```bash
   python3 open_data.py --evidence-dir evidence --city "Jonesboro" --county "Craighead County" --zip "72401"
   python3 irs990_officers.py --evidence-dir evidence
   python3 autopopulate.py --evidence-dir evidence
   ```

### C. Start a Fresh, Separate Casefile from Scratch
If you want a brand-new blank workspace without the Paragould/Greene County records:
```bash
python3 run_local.py --casefile my-town/casefile.json --database my-town/signal-ledger.sqlite --new-case "My County Investigation" --places "My City, My County, AR" --open
```

---

## 4. What We Want Your Feedback On

As you test Signal Ledger on real questions, let us know:
1. **Connections & Overlaps:** Did the reverse-search or SQLite Ledger surface a board overlap, shared PO Box, bank tie, or contractor link you hadn't seen before?
2. **Missing Links / False Positives:** Did you search for an official, vendor, church, or nonprofit where a connection was missed or noisy text got through?
3. **Clickable Evidence & FOIA Drafts:** Were you able to click straight from a claim or discrepancy flag into the preserved PDF/XML proof and understand why it was flagged?
4. **Wishlist Data Sources:** Which local/state public record source (e.g., county assessor parcels, campaign finance, state procurement, court dockets) would give you the most leverage next?
