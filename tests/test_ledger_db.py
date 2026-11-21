import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

import doc_class
import ledger_db as ledger
from tests.test_irs990_officers import FORM_990, FORM_990EZ

BMF = (
    "EIN,NAME,ICO,STREET,CITY,STATE,ZIP,GROUP,SUBSECTION,AFFILIATION,CLASSIFICATION,RULING,DEDUCTIBILITY,FOUNDATION,ACTIVITY,ORGANIZATION,STATUS,TAX_PERIOD,ASSET_CD,INCOME_CD,FILING_REQ_CD,PF_FILING_REQ_CD,ACCT_PD,ASSET_AMT,INCOME_AMT,REVENUE_AMT,NTEE_CD,SORT_NAME\n"
    "111111111,SAMPLE CHAMBER OF COMMERCE,% JANE Q PUBLIC,PO BOX 124,PARAGOULD,AR,72450-1234,0000,06,3,0000,197903,1,15,000,1,01,202412,4,6,01,0,12,500000,450000,450000,S20,\n"
    "222222222,SAMPLE FOUNDATION,,P.O. BOX 124,PARAGOULD,AR,72450-1234,0000,03,3,0000,199001,1,15,000,1,01,202412,4,6,01,0,12,1000,500,500,T20,\n"
    "444444444,FIRST SAMPLE BAPTIST CHURCH,% PASTOR PAT PREACHER,12 CHURCH ST,PARAGOULD,AR,72450,0000,03,3,0000,197001,1,10,000,5,01,,0,0,06,0,06,,,,X20,\n"
    "555555555,FAR AWAY CLUB,,1 MAIN ST,LITTLE ROCK,AR,72201,0000,07,3,0000,197001,2,00,000,1,01,,0,0,06,0,06,,,,,\n"
)
FDIC_LOCATIONS = {"data": [{"data": {"NAME": "First Sample Bank", "CERT": "9999", "ADDRESS": "201 Linwood Dr", "CITY": "Paragould", "ZIP": "72450", "MAINOFF": 1}},
                           {"data": {"NAME": "First Sample Bank", "CERT": "9999", "ADDRESS": "2701 W Kings Hwy", "CITY": "Paragould", "ZIP": "72450", "MAINOFF": 0}}]}
FDIC_INSTITUTION = {"data": [{"data": {"NAME": "First Sample Bank", "CERT": "9999", "NAMEHCR": "Sample Bancshares Inc", "ASSET": 123456}}]}
PROFILES = {"profiles": [
    {"id": "official:dana-green", "name": "Dana Green", "category": "official", "roles": ["Mayor"], "departments": ["Mayor's Office"], "sources": ["https://city.example.gov/directory.aspx"],
     "metrics": {"bank_signatory": ["First Sample Bank (_08242026-190)"], "motions_made": 3}, "anomalies": [], "identifiers": {}},
    {"id": "official:evan-black", "name": "Evan Black", "category": "official", "roles": ["Council Member Ward 1 Position 1"], "departments": ["City Council"],
     "sources": ["https://city.example.gov/City-Council"], "metrics": {}, "anomalies": [], "identifiers": {}},
    {"id": "federal-recipient:multiple", "name": "MULTIPLE RECIPIENTS", "category": "federal-recipient", "roles": [], "sources": ["x"], "metrics": {}, "identifiers": {}},
]}
MINUTES = "COUNCIL MEETING Those present were Dana Green and Evan Black. The authorized signers are Dana Green and Jane Public at First Sample Bank."


def seed(root: Path) -> Path:
    evidence = root / "evidence"
    (evidence / "api").mkdir(parents=True)
    (evidence / "irs990").mkdir()
    manifest = []

    def capture(name, body: bytes, content_type, url, family, folder="api"):
        path = evidence / folder / name
        path.write_bytes(body)
        manifest.append({"status": "collected", "url": url, "raw_file": str(path), "content_type": content_type, "sha256": hashlib.sha256(body).hexdigest(),
                         "source_family": family, "captured_at": "2026-11-17T00:00:00+00:00"})
    capture("bmf.csv", BMF.encode(), "text/csv", "https://www.irs.gov/pub/irs-soi/eo_ar.csv", "nonprofit-registry")
    capture("loc.json", json.dumps(FDIC_LOCATIONS).encode(), "application/json", "https://banks.data.fdic.gov/api/locations?x=1", "bank-registry")
    capture("inst.json", json.dumps(FDIC_INSTITUTION).encode(), "application/json", "https://banks.data.fdic.gov/api/institutions?x=1", "bank-registry")
    capture("111_public.xml", FORM_990.encode(), "application/xml", "https://apps.irs.gov/pub/epostcard/990/xml/2025/2025_TEOS_XML_01A.zip#111_public.xml", "nonprofit-filings", folder="irs990")
    capture("222_public.xml", FORM_990EZ.replace("222222222", "222222222").encode(), "application/xml", "https://apps.irs.gov/x.zip#222_public.xml", "nonprofit-filings", folder="irs990")
    (evidence / "api-manifest.jsonl").write_text("\n".join(json.dumps(m) for m in manifest), encoding="utf-8")
    (evidence / "profiles.json").write_text(json.dumps(PROFILES), encoding="utf-8")
    (evidence / "places.json").write_text(json.dumps([
        {"name": "500 Oak Street", "kind": "property", "address": "500 Oak Street", "owner": "Sample Holdings LLC", "source": "https://city.example.gov/Agenda/_1", "note": "agenda item"}]), encoding="utf-8")
    (evidence / "discrepancy-flags.json").write_text(json.dumps([{
        "id": "f1", "kind": "vote-tally", "status": "open", "tier": 2, "message": "Minutes announce 7-0 but Dana Green roll call shows 6 yes.",
        "next_action": "Ask the clerk.", "facts": [{"passage": "Roll Call: Green, yes", "source": {"ref": "https://city.example.gov/Minutes/_1"}}]}]), encoding="utf-8")
    database = sqlite3.connect(evidence / "search.sqlite")
    database.execute("CREATE VIRTUAL TABLE documents USING fts5(url, title, content, source_family, captured_at, raw_file, sha256, content_type, doc_class UNINDEXED)")
    for url, title, text, ctype in [("https://city.example.gov/AgendaCenter/ViewFile/Minutes/_08242026-190", "_08242026-190", MINUTES, "application/pdf"),
                                    ("https://city.example.gov/MyAccount/Login", "Login", "Sign in to your account. Dana Green", "text/html")]:
        database.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?)", (url, title, text, "city", "2026-08-24", "", hashlib.sha256(url.encode()).hexdigest(), ctype, ""))
    database.commit()
    database.close()
    return evidence


@pytest.fixture()
def built(tmp_path):
    evidence = seed(tmp_path)
    summary = ledger.build(evidence)
    return evidence, summary, ledger.connect(evidence)


def test_normalizers():
    assert ledger.person_key("Smith, John Q.") == "john smith" and ledger.person_key("JANE Q PUBLIC") == ledger.person_key("Jane Public")
    assert ledger.person_key("Prince") is None
    assert ledger.looks_like_org("Sample Holdings LLC") and not ledger.looks_like_org("Jane Public")
    assert ledger.addr_key("PO Box 124", "Paragould") == ledger.addr_key("P.O. BOX 124", "paragould")
    assert ledger.addr_key("100 Main Street Suite 5", "X") == ledger.addr_key("100 Main St", "X") and ledger.addr_key("Paragould") == ""
    assert ledger.display("SAMPLE CHAMBER OF COMMERCE") == "Sample Chamber of Commerce" and ledger.display("ACME LLC") == "Acme LLC"


def test_build_loads_registry_banks_filings_profiles_and_scope(built):
    _, summary, db = built
    assert summary["bmf"]["rows"] == 4 and summary["bmf"]["scope_orgs"] == 3 and summary["bmf"]["scope_churches"] == 1
    assert summary["fdic"]["banks"] == 1 and summary["form_990"]["filings"] == 2
    kinds = {r["name"]: r["kind"] for r in db.execute("SELECT name, kind FROM entity")}
    assert kinds["First Sample Baptist Church"] == "church" and kinds["First Sample Bank"] == "bank" and kinds["Sample Chamber of Commerce"] == "nonprofit"
    assert "Multiple Recipients" not in kinds and "MULTIPLE RECIPIENTS" not in kinds
    assert db.execute("SELECT scope FROM entity WHERE name='Far Away Club'").fetchone()[0] == 0


def test_search_ranks_exact_first_and_filters_by_kind_and_scope(built):
    _, _, db = built
    assert ledger.search(db, "sample chamber")[0]["name"] == "Sample Chamber of Commerce"
    assert {r["kind"] for r in ledger.search(db, "sample", kinds=["church"])} == {"church"}
    assert all(r["scope"] == 1 for r in ledger.search(db, "club far", scope_only=True)) and not ledger.search(db, "club far", scope_only=True)
    assert ledger.search(db, "   ") == [] and ledger.search(db, "zzzznotthere") == []
    assert ledger.search(db, "public, jane")[0]["kind"] == "person"


def test_person_dossier_merges_name_matches_and_finds_buddies(built):
    _, _, db = built
    person = ledger.search(db, "jane public")[0]
    detail = ledger.entity_detail(db, person["id"])
    orgs = {a["other_name"]: a["kind"] for a in detail["affiliations"]}
    assert orgs["Sample Chamber of Commerce"] in {"officer-director", "care-of"} and "Sample Foundation" in orgs
    assert "confirmed identity" in detail["identity_note"] or "not a confirmed identity" in detail["identity_note"]
    buddy = {b["name"]: b for b in detail["buddies"]}
    assert "Sample Board Member" in buddy and buddy["Sample Board Member"]["shared"][0]["org"] == "Sample Chamber of Commerce"
    assert any(f["kind"] == "vote-tally" for f in ledger.entity_detail(db, ledger.search(db, "dana green")[0]["id"])["flags"])
    assert any(l["tier"] == "state" for l in detail["lookups"])


def test_org_dossier_shows_members_overlapping_orgs_shared_addresses_and_insiders(built):
    _, _, db = built
    chamber = ledger.entity_detail(db, ledger.search(db, "sample chamber")[0]["id"])
    kinds = {m["kind"] for m in chamber["members"]}
    assert {"officer-director", "paid-contractor", "insider-transaction", "care-of", "related-organization"} <= kinds
    assert any(n["name"] == "Sample Foundation" and n["shared_people"] >= 1 for n in chamber["related_organizations"])
    assert any(e["name"] == "Sample Foundation" for s in chamber["shared_addresses"] for e in s["entities"])
    assert next(m for m in chamber["members"] if m["kind"] == "officer-director" and m["other_name"] == "Jane Q Public")["comp"] == 85000.0


def test_church_bank_property_and_signers(built):
    _, _, db = built
    church = ledger.entity_detail(db, ledger.search(db, "first sample baptist")[0]["id"])
    assert "not required to file Form 990" in church["coverage_note"] and any(m["kind"] == "care-of" and "Pat Preacher" in m["other_name"] for m in church["members"])
    bank = ledger.entity_detail(db, ledger.search(db, "first sample bank")[0]["id"])
    assert bank["entity"]["kind"] == "bank" and len(bank["entity"]["attrs"]["branches_in_county"]) == 2
    assert any(a["kind"] == "subsidiary-of" and a["other_name"] == "Sample Bancshares Inc" for a in bank["affiliations"])
    assert any(m["kind"] == "authorized-signer" and m["other_name"] == "Dana Green" for m in bank["members"])
    prop = ledger.entity_detail(db, ledger.search(db, "500 oak")[0]["id"])
    assert any(m["kind"] == "owner-of-record" and m["other_name"] == "Sample Holdings LLC" for m in prop["members"])


def test_same_name_with_different_ein_stays_two_organizations():
    connection = sqlite3.connect(":memory:")
    connection.executescript(ledger.SCHEMA)
    builder = ledger.Builder(connection, {"cities": set(), "zips": set()})
    first = builder.org("American Legion", "nonprofit", "s", ein="111111111")
    second = builder.org("American Legion", "nonprofit", "s", ein="222222222")
    unlabeled = builder.org("American Legion", "nonprofit", "s")
    assert first != second and unlabeled == first
    assert builder.org("American Legion", "nonprofit", "s", ein="222222222") == second


def test_church_detection_ignores_fraternal_orders():
    assert ledger.CHURCH_WORDS.search("First Sample Baptist Church") and not ledger.CHURCH_WORDS.search("Knights of Columbus")
    assert ledger.FRATERNAL_WORDS.search("Knights of Columbus") and not ledger.FRATERNAL_WORDS.search("Second Mount Zion Congregation")


def test_documents_are_classified_and_only_evidence_is_mentioned(built):
    _, summary, db = built
    classes = {r["url"]: r["doc_class"] for r in db.execute("SELECT url, doc_class FROM doc")}
    assert classes["https://city.example.gov/AgendaCenter/ViewFile/Minutes/_08242026-190"] == "evidence"
    assert classes["https://city.example.gov/MyAccount/Login"] == "boilerplate"
    dana = ledger.entity_detail(db, ledger.search(db, "dana green")[0]["id"])
    assert len(dana["mentions"]) == 1 and "AgendaCenter" in dana["mentions"][0]["url"]
    assert db.execute("SELECT COUNT(*) FROM doc_fts WHERE doc_fts MATCH 'Sign'").fetchone()[0] == 0


def test_stats_reports_coverage_and_manual_gaps_and_connection_is_read_only(built):
    _, _, db = built
    info = ledger.stats(db)
    assert info["coverage"]["local_orgs"] == 3 and info["coverage"]["banks_in_county"] == 1 and info["coverage"]["form_990_filings_read"] == 2
    assert info["shared_addresses"] >= 1 and any("Secretary of State" in g for g in info["still_manual"])
    with pytest.raises(sqlite3.OperationalError):
        db.execute("DELETE FROM entity")


def test_rebuild_is_repeatable_and_survives_missing_sources(tmp_path):
    evidence = seed(tmp_path)
    first = ledger.build(evidence)
    second = ledger.build(evidence)
    assert first["entities"] == second["entities"] and first["roles"] == second["roles"]
    bare = tmp_path / "bare" / "evidence"
    bare.mkdir(parents=True)
    assert ledger.build(bare)["entities"] >= 0


def test_doc_class_rules():
    c = doc_class.classify
    assert c("https://www.paragouldcityar.gov/AgendaCenter/ViewFile/Minutes/_03092026-179", "application/pdf", 6000) == "evidence"
    assert c("https://www.paragouldcityar.gov/directory.aspx", "text/html", 9000) == "evidence"
    assert c("https://www.paragouldcityar.gov/MyAccount/ProfileCreate", "text/html", 900) == "boilerplate"
    assert c("https://www.paragouldcityar.gov/", "text/html", 3000) == "boilerplate"
    assert c("https://www.paragouldcityar.gov/calendar.aspx?view=list", "text/html", 2500) == "boilerplate"
    assert c("https://www.paragouldcityar.gov/183/Burn-Permits", "text/html", 8600) == "reference"
    assert c("https://transparency.arkansas.gov/payments.php?tab=byvendor", "text/html", 1040) == "reference"  # empty JS shell: the data needs a manual CSV export
    assert c("https://www.arkansasethics.com/wp-content/uploads/2025/04/Registration-Form.pdf", "application/pdf", 0) == "reference"
    assert c("https://api.usaspending.gov/api/v2/x#request=1#readable-rendering", "text/plain", 500) == "evidence"
    assert c("https://api.usaspending.gov/api/v2/x#request=1", "application/json", 0) == "data"
    assert c("https://www.irs.gov/pub/irs-soi/eo_ar.csv", "text/csv", 5_000_000) == "data"
    assert c("https://example.gov/table.bin", "text/csv", 40) == "evidence" and c("https://example.gov/text.bin", "text/plain", 40) == "evidence"
    assert c("https://greenecounty.arkansas.gov/quorum-court/", "text/html", 6500) == "evidence"


def test_superseded_captures_and_noise_fact_purge():
    captures = [{"url": "https://x.gov/directory.aspx", "sha256": "old", "content_type": "text/html", "captured_at": "2026-01-01"},
                {"url": "https://x.gov/directory.aspx", "sha256": "new", "content_type": "text/html", "captured_at": "2026-02-01"},
                {"url": "https://x.gov/MyAccount", "sha256": "junk", "content_type": "text/html", "captured_at": "2026-02-01"}]
    classes = doc_class.classify_captures(captures, {"old": 5000, "new": 5000, "junk": 5000})
    assert classes == {"old": "superseded", "new": "evidence", "junk": "boilerplate"}
    facts = [{"id": "1", "status": "proposed", "source": {"sha256": "junk"}}, {"id": "2", "status": "proposed", "source": {"sha256": "new"}},
             {"id": "3", "status": "confirmed", "source": {"sha256": "junk"}}, {"id": "4", "status": "proposed", "source": {"sha256": "unknown"}}]
    kept, dropped = doc_class.drop_noise_facts(facts, classes)
    assert dropped == 1 and [f["id"] for f in kept] == ["2", "3", "4"]  # reviewed facts and unknown sources are never dropped
