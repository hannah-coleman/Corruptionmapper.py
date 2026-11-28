"""50-State + DC & National Manual Public-Records Directory (Universal Adult Safety & Accountability Links).

Provides clickable official portals for all 50 U.S. states + D.C. (Secretary of State corporate/registered-agent
search, State Courts public docket lookup, and State Bar attorney directories) alongside national adult
public-safety, court, nonprofit, corporate, and federal spending portals.

Every portal listed here is a lawful public government or public-interest lookup. Users must comply with
each portal's terms of use, respect FCRA limits (not for employment, tenant, or credit screening), and
never target minors or juveniles.
"""
from __future__ import annotations

from urllib.parse import quote_plus

# (code, name, sos_corp_url, courts_url, bar_url)
STATES: list[tuple[str, str, str, str, str]] = [
    ("AL", "Alabama", "https://arc-sos.state.al.us/CGI/CORPNAME.MBR/INPUT", "https://pa.alacourt.com/", "https://www.alabar.org/find-a-lawyer/"),
    ("AK", "Alaska", "https://www.commerce.alaska.gov/cbp/main/search/entities", "https://records.courts.alaska.gov/", "https://alaskabar.org/for-the-public/lawyer-referral-service/"),
    ("AZ", "Arizona", "https://ecorp.azcc.gov/EntitySearch/Index", "https://apps.supremecourt.az.gov/publicaccess/", "https://www.azbar.org/for-the-public/find-a-lawyer/"),
    ("AR", "Arkansas", "https://www.ark.org/corp-search/index.php", "https://caseinfo.arcourts.gov/opad", "https://attorneyinfo.aoc.arkansas.gov/info/attorney/attorneysearch.aspx"),
    ("CA", "California", "https://bizfileonline.sos.ca.gov/search/business", "https://www.courts.ca.gov/find-my-court.htm", "https://apps.calbar.ca.gov/attorney/LicenseeSearch/QuickSearch"),
    ("CO", "Colorado", "https://www.sos.state.co.us/biz/BusinessEntityCriteriaExt.do", "https://www.courts.state.co.us/dockets/", "https://www.coloradosupremecourt.com/Search/AttSearch.asp"),
    ("CT", "Connecticut", "https://service.ct.gov/business/s/onlinebusinesssearch", "https://www.jud.ct.gov/jud2.htm", "https://www.jud.ct.gov/attorneyfirminquiry/AttorneyFirmInquiry.aspx"),
    ("DE", "Delaware", "https://icis.corp.delaware.gov/ecorp/entitysearch/namesearch.aspx", "https://courtconnect.courts.delaware.gov/", "https://courts.delaware.gov/declerk/"),
    ("DC", "District of Columbia", "https://corponline.dcra.dc.gov/", "https://portal-dc.tylertech.cloud/Portal/", "https://www.dcbar.org/for-the-public/find-a-member"),
    ("FL", "Florida", "https://search.sunbiz.org/Inquiry/CorporationSearch/ByName", "https://www.flcourts.gov/Services/Court-Records", "https://www.floridabar.org/directories/find-mbr/"),
    ("GA", "Georgia", "https://ecorp.sos.ga.gov/BusinessSearch", "https://georgiacourts.gov/", "https://www.gabar.org/forthepublic/findalawyer.cfm"),
    ("HI", "Hawaii", "https://hbe.ehawaii.gov/documents/search.html", "https://www.courts.state.hi.us/legal_references/records/jims_system_availability", "https://hsba.org/HSBA_2020/For_the_Public/Find_a_Lawyer/"),
    ("ID", "Idaho", "https://sosbiz.idaho.gov/search/business", "https://mycourts.idaho.gov/", "https://isb.idaho.gov/licensing-mcle/attorney-roster-search/"),
    ("IL", "Illinois", "https://apps.ilsos.gov/corporatellc/", "https://www.illinoiscourts.gov/courts/circuit-court/circuit-court-clerks/", "https://www.iardc.org/Lawyer/Search"),
    ("IN", "Indiana", "https://bsd.sos.in.gov/publicbusinesssearch", "https://public.courts.in.gov/mycase/", "https://courtapps.in.gov/rollofattorneys"),
    ("IA", "Iowa", "https://sos.iowa.gov/search/business/search.aspx", "https://www.iowacourts.state.ia.us/ESAWebApp/DefaultFrame", "https://www.iacourtcommissions.org/ords/f?p=106:1"),
    ("KS", "Kansas", "https://www.kansas.gov/bess/flow/main", "https://www.kscourts.org/Public/Court-Records", "https://directory.kscourts.org/"),
    ("KY", "Kentucky", "https://web.sos.ky.gov/ftsearch/", "https://kcoj.kycourts.net/CourtRecords", "https://www.kybar.org/search/custom.asp?id=2947"),
    ("LA", "Louisiana", "https://coraweb.sos.la.gov/CommercialSearch/CommercialSearch.aspx", "https://www.lasc.org/", "https://www.lsba.org/Public/FindLegalHelp/"),
    ("ME", "Maine", "https://icrs.informe.org/nei-sos-icrs/ICRS?MainPage=x", "https://www.courts.maine.gov/courts/records.html", "https://www.mebaroverseers.org/attorney_services/attorney_directory.html"),
    ("MD", "Maryland", "https://egov.maryland.gov/BusinessExpress/EntitySearch", "https://casesearch.courts.state.md.us/casesearch/", "https://www.courts.state.md.us/lawyers/attylist"),
    ("MA", "Massachusetts", "https://corp.sec.state.ma.us/corpweb/CorpSearch/CorpSearch.aspx", "https://www.masscourts.org/", "https://www.massbbo.org/s/"),
    ("MI", "Michigan", "https://mibusinessregistry.lara.state.mi.us/search/business", "https://www.courts.michigan.gov/case-search/", "https://www.zeekbeek.com/SBM"),
    ("MN", "Minnesota", "https://mblsportal.sos.state.mn.us/Business/Search", "https://publicaccess.courts.state.mn.us/", "https://mars.courts.state.mn.us/"),
    ("MS", "Mississippi", "https://corp.sos.ms.gov/corp/portal/c/page/corpBusinessIdSearch/portal.aspx", "https://courts.ms.gov/appellatecourts/docket/docket.php", "https://www.msbar.org/for-the-public/lawyer-directory/"),
    ("MO", "Missouri", "https://bsd.sos.mo.gov/BusinessEntity/BESearch.aspx", "https://www.courts.mo.gov/cnet/welcome.do", "https://www.mobar.org/public/LawyerSearch.aspx"),
    ("MT", "Montana", "https://biz.sosmt.gov/search/business", "https://courts.mt.gov/Courts/PublicAccess", "https://www.montanabar.org/For-the-Public/Find-a-Lawyer"),
    ("NE", "Nebraska", "https://www.nebraska.gov/sos/corp/corpsearch.cgi", "https://supremecourt.nebraska.gov/e-services/court-case-records", "https://www.nebar.com/search/custom.asp?id=2277"),
    ("NV", "Nevada", "https://esos.nv.gov/EntitySearch/OnlineEntitySearch", "https://www.nvbar.org/for-the-public/find-a-lawyer/", "https://nvbar.org/for-the-public/find-a-lawyer/"),
    ("NH", "New Hampshire", "https://quickstart.sos.nh.gov/online/BusinessInquire", "https://www.courts.nh.gov/resources/case-lookup", "https://www.nhbar.org/lawyer-referral"),
    ("NJ", "New Jersey", "https://www.njportal.com/DOR/BusinessNameSearch/", "https://portal.njcourts.gov/webe41/ExternalPGPA/", "https://portal.njcourts.gov/webe41/AttorneyIndex/search"),
    ("NM", "New Mexico", "https://portal.sos.state.nm.us/BFS/online/CorporationBusinessSearch", "https://caselookup.nmcourts.gov/caselookup/", "https://www.sbnm.org/For-Public/I-Need-a-Lawyer/Online-Bar-Directory"),
    ("NY", "New York", "https://apps.dos.ny.gov/publicInquiry/", "https://iapps.courts.state.ny.us/webcivil/ecourtsMain", "https://iapps.courts.state.ny.us/attorneyservices/search"),
    ("NC", "North Carolina", "https://www.sosnc.gov/online_services/search/by_title/_Business_Registration", "https://portal-nc.tylertech.cloud/Portal/", "https://www.ncbar.gov/for-the-public/i-am-looking-for-a-lawyer/"),
    ("ND", "North Dakota", "https://firststop.sos.nd.gov/search/business", "https://publicsearch.ndcourts.gov/default.aspx", "https://www.ndcourts.gov/lawyers"),
    ("OH", "Ohio", "https://businesssearch.ohiosos.gov/", "https://www.supremecourt.ohio.gov/opinions-cases/", "https://www.supremecourt.ohio.gov/AttorneySearch/"),
    ("OK", "Oklahoma", "https://www.sos.ok.gov/corp/corpInquiryFind.aspx", "https://www.oscn.net/dockets/Search.aspx", "https://www.okbar.org/findalawyer/"),
    ("OR", "Oregon", "https://egov.sos.state.or.us/br/pkg_web_name_srch_inq.login", "https://webportal.courts.oregon.gov/portal/", "https://www.osbar.org/members/membersearch.asp"),
    ("PA", "Pennsylvania", "https://file.dos.pa.gov/search/business", "https://ujsportal.pacourts.us/CaseSearch", "https://www.padisciplinaryboard.org/for-the-public/find-attorney"),
    ("RI", "Rhode Island", "https://business.sos.ri.gov/CorpWeb/CorpSearch/CorpSearch.aspx", "https://publicportal.courts.ri.gov/PublicPortal", "https://www.ribar.com/for-the-public/lawyer-directory/"),
    ("SC", "South Carolina", "https://businessfilings.sc.gov/BusinessFiling/Entity/Search", "https://www.sccourts.org/caseSearch/", "https://www.scbar.org/public/get-legal-help/find-a-lawyer/"),
    ("SD", "South Dakota", "https://sosenterprise.sd.gov/BusinessServices/Business/FilingSearch.aspx", "https://ujs.sd.gov/PublicAccess/", "https://www.statebarofsouthdakota.com/find-a-lawyer/"),
    ("TN", "Tennessee", "https://tnbear.tn.gov/Ecommerce/FilingSearch.aspx", "https://www.tncourts.gov/courts/court-records", "https://www.tbpr.org/consumers/attorneysearch"),
    ("TX", "Texas", "https://mycpa.cpa.state.tx.us/coa/", "https://research.txcourts.gov/", "https://www.texasbar.com/AM/Template.cfm?Section=Find_A_Lawyer"),
    ("UT", "Utah", "https://secure.utah.gov/bes/", "https://www.utcourts.gov/en/court-records-publications/records.html", "https://services.utahbar.org/Member-Directory"),
    ("VT", "Vermont", "https://bizfilings.vermont.gov/online/BusinessInquire", "https://publicportal.courts.vt.gov/Portal/", "https://www.vermontjudiciary.org/attorneys"),
    ("VA", "Virginia", "https://cis.scc.virginia.gov/", "https://eapps.courts.state.va.us/ocis/search", "https://www.vsb.org/vlrs/"),
    ("WA", "Washington", "https://ccfs.sos.wa.gov/#/BusinessSearch", "https://dw.courts.wa.gov/", "https://www.mywsba.org/PersonifyEbusiness/Default.aspx?TabID=1536"),
    ("WV", "West Virginia", "https://apps.wv.gov/SOS/BusinessEntitySearch/", "https://www.courtswv.gov/", "https://www.wvbar.org/public-information/find-a-lawyer/"),
    ("WI", "Wisconsin", "https://www.wdfi.org/apps/CorpSearch/Search.aspx", "https://wcca.wicourts.gov/", "https://www.wisbar.org/forPublic/INeedaLawyer/Pages/Lawyer-Search.aspx"),
    ("WY", "Wyoming", "https://wyobiz.wyo.gov/Business/FilingSearch.aspx", "https://www.courts.state.wy.us/", "https://www.wyomingbar.org/for-the-public/hire-a-lawyer/"),
]

STATE_MAP: dict[str, tuple[str, str, str, str, str]] = {row[0]: row for row in STATES}

STATE_FOIA_LAWS: dict[str, tuple[str, str]] = {
    "AL": ("Alabama Open Records Act (Ala. Code § 36-12-40)", "Applies to public writings of state and local agencies."),
    "AK": ("Alaska Public Records Act (Alaska Stat. § 40.25.110)", "10 working days typical response."),
    "AZ": ("Arizona Public Records Law (Ariz. Rev. Stat. § 39-121)", "Promptly furnish copies of public records."),
    "AR": ("Arkansas Freedom of Information Act (Ark. Code Ann. § 25-19-101 et seq.)", "3 business days response; applies to Arkansas citizens."),
    "CA": ("California Public Records Act (Cal. Gov't Code § 7920.000 et seq.)", "10 calendar days initial determination."),
    "CO": ("Colorado Open Records Act — CORA (Colo. Rev. Stat. § 24-72-201)", "3 working days (up to 7 with extension)."),
    "CT": ("Connecticut Freedom of Information Act (Conn. Gen. Stat. § 1-200)", "4 business days acknowledgement."),
    "DE": ("Delaware Freedom of Information Act (29 Del. C. § 10001)", "15 business days response."),
    "DC": ("D.C. Freedom of Information Act (D.C. Code § 2-531)", "15 business days response."),
    "FL": ("Florida Sunshine / Public Records Law (Fla. Stat. Ch. 119)", "Prompt acknowledgement; no residency requirement."),
    "GA": ("Georgia Open Records Act (O.C.G.A. § 50-18-70)", "3 business days response."),
    "HI": ("Hawaii Uniform Information Practices Act (Haw. Rev. Stat. Ch. 92F)", "10 business days response."),
    "ID": ("Idaho Public Records Act (Idaho Code § 74-101)", "3 working days (up to 10 with notice)."),
    "IL": ("Illinois Freedom of Information Act (5 ILCS 140/)", "5 business days response."),
    "IN": ("Indiana Access to Public Records Act — APRA (Ind. Code § 5-14-3)", "24 hours in person / 7 days by mail or email."),
    "IA": ("Iowa Open Records Law (Iowa Code Ch. 22)", "10–20 business days reasonable window."),
    "KS": ("Kansas Open Records Act — KORA (K.S.A. § 45-215)", "3 business days response."),
    "KY": ("Kentucky Open Records Act (KRS § 61.870)", "5 business days response."),
    "LA": ("Louisiana Public Records Law (La. R.S. 44:1)", "3–5 business days response."),
    "ME": ("Maine Freedom of Access Act — FOAA (1 M.R.S. § 400)", "5 working days acknowledgement."),
    "MD": ("Maryland Public Information Act — MPIA (Md. Code, Gen. Prov. § 4-101)", "10–30 calendar days."),
    "MA": ("Massachusetts Public Records Law (M.G.L. c. 66, § 10)", "10 business days response."),
    "MI": ("Michigan Freedom of Information Act (MCL § 15.231)", "5 business days response."),
    "MN": ("Minnesota Government Data Practices Act (Minn. Stat. Ch. 13)", "Prompt / 10 business days for data subjects."),
    "MS": ("Mississippi Public Records Act (Miss. Code Ann. § 25-61-1)", "7 working days response."),
    "MO": ("Missouri Sunshine Law (Mo. Rev. Stat. Ch. 610)", "3 business days response."),
    "MT": ("Montana Public Records & Right to Know (Mont. Code Ann. § 2-6-1001)", "Timely response; constitutional right to know."),
    "NE": ("Nebraska Public Records Statutes (Neb. Rev. Stat. § 84-712)", "4 business days response."),
    "NV": ("Nevada Public Records Act (NRS Ch. 239)", "5 business days response."),
    "NH": ("New Hampshire Right-to-Know Law (RSA 91-A)", "5 business days response."),
    "NJ": ("New Jersey Open Public Records Act — OPRA (N.J.S.A. 47:1A-1)", "7 business days response."),
    "NM": ("New Mexico Inspection of Public Records Act — IPRA (NMSA § 14-2-1)", "3 business days acknowledgement / 15 days."),
    "NY": ("New York Freedom of Information Law — FOIL (N.Y. Pub. Off. Law Art. 6)", "5 business days acknowledgement."),
    "NC": ("North Carolina Public Records Law (N.C.G.S. Ch. 132)", "As promptly as possible."),
    "ND": ("North Dakota Open Records Law (N.D.C.C. § 44-04-18)", "Reasonable time."),
    "OH": ("Ohio Public Records Act (Ohio Rev. Code § 149.43)", "Promptly / reasonable period of time."),
    "OK": ("Oklahoma Open Records Act (51 O.S. § 24A.1)", "Prompt, reasonable access."),
    "OR": ("Oregon Public Records Law (ORS § 192.311)", "5 business days acknowledgement / 15 business days."),
    "PA": ("Pennsylvania Right-to-Know Law — RTKL (65 P.S. § 67.101)", "5 business days response."),
    "RI": ("Rhode Island Access to Public Records Act — APRA (R.I. Gen. Laws § 38-2-1)", "10 business days response."),
    "SC": ("South Carolina Freedom of Information Act (S.C. Code § 30-4-10)", "10 business days determination."),
    "SD": ("South Dakota Public Records Law (S.D.C.L. Ch. 1-27)", "10 business days response."),
    "TN": ("Tennessee Public Records Act (Tenn. Code Ann. § 10-7-503)", "7 business days response; applies to TN citizens."),
    "TX": ("Texas Public Information Act — TPIA (Tex. Gov't Code Ch. 552)", "10 business days response or AG ruling request."),
    "UT": ("Utah GRAMA (Utah Code § 63G-2-101)", "10 business days response."),
    "VT": ("Vermont Public Records Act (1 V.S.A. § 315)", "3 business days response."),
    "VA": ("Virginia Freedom of Information Act (Va. Code § 2.2-3700)", "5 working days response."),
    "WA": ("Washington Public Records Act (RCW 42.56)", "5 business days response."),
    "WV": ("West Virginia Freedom of Information Act (W. Va. Code § 29B-1-1)", "5 business days response."),
    "WI": ("Wisconsin Public Records Law (Wis. Stat. § 19.31)", "As soon as practicable and without delay."),
    "WY": ("Wyoming Public Records Act (Wyo. Stat. § 16-4-201)", "10–30 calendar days."),
}


def foia_law_for(state_code: str) -> dict[str, str]:
    code = (state_code or "").strip().upper()
    if code == "FEDERAL":
        return {
            "code": "FEDERAL",
            "law": "Federal Freedom of Information Act (5 U.S.C. § 552)",
            "note": "20 business days response; applies to federal executive agencies.",
        }
    law, note = STATE_FOIA_LAWS.get(
        code,
        ("Applicable State Public Records / Sunshine Law", "Verify current statutory deadlines and custodian rules."),
    )
    return {"code": code or "STATE", "law": law, "note": note}


def state_links(state_code: str, name: str = "") -> list[dict]:
    """Return official manual-search portals for any of the 50 U.S. states + DC."""
    code = (state_code or "").strip().upper()
    row = STATE_MAP.get(code)
    if not row:
        return []
    _, state_name, sos_url, courts_url, bar_url = row
    label_name = name.strip() or "the adult / entity"
    links = [
        {
            "tier": "state",
            "source": f"{state_name} Secretary of State (Business & Registered Agents)",
            "url": sos_url,
            "access_mode": "manual-targeted-search",
            "hint": f"Search \"{label_name}\" by Entity Name, Officer, Incorporator, or Registered Agent.",
        },
        {
            "tier": "state",
            "source": (
                "Arkansas State Courts / CourtConnect (Public Case & Docket Lookup)"
                if code == "AR"
                else f"{state_name} State Courts (Public Case & Docket Lookup)"
            ),
            "url": courts_url,
            "access_mode": "manual-targeted-search",
            "hint": f"Search public civil, criminal, or appellate dockets for \"{label_name}\" (adults only; verify DOB/city before linking).",
        },
        {
            "tier": "state",
            "source": f"{state_name} State Bar (Attorney License & Discipline Lookup)",
            "url": bar_url,
            "access_mode": "manual-targeted-search",
            "hint": f"Verify active license status, firm address, and public disciplinary history if \"{label_name}\" is an attorney.",
        },
    ]
    if code == "AR":
        links.extend([
            {
                "tier": "state",
                "source": "Arkansas Ethics Commission (Financial Disclosure Filings)",
                "url": "https://arkansasethics.com/",
                "access_mode": "manual-targeted-search",
                "hint": f"Look up Statements of Financial Interest, campaign reports, or lobbyist filings for \"{label_name}\".",
            },
            {
                "tier": "state",
                "source": "Transparency.Arkansas.gov (State Vendor & Payment Search)",
                "url": "https://transparency.arkansas.gov/",
                "access_mode": "manual-targeted-search",
                "hint": f"Query state vendor payments, grants, and contracts matching \"{label_name}\".",
            },
            {
                "tier": "state",
                "source": "Arkansas Legislative Audit",
                "url": "https://www.arklegaudit.gov/",
                "access_mode": "public-search",
                "hint": f"Check state audit reports referencing \"{label_name}\" or linked municipalities.",
            },
        ])
    return links


def national_safety_and_osint_links(name: str) -> list[dict]:
    """Return universal 50-state federal/national adult safety, court, corporate, and accountability links."""
    q = quote_plus(name.strip())
    return [
        {
            "tier": "federal",
            "source": "Dru Sjodin National Sex Offender Public Website (NSOPW — U.S. DOJ, All 50 States)",
            "url": "https://www.nsopw.gov/",
            "access_mode": "manual-targeted-search",
            "hint": f"Official U.S. Department of Justice registry covering all 50 states, D.C., and territories. Search adult \"{name}\" and confirm with photo/city/age.",
        },
        {
            "tier": "federal",
            "source": "Federal Bureau of Prisons (BOP) Inmate Locator",
            "url": "https://www.bop.gov/inmateloc/",
            "access_mode": "manual-targeted-search",
            "hint": f"Check federal custody records (1982–present) for adult \"{name}\"; verify age/register number.",
        },
        {
            "tier": "national-global",
            "source": "VINELink (State & County Custody / Victim Notification Network)",
            "url": "https://www.vinelink.com/",
            "access_mode": "manual-targeted-search",
            "hint": f"Check participating state/county jail custody status for adult \"{name}\".",
        },
        {
            "tier": "federal",
            "source": "CourtListener / RECAP (Free Federal District, Appellate & Bankruptcy Dockets)",
            "url": f"https://www.courtlistener.com/?q={q}",
            "access_mode": "open-api",
            "hint": f"Free public search of federal opinions, PACER/RECAP dockets, and filings naming \"{name}\".",
        },
        {
            "tier": "federal",
            "source": "PACER Case Locator (Official U.S. Federal Courts)",
            "url": "https://pcl.uscourts.gov/",
            "access_mode": "manual-targeted-search",
            "hint": "Official nationwide U.S. federal civil, criminal, and bankruptcy index (free account required).",
        },
        {
            "tier": "federal",
            "source": "ProPublica Nonprofit Explorer (IRS Form 990s — All 50 States)",
            "url": f"https://projects.propublica.org/nonprofits/search?q={q}",
            "access_mode": "open-api",
            "hint": "Inspect Form 990 officers, directors, revenue, compensation, and mailing addresses.",
        },
        {
            "tier": "federal",
            "source": "USAspending.gov Federal Award Search (All 50 States)",
            "url": "https://www.usaspending.gov/search",
            "access_mode": "open-api",
            "hint": f"Search federal prime contracts, sub-awards, and grants mentioning \"{name}\".",
        },
        {
            "tier": "federal",
            "source": "FEC Individual & Committee Contributions (All 50 States)",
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
            "source": "NASS 50-State Business & Corporate Registry Hub",
            "url": "https://www.nass.org/business-services/corporate-registration",
            "access_mode": "manual-targeted-search",
            "hint": "Official National Association of Secretaries of State directory for every U.S. corporate registry.",
        },
        {
            "tier": "national-global",
            "source": "ABA 50-State Attorney & Bar Directory",
            "url": "https://www.americanbar.org/groups/legal_services/flh-home/flh-bar-directories-and-lawyer-finders/",
            "access_mode": "manual-targeted-search",
            "hint": "Verify attorney license status and disciplinary records across all 50 states.",
        },
        {
            "tier": "national-global",
            "source": "Library of Congress Chronicling America",
            "url": f"https://www.loc.gov/newspapers/?q={q}",
            "access_mode": "open-api",
            "hint": "Cross-checks historical newspaper archives nationwide.",
        },
    ]


def all_states_catalog() -> list[dict]:
    """Return all 50 states + DC as structured records for the UI directory."""
    return [
        {
            "code": code,
            "name": name,
            "sos_url": sos,
            "courts_url": courts,
            "bar_url": bar,
        }
        for code, name, sos, courts, bar in STATES
    ]


def public_social_links(name: str) -> list[dict]:
    """Return lawful, non-scraping public search links to find public social profiles for an adult subject.

    Never automates logins, never bypasses privacy settings, and never scrapes social platforms.
    """
    cleaned = " ".join(str(name or "").split()).strip()
    q = quote_plus(cleaned)
    return [
        {
            "tier": "social-public",
            "source": "LinkedIn (Public Professional Profiles)",
            "url": f"https://www.linkedin.com/search/results/all/?keywords={q}",
            "access_mode": "manual-public-search",
            "hint": f"View public employment, board roles, and professional affiliations for \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "Facebook (Public Pages & Profiles)",
            "url": f"https://www.facebook.com/search/top?q={q}",
            "access_mode": "manual-public-search",
            "hint": f"Search public posts, pages, and public profiles matching \"{cleaned}\" (respect account privacy).",
        },
        {
            "tier": "social-public",
            "source": "X / Twitter (Public Accounts)",
            "url": f"https://x.com/search?q={q}&f=user",
            "access_mode": "manual-public-search",
            "hint": f"Search public accounts and public statements by \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "Instagram (Public Profiles & Tags)",
            "url": f"https://www.instagram.com/explore/search/keyword/?q={q}",
            "access_mode": "manual-public-search",
            "hint": f"Check public Instagram accounts matching \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "TikTok (Public User Search)",
            "url": f"https://www.tiktok.com/search/user?q={q}",
            "access_mode": "manual-public-search",
            "hint": f"Check public TikTok creator accounts matching \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "YouTube (Public Channels & Council/Meeting Clips)",
            "url": f"https://www.youtube.com/results?search_query={q}",
            "access_mode": "manual-public-search",
            "hint": f"Search public videos, hearings, interviews, and channels naming \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "Reddit (Public Posts & Discussions)",
            "url": f"https://www.reddit.com/search/?q={q}",
            "access_mode": "manual-public-search",
            "hint": f"Search public community discussions mentioning \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "GitHub (Public Developer & Org Profiles)",
            "url": f"https://github.com/search?q={q}&type=users",
            "access_mode": "manual-public-search",
            "hint": f"Check public technical profiles or repositories for \"{cleaned}\".",
        },
        {
            "tier": "social-public",
            "source": "Web Search (Public News & Mentions)",
            "url": f"https://www.google.com/search?q={q}",
            "access_mode": "manual-public-search",
            "hint": f"Broad public web search for \"{cleaned}\" across news, press releases, and directories.",
        },
    ]
