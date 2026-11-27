#!/usr/bin/env python3
"""Generate a 100% synthetic, zero-PII beta demo workspace and optional shareable tester ZIP.

Every person, organization, EIN, parcel, bank, church, and document in this generator is fictional
("City of Riverdale, Oak County"). Beta testers can run `python3 run_local.py --demo` to explore all
screens (Command Center, Active Investigation Threads, Network Schematic, Ledger Search, People &
Entity Reverse-Search, Entity & Place Map, Accountability/Metadata Scanner, and FOIA Queue) with
realistic synthetic records.

Safety rule: `seed_beta_demo` refuses to overwrite a non-demo `evidence/` directory so real local
research is never touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import accountability_tracker
import autopopulate
import run_local

PROJECT_ROOT = Path(__file__).resolve().parent


def _make_pdf(text: str, author: str = "Robin Brooks", creation: str = "D:20260710090000", mod: str = "D:20260710090500") -> bytes:
    safe_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 11 Tf 36 740 Td ({safe_text}) Tj ET".encode("utf-8")
    info = f"<< /Author ({author}) /CreationDate ({creation}) /ModDate ({mod}) /Producer (Riverdale Clerk PDF) >>".encode("utf-8")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        info,
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)
    return out


DEMO_BMF = (
    "EIN,NAME,ICO,STREET,CITY,STATE,ZIP,GROUP,SUBSECTION,AFFILIATION,CLASSIFICATION,RULING,DEDUCTIBILITY,FOUNDATION,ACTIVITY,ORGANIZATION,STATUS,TAX_PERIOD,ASSET_CD,INCOME_CD,FILING_REQ_CD,PF_FILING_REQ_CD,ACCT_PD,ASSET_AMT,INCOME_AMT,REVENUE_AMT,NTEE_CD,SORT_NAME\n"
    "111000111,RIVERDALE CHAMBER OF COMMERCE,% CASEY MONROE,PO BOX 124,RIVERDALE,AR,72450-0124,0000,06,3,0000,198203,1,15,000,1,01,202412,5,5,01,0,12,680000,540000,540000,S20,\n"
    "111000222,ECONOMIC DEVELOPMENT CORP OF RIVERDALE,% CASEY MONROE,PO BOX 124,RIVERDALE,AR,72450-0124,0000,03,3,0000,198806,1,15,000,1,01,202412,7,6,01,0,12,6900000,1620000,1620000,J20,\n"
    "111000333,RIVERDALE CHAMBER FOUNDATION,% CASEY MONROE,P.O. BOX 124,RIVERDALE,AR,72450-0124,0000,03,3,0000,201504,1,15,000,1,01,202412,3,3,02,0,12,120000,45000,45000,T20,\n"
    "111000444,OAK COUNTY MEDICAL CENTER CORPORATION,,900 W KINGSHIGHWAY,RIVERDALE,AR,72450-0900,0000,03,3,0000,197501,1,12,000,1,01,202412,9,9,01,0,12,48000000,32000000,32000000,E22,\n"
    "111000555,OAK COUNTY MEDICAL FOUNDATION INC,,900 W KINGSHIGHWAY,RIVERDALE,AR,72450-0900,0000,03,3,0000,199401,1,15,000,1,01,202412,6,5,01,0,12,2400000,410000,410000,E02,\n"
    "111000666,OAK COUNTY COMMUNITY FUND INC,% CAMERON REED,414 W COURT ST,RIVERDALE,AR,72450-0414,0000,03,3,0000,200405,1,15,000,1,01,202412,4,4,01,0,12,310000,185000,185000,T30,\n"
    "111000777,RIVERDALE HOUSING DEVELOPMENT CORP,% PARKER HAYES,612 CANAL ST,RIVERDALE,AR,72450-0612,0000,03,3,0000,200109,1,15,000,1,01,202412,6,5,01,0,12,1850000,490000,490000,L20,\n"
    "111000888,RIVERBEND APARTMENTS INC,% PARKER HAYES,612 CANAL ST,RIVERDALE,AR,72450-0612,0000,03,3,0000,200509,1,15,000,1,01,202412,6,5,01,0,12,1420000,380000,380000,L21,\n"
    "111000999,FIRST RIVERDALE COMMUNITY CHURCH,% PASTOR LEE MARSHALL,120 CHURCH ST,RIVERDALE,AR,72450-0120,0000,03,3,0000,196803,1,10,000,5,01,,0,0,06,0,06,,,,X20,\n"
)

DEMO_990_EDC = """<?xml version="1.0"?>
<Return xmlns="http://www.irs.gov/efile"><ReturnHeader><TaxYr>2024</TaxYr><TaxPeriodEndDt>2024-12-31</TaxPeriodEndDt><ReturnTypeCd>990</ReturnTypeCd>
<Filer><EIN>111000222</EIN><BusinessName><BusinessNameLine1Txt>Economic Development Corp of Riverdale</BusinessNameLine1Txt></BusinessName></Filer></ReturnHeader>
<ReturnData><IRS990>
<Form990PartVIISectionAGrp><PersonNm>JORDAN MERCER</PersonNm><TitleTxt>Chairman</TitleTxt><AverageHoursPerWeekRt>4.0</AverageHoursPerWeekRt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><OfficerInd>X</OfficerInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<Form990PartVIISectionAGrp><PersonNm>DANA GREEN</PersonNm><TitleTxt>Secretary/Treasurer</TitleTxt><AverageHoursPerWeekRt>4.0</AverageHoursPerWeekRt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><OfficerInd>X</OfficerInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<Form990PartVIISectionAGrp><PersonNm>CASEY MONROE</PersonNm><TitleTxt>Executive Director</TitleTxt><AverageHoursPerWeekRt>20.0</AverageHoursPerWeekRt><OfficerInd>X</OfficerInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<ContractorCompensationGrp><ContractorName><BusinessName><BusinessNameLine1Txt>Sample Infrastructure Group LLC</BusinessNameLine1Txt></BusinessName></ContractorName><ServicesDesc>Site engineering</ServicesDesc><CompensationAmt>185000</CompensationAmt></ContractorCompensationGrp>
</IRS990>
<IRS990ScheduleR><IdRelatedTaxExemptOrgGrp><RelatedOrganizationName><BusinessNameLine1Txt>Riverdale Chamber of Commerce</BusinessNameLine1Txt></RelatedOrganizationName></IdRelatedTaxExemptOrgGrp></IRS990ScheduleR>
</ReturnData></Return>"""

DEMO_990_MED = """<?xml version="1.0"?>
<Return xmlns="http://www.irs.gov/efile"><ReturnHeader><TaxYr>2024</TaxYr><TaxPeriodEndDt>2024-12-31</TaxPeriodEndDt><ReturnTypeCd>990</ReturnTypeCd>
<Filer><EIN>111000444</EIN><BusinessName><BusinessNameLine1Txt>Oak County Medical Center Corporation</BusinessNameLine1Txt></BusinessName></Filer></ReturnHeader>
<ReturnData><IRS990>
<Form990PartVIISectionAGrp><PersonNm>DANA GREEN</PersonNm><TitleTxt>Board Member</TitleTxt><AverageHoursPerWeekRt>2.0</AverageHoursPerWeekRt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<Form990PartVIISectionAGrp><PersonNm>JORDAN MERCER</PersonNm><TitleTxt>Board Member</TitleTxt><AverageHoursPerWeekRt>2.0</AverageHoursPerWeekRt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<ContractorCompensationGrp><ContractorName><BusinessName><BusinessNameLine1Txt>Valley Hospitalist Group LLC</BusinessNameLine1Txt></BusinessName></ContractorName><ServicesDesc>Hospitalist services</ServicesDesc><CompensationAmt>620000</CompensationAmt></ContractorCompensationGrp>
</IRS990></ReturnData></Return>"""

DEMO_990_FUND = """<?xml version="1.0"?>
<Return xmlns="http://www.irs.gov/efile"><ReturnHeader><TaxYr>2024</TaxYr><TaxPeriodEndDt>2024-12-31</TaxPeriodEndDt><ReturnTypeCd>990</ReturnTypeCd>
<Filer><EIN>111000666</EIN><BusinessName><BusinessNameLine1Txt>Oak County Community Fund Inc</BusinessNameLine1Txt></BusinessName></Filer></ReturnHeader>
<ReturnData><IRS990>
<Form990PartVIISectionAGrp><PersonNm>CAMERON REED</PersonNm><TitleTxt>President</TitleTxt><AverageHoursPerWeekRt>3.0</AverageHoursPerWeekRt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><OfficerInd>X</OfficerInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<Form990PartVIISectionAGrp><PersonNm>EVAN BLACK</PersonNm><TitleTxt>Board Member</TitleTxt><AverageHoursPerWeekRt>2.0</AverageHoursPerWeekRt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
</IRS990></ReturnData></Return>"""


def is_demo_directory(evidence_dir: Path) -> bool:
    casefile = evidence_dir / "casefile.json"
    if not casefile.exists():
        return True
    try:
        data = json.loads(casefile.read_text(encoding="utf-8"))
        return bool(data.get("demo")) or "Riverdale" in str(data.get("title", ""))
    except (OSError, json.JSONDecodeError):
        return False


def seed_beta_demo(evidence_dir: Path | str = "evidence-demo") -> dict:
    """Create a complete synthetic evidence directory and run the full ingestion + ledger pipeline."""
    base = Path(evidence_dir)
    if base.exists() and any(base.iterdir()) and not is_demo_directory(base):
        raise ValueError(
            f"Refusing to overwrite non-demo directory {base}. "
            "Pass a separate folder such as --evidence-dir evidence-demo."
        )

    raw_dir = base / "raw"
    api_dir = base / "api"
    irs_dir = base / "irs990"
    for stale in ("records.json", "facts.json", "discrepancy-flags.json", "profiles.json", "places.json", "requests.json", "search.sqlite", "ledger.sqlite", "signal-ledger.sqlite"):
        (base / stale).unlink(missing_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    api_dir.mkdir(parents=True, exist_ok=True)
    irs_dir.mkdir(parents=True, exist_ok=True)

    run_local.new_case(base / "casefile.json", "City of Riverdale & Oak County (Synthetic Beta Demo)", ["Riverdale", "Oak County", "Arkansas"])
    case = json.loads((base / "casefile.json").read_text(encoding="utf-8"))
    case["demo"] = True
    case["scope"]["start"] = "2025-01-01"
    (base / "casefile.json").write_text(json.dumps(case, indent=2), encoding="utf-8")
    (base / "scope.json").write_text(json.dumps({"cities": ["RIVERDALE"], "zips": ["72450"]}), encoding="utf-8")

    manifest_rows: list[dict] = []
    api_rows: list[dict] = []

    def add_capture(folder: Path, filename: str, body: bytes, url: str, content_type: str, family: str, target_list: list[dict]) -> None:
        path = folder / filename
        path.write_bytes(body)
        rel_path = f"evidence/{path.relative_to(base).as_posix()}" if base.name == "evidence-demo" else str(path)
        target_list.append({
            "status": "collected",
            "url": url,
            "raw_file": rel_path,
            "content_type": content_type,
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
            "source_family": family,
            "captured_at": "2026-08-25T12:00:00+00:00",
            "legal_basis": "Synthetic beta demo record (fictional data, zero PII).",
        })

    dir_html = """<html><body><h1>Riverdale Staff Directory</h1><ul>
      <li class="list-group-item"><a href="/m/directory/employee?eid=1">Dana Green</a><div class="d-sm-block d-none">Mayor</div>
        <ul class="departments"><li><a href="/m/directory/department?did=1">Mayor's Office</a></li></ul><a href="mailto:dgreen@riverdale.example.gov">Email</a><a href="tel:555-0101,">555-0101</a></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=2">Morgan Vance</a><div class="d-sm-block d-none">Treasurer</div>
        <ul class="departments"><li><a href="/m/directory/department?did=2">City Treasurer</a></li></ul><a href="mailto:mvance@riverdale.example.gov">Email</a><a href="tel:555-0102,">555-0102</a></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=3">Riley Chen</a><div class="d-sm-block d-none">Accounting Clerk</div>
        <ul class="departments"><li><a href="/m/directory/department?did=2">Finance</a></li></ul></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=4">Jordan Mercer</a><div class="d-sm-block d-none">City Attorney</div>
        <ul class="departments"><li><a href="/m/directory/department?did=3">City Attorney</a></li></ul></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=5">Taylor Brooks</a><div class="d-sm-block d-none">City Clerk</div>
        <ul class="departments"><li><a href="/m/directory/department?did=4">City Clerk</a></li></ul></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=6">Casey Monroe</a><div class="d-sm-block d-none">Riverdale Regional Chamber of Commerce</div>
        <ul class="departments"><li><a href="/m/directory/department?did=5">Economic Development Corporation</a></li></ul></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=7">Alex Mercer</a><div class="d-sm-block d-none">Chief of Police</div>
        <ul class="departments"><li><a href="/m/directory/department?did=6">Police Department</a></li></ul></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=8">Sam Kellerman</a><div class="d-sm-block d-none">Chief of Police</div>
        <ul class="departments"><li><a href="/m/directory/department?did=6">Police Department</a></li></ul></li>
      <li class="list-group-item"><a href="/m/directory/employee?eid=9">Cameron Reed</a><div class="d-sm-block d-none">Deputy Chief of Police</div>
        <ul class="departments"><li><a href="/m/directory/department?did=6">Police Department</a></li></ul></li>
    </ul></body></html>"""
    add_capture(raw_dir, "directory.html", dir_html.encode(), "https://riverdale.example.gov/directory.aspx", "text/html", "municipal-code", manifest_rows)

    council_html = """<html><body><h1>Riverdale City Council</h1>
      <p>Evan Black Council Member Ward 1 Position 1</p>
      <p>Robin Patel Council Member Ward 1 Position 2</p>
      <p>Drew Holloway Council Member Ward 2 Position 1</p>
      <p>Avery Stone Council Member Ward 2 Position 2</p>
    </body></html>"""
    add_capture(raw_dir, "council.html", council_html.encode(), "https://riverdale.example.gov/222/City-Council", "text/html", "municipal-code", manifest_rows)

    ag1 = (
        "AGENDA RIVERDALE CITY COUNCIL July 13, 2026 "
        "ITEM 1. A Resolution to condemn a structure in accordance with City Code Chapter 10. "
        "The property is located at 500 Oak Street and is owned by Sample Holdings LLC. "
        "ITEM 2. A Resolution to condemn a structure in accordance with City Code Chapter 10. "
        "The property is located at 612 Canal Way and is owned by Riverbend Properties LLC."
    )
    add_capture(raw_dir, "agenda-0713.pdf", _make_pdf(ag1, author="Robin Brooks", creation="D:20260710090000", mod="D:20260805150000"),
                "https://riverdale.example.gov/AgendaCenter/ViewFile/Agenda/_07132026-101", "application/pdf", "municipal-code", manifest_rows)

    min1 = (
        "COUNCIL MEETING July 13, 2026 Riverdale City Council met in regular session with Mayor Green presiding. "
        "Those present were Evan Black, Robin Patel, Drew Holloway, and Avery Stone. "
        "Council Member Black moved to approve the minutes; seconded by Council Member Patel. "
        "Finance - A motion was made and approved to transfer $196,058.23 from the EDC fund to the General Fund for architectural fees and patrol vehicles. "
        "ITEM 1. Motion that Resolution 2026-10 be adopted made by Council Member Black; seconded by Council Member Patel. "
        "Roll Call: Black, yes; Patel, yes; Holloway, yes; Stone, abstain. Motion passed four to zero."
    )
    add_capture(raw_dir, "minutes-0713.pdf", _make_pdf(min1),
                "https://riverdale.example.gov/AgendaCenter/ViewFile/Minutes/_07132026-101", "application/pdf", "municipal-code", manifest_rows)

    ag2 = "AGENDA RIVERDALE CITY COUNCIL August 24, 2026 ITEM 1. AN ORDINANCE ESTABLISHING A CITY DEPOSITORY BOARD."
    add_capture(raw_dir, "agenda-0824.pdf", _make_pdf(ag2),
                "https://riverdale.example.gov/AgendaCenter/ViewFile/Agenda/_08242026-102", "application/pdf", "municipal-code", manifest_rows)

    min2 = (
        "COUNCIL MEETING August 24, 2026 Riverdale City Council met in regular session. "
        "Those present were Evan Black, Robin Patel, and Drew Holloway. Avery Stone was absent. "
        "Finance - City Treasurer Morgan Vance stated a $5 million CD matured in the Street Department. "
        "First National Bank offered 4.25% APR for six months. The council approved the deposit, and the authorized signers are Dana Green, Morgan Vance, and Riley Chen. "
        "ITEM 1. AN ORDINANCE ESTABLISHING A CITY DEPOSITORY BOARD. Motion that the ordinance be offered by Council Member Holloway; seconded by Council Member Black. "
        "Roll Call: Black, yes; Patel, yes; Holloway, yes. Motion carried."
    )
    add_capture(raw_dir, "minutes-0824.pdf", _make_pdf(min2),
                "https://riverdale.example.gov/AgendaCenter/ViewFile/Minutes/_08242026-102", "application/pdf", "municipal-code", manifest_rows)

    # Missing minutes agenda (March 23, 2026)
    ag_missing = "AGENDA RIVERDALE CITY COUNCIL March 23, 2026 Special Session."
    add_capture(raw_dir, "agenda-0323.pdf", _make_pdf(ag_missing),
                "https://riverdale.example.gov/AgendaCenter/ViewFile/Agenda/_03232026-090", "application/pdf", "municipal-code", manifest_rows)

    # Open-data captures: BMF, FDIC, ProPublica 990s, USAspending, and 990 XMLs
    add_capture(api_dir, "bmf.csv", DEMO_BMF.encode(), "https://www.irs.gov/pub/irs-soi/eo_ar.csv", "text/csv", "nonprofit-registry", api_rows)
    fdic_loc = {"data": [{"data": {"NAME": "First National Bank", "CERT": "3887", "ADDRESS": "200 W Court St", "CITY": "Riverdale", "ZIP": "72450", "MAINOFF": 1}}]}
    fdic_inst = {"data": [{"data": {"NAME": "First National Bank", "CERT": "3887", "NAMEHCR": "Riverdale Bancshares Inc", "ASSET": 950000}}]}
    add_capture(api_dir, "fdic-loc.json", json.dumps(fdic_loc).encode(), "https://banks.data.fdic.gov/api/locations?demo=1", "application/json", "bank-registry", api_rows)
    add_capture(api_dir, "fdic-inst.json", json.dumps(fdic_inst).encode(), "https://banks.data.fdic.gov/api/institutions?demo=1", "application/json", "bank-registry", api_rows)

    for idx, (ein, name, rev, comp) in enumerate([
        (111000111, "Riverdale Chamber Of Commerce", 540000, 98000),
        (111000222, "Economic Development Corp Of Riverdale", 1620000, 0),
        (111000333, "Riverdale Chamber Foundation", 45000, 0),
    ], 1):
        pp = {
            "organization": {"ein": ein, "name": name, "address": "PO BOX 124", "city": "Riverdale", "state": "AR", "ntee_code": "S20"},
            "filings_with_data": [{"tax_prd_yr": 2024, "totrevenue": rev, "totassetsend": rev * 2, "compnsatncurrofcr": comp, "pdf_url": f"https://projects.propublica.org/nonprofits/organizations/{ein}"}],
        }
        add_capture(api_dir, f"propublica-990-{idx}.json", json.dumps(pp).encode(), f"https://projects.propublica.org/nonprofits/api/v2/organizations/{ein}.json", "application/json", "nonprofit-filings", api_rows)

    usa = {"results": [
        {"Award ID": "DRA-2025-01", "Recipient Name": "ECONOMIC DEVELOPMENT CORP OF RIVERDALE", "Award Amount": 500000.0, "Awarding Agency": "Delta Regional Authority", "Start Date": "2025-04-01", "Description": "INDUSTRIAL RAIL SPUR EXTENSION"},
        {"Award ID": "HUD-2025-09", "Recipient Name": "RIVERDALE HOUSING AUTHORITY", "Award Amount": 2450000.0, "Awarding Agency": "Department of Housing and Urban Development", "Start Date": "2025-02-15", "Description": "PUBLIC HOUSING CAPITAL FUND"},
        {"Award ID": "DOJ-2025-04", "Recipient Name": "CITY OF RIVERDALE", "Award Amount": 485000.0, "Awarding Agency": "Department of Justice", "Start Date": "2025-06-01", "Description": "PATROL EQUIPMENT GRANT"},
    ]}
    add_capture(api_dir, "usaspending-1.json", json.dumps(usa).encode(), "https://api.usaspending.gov/api/v2/search/spending_by_award/#request=demo1", "application/json", "federal-agencies", api_rows)

    for fname, xml_str in [("edc_public.xml", DEMO_990_EDC), ("med_public.xml", DEMO_990_MED), ("fund_public.xml", DEMO_990_FUND)]:
        add_capture(irs_dir, fname, xml_str.encode(), f"https://apps.irs.gov/pub/epostcard/990/xml/2025/demo.zip#{fname}", "application/xml", "nonprofit-filings", api_rows)

    (base / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in manifest_rows) + "\n", encoding="utf-8")
    (base / "api-manifest.jsonl").write_text("\n".join(json.dumps(r) for r in api_rows) + "\n", encoding="utf-8")

    # Seed sample accountability cohort & sequence entries
    acct_path = base / "accountability.json"
    if not acct_path.exists():
        accountability_tracker.add(acct_path, "cohorts", {
            "agency": "Oak County Youth Placement Services (Synthetic)",
            "jurisdiction": "Oak County",
            "period": "FY2025",
            "starting": 80,
            "entries": 25,
            "exits": 20,
            "ending": 81,
            "missing_from_care": 3,
            "clearinghouse_reported": 1,
            "billed_bed_days": 3100,
            "census_bed_days": 2920,
            "source": "synthetic-fy2025-placement-audit.pdf",
        })

    summary = autopopulate.ingest(base)
    return {"evidence_dir": str(base), **summary}


def build_beta_zip(output_zip: Path | str = "signal-ledger-beta.zip", source_evidence: Path | str | None = None) -> Path:
    """Create a standalone beta zip archive.

    If `source_evidence` (or the live `evidence/` directory) exists, bundles the real auto-populated
    public Paragould / Greene County database and captures (excluding any non-public uploads, temp
    caches, or terms in `.private-terms.txt`). Falls back to `evidence-demo/` only if no live
    `evidence/` directory is present.
    """
    target = Path(output_zip).resolve()
    live_dir = Path(source_evidence) if source_evidence else (PROJECT_ROOT / "evidence")
    if live_dir.exists() and (live_dir / "ledger.sqlite").exists():
        ev_dir = live_dir
    else:
        ev_dir = PROJECT_ROOT / "evidence-demo"
        seed_beta_demo(ev_dir)

    blocked = []
    terms_file = PROJECT_ROOT / ".private-terms.txt"
    if terms_file.exists():
        blocked = [line.strip().lower() for line in terms_file.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]

    tracked = subprocess.check_output(["git", "ls-files"], cwd=PROJECT_ROOT, text=True).splitlines()
    with ZipFile(target, "w", ZIP_DEFLATED) as zf:
        for rel in tracked:
            src = PROJECT_ROOT / rel
            if src.is_file():
                zf.write(src, f"signal-ledger-beta/{rel}")
        for path in sorted(ev_dir.rglob("*")):
            if not path.is_file():
                continue
            rel_ev = path.relative_to(ev_dir).as_posix()
            if (
                rel_ev.startswith("uploads/")
                or rel_ev.startswith(".bin/")
                or path.name.startswith("_index_")
                or path.name.endswith(".building")
            ):
                continue
            if path.suffix in {".json", ".jsonl", ".md", ".txt"}:
                text_low = path.read_text(encoding="utf-8", errors="replace").lower()
                if any(term in text_low for term in blocked):
                    raise ValueError(f"Refusing to bundle {rel_ev}: matched a blocked term in .private-terms.txt")
            zf.write(path, f"signal-ledger-beta/evidence/{rel_ev}")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic beta demo data or build a shareable beta zip.")
    parser.add_argument("--evidence-dir", type=Path, default=Path("evidence-demo"))
    parser.add_argument("--bundle", type=Path, help="Build a shareable zero-PII beta tester zip at this path.")
    args = parser.parse_args()
    if args.bundle:
        out = build_beta_zip(args.bundle)
        print(json.dumps({"status": "ok", "bundle": str(out)}, indent=2))
        return 0
    print(json.dumps(seed_beta_demo(args.evidence_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
