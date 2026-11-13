import json
import re
import sqlite3
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from casefile_db import SCHEMA
import index_evidence
import person_entity_search as pes
import server
import web_security

BANNED = re.compile(
    r"\b(liar|lied|lying|perjur\w*|forg\w+|violat\w+|guilty|illegal|unlawful|corrupt\w*|fabricat\w+|manufactur\w+)\b",
    re.I,
)


def _assert_neutral_text(text: str) -> None:
    assert not BANNED.search(text), f"Accusatory wording found: {text}"


def test_html_extractor_skips_script_and_style_blocks(tmp_path: Path):
    html_file = tmp_path / "page.html"
    html_file.write_text(
        "<html><head><style>.hide{display:none}</style><script>var secretJs = 'noise';</script></head>"
        "<body><h1>City Council</h1><p>Public budget record</p></body></html>",
        encoding="utf-8",
    )
    text = index_evidence.extract_text(html_file, "text/html")
    assert "City Council" in text and "Public budget record" in text
    assert "secretJs" not in text and "display:none" not in text


def test_check_adult_query_blocks_minors_and_short_strings():
    for bad in ("", "a", "minor child", "juvenile ward", "foster child inquiry", "under 18 person"):
        with pytest.raises(ValueError):
            pes.check_adult_query(bad)

    assert pes.check_adult_query("  Mayor   Jane Doe ") == "Mayor Jane Doe"


def _seed_synthetic_evidence(evidence: Path) -> None:
    evidence.mkdir(parents=True, exist_ok=True)
    raw_dir = evidence / "raw"
    raw_dir.mkdir()
    api_dir = evidence / "api"
    api_dir.mkdir()

    dir_html = raw_dir / "directory.html"
    dir_html.write_text(
        """
        <ul>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=1">Alice Smith</a>
            <div class="d-sm-block d-none">Chief of Police</div>
            <ul class="departments"><li><a href="/m/directory/department?did=10">Police Department</a></li></ul>
            <a href="mailto:asmith@city.example.org">Email</a>
            <a href="tel:555-0100,">555-0100</a>
          </li>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=2">Bob Jones</a>
            <div class="d-sm-block d-none">Chief of Police</div>
            <ul class="departments"><li><a href="/m/directory/department?did=10">Police Department</a></li></ul>
            <a href="mailto:bjones@city.example.org">Email</a>
            <a href="tel:555-0101,">555-0101</a>
          </li>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=3">Carol White</a>
            <div class="d-sm-block d-none">Sample Valley Chamber of Commerce</div>
            <ul class="departments"><li><a href="/m/directory/department?did=12">Economic Development Corporation</a></li></ul>
            <a href="mailto:cwhite@city.example.org">Email</a>
            <a href="tel:555-0102,">555-0102</a>
          </li>
        </ul>
        """,
        encoding="utf-8",
    )

    minutes_text = (
        "COUNCIL MEETING July 13, 2026 Those present were Dana Green and Evan Black. "
        "Tim Brown was absent. Council Member Green moved to approve the agenda; seconded by Council Member Black. "
        "Roll Call: Green, yes; Black, yes. "
        "Finance reported a $5 million CD moved to RiverBank at 4.25% APR, and the authorized signers are Alice Smith and Dana Green."
    )

    council_html = raw_dir / "council.html"
    council_html.write_text(
        "<p>Dana Green Council Member Ward 1 Position 1 Evan Black Council Member Ward 2 Position 1</p>",
        encoding="utf-8",
    )

    pdf_file = raw_dir / "minutes.pdf"
    pdf_file.write_bytes(
        b"%PDF-1.4\n1 0 obj\n<< /Author (Dana Green) /CreationDate (D:20260714090000) /ModDate (D:20260714090500) >>\nendobj\n%%EOF"
    )
    (evidence / "manifest.jsonl").write_text(
        json.dumps({
            "status": "collected",
            "content_type": "application/pdf",
            "url": "https://city.example.gov/AgendaCenter/ViewFile/Minutes/_07132026-1",
            "raw_file": str(pdf_file),
            "sha256": "abc123",
        }) + "\n",
        encoding="utf-8",
    )

    db = sqlite3.connect(evidence / "search.sqlite")
    db.execute(
        "CREATE VIRTUAL TABLE documents USING fts5(url, title, content, source_family, captured_at, raw_file, sha256, content_type)"
    )
    db.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("https://city.example.gov/directory.aspx", "directory.aspx", "Alice Smith Chief of Police Bob Jones Chief of Police Carol White", "city", "2026-07-15", str(dir_html), "h1", "text/html"),
    )
    db.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("https://city.example.gov/City-Council", "City-Council", "Dana Green Council Member Ward 1 Position 1 Evan Black Council Member Ward 2 Position 1", "city", "2026-07-15", str(council_html), "h2", "text/html"),
    )
    db.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("https://city.example.gov/AgendaCenter/ViewFile/Minutes/_07132026-1", "_07132026-1", minutes_text, "city", "2026-07-14", str(pdf_file), "h3", "application/pdf"),
    )
    db.commit()
    db.close()

    # ProPublica 990 cluster sharing PO BOX 999
    (api_dir / "propublica-990-1.json").write_text(json.dumps({
        "organization": {"ein": 111111111, "name": "Valley Chamber Of Commerce", "address": "PO BOX 999", "city": "Sample City", "state": "AR", "ntee_code": "S20"},
        "filings_with_data": [{"tax_prd_yr": 2024, "totrevenue": 450000, "totassetsend": 600000, "compnsatncurrofcr": 85000, "pdf_url": "https://example.org/990-1.pdf"}],
    }), encoding="utf-8")
    (api_dir / "propublica-990-2.json").write_text(json.dumps({
        "organization": {"ein": 222222222, "name": "Valley Chamber Foundation", "address": "PO BOX 999", "city": "Sample City", "state": "AR", "ntee_code": "T20"},
        "filings_with_data": [],
    }), encoding="utf-8")
    (api_dir / "usaspending-1.json").write_text(json.dumps({
        "results": [
            {"Award ID": "A123", "Recipient Name": "Acme Paving LLC", "Award Amount": 1250000.0, "Awarding Agency": "Department of Transportation", "Description": "Highway resurfacing"},
        ]
    }), encoding="utf-8")


def test_autopopulate_extracts_roster_anomalies_motions_clusters_and_places(tmp_path: Path):
    evidence = tmp_path / "evidence"
    _seed_synthetic_evidence(evidence)

    report = pes.autopopulate_profiles(evidence)
    anomalies = report["anomalies"]
    anomaly_kinds = {a["kind"] for a in anomalies}
    assert {"directory-dual-role", "public-private-role-overlap", "shared-address-cluster"}.issubset(anomaly_kinds)
    for a in anomalies:
        _assert_neutral_text(" ".join([a["message"], a["next_action"], *a["innocent_explanations"]]))

    by_name = {p["name"]: p for p in report["profiles"]}
    assert "Alice Smith" in by_name
    assert "Bob Jones" in by_name
    assert "Carol White" in by_name
    assert "Dana Green" in by_name
    assert "RiverBank" in by_name
    assert "Valley Chamber Of Commerce" in by_name
    assert "Acme Paving LLC" in by_name

    # Council motions and roll calls
    dana = by_name["Dana Green"]
    assert dana["metrics"].get("meetings_present") == 1
    assert dana["metrics"].get("votes_yes") == 1
    assert any("RiverBank" in s for s in dana["metrics"].get("bank_signatory", []))

    evan = by_name["Evan Black"]
    assert evan["metrics"].get("motions_seconded") == 1
    assert evan["metrics"].get("votes_yes") == 1

    # Synced into places.json automatically
    places = json.loads((evidence / "places.json").read_text(encoding="utf-8"))
    place_names = {p["name"] for p in places}
    assert {"Valley Chamber Of Commerce", "Valley Chamber Foundation", "RiverBank", "Acme Paving LLC"}.issubset(place_names)


def test_search_and_register_persists_dossier_commonalties_and_hierarchy_links(tmp_path: Path):
    evidence = tmp_path / "evidence"
    _seed_synthetic_evidence(evidence)
    pes.autopopulate_profiles(evidence)

    res = pes.search_and_register(
        evidence,
        query="Acme Paving LLC",
        tier="federal",
        category="business",
        role="Road contractor",
        notes="Verify DOT paving award",
    )
    prof = res["profile"]
    assert prof["user_searched"] is True
    assert "Road contractor" in prof["roles"]
    tiers = {link["tier"] for link in prof["hierarchy_links"]}
    assert {"local", "county", "state", "federal", "national-global"}.issubset(tiers)
    sources = {link["source"] for link in prof["hierarchy_links"]}
    assert any("CourtConnect" in s for s in sources)
    assert any("Secretary of State" in s for s in sources)

    # New adult person query persists in profiles.json
    res_new = pes.search_and_register(evidence, query="Taylor Reed", tier="state", category="person", role="Registered Agent")
    assert res_new["profile"]["name"] == "Taylor Reed"
    saved = json.loads((evidence / "profiles.json").read_text(encoding="utf-8"))
    assert any(p["name"] == "Taylor Reed" and p["user_searched"] for p in saved["profiles"])


def test_profiles_api_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    evidence = tmp_path / "evidence"
    _seed_synthetic_evidence(evidence)

    database = tmp_path / "ledger.sqlite"
    con = sqlite3.connect(database)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO cases VALUES ('c', '1', 'Test Case', NULL, '[]', '[]')")
    con.commit()
    con.close()
    targets = tmp_path / "targets.txt"
    targets.write_text("", encoding="utf-8")

    handler = server.SignalLedgerHandler
    saved = (getattr(handler, "database", None), handler.port, handler.targets, handler.visible_levels)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    handler.database, handler.port, handler.targets = database, port, targets
    handler.visible_levels = web_security.PUBLIC_LEVELS
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection("127.0.0.1", port)
        conn.request("GET", "/api/profiles")
        r = conn.getresponse()
        body = json.loads(r.read())
        assert r.status == 200
        assert any(p["name"] == "Alice Smith" for p in body["profiles"])

        conn.request(
            "POST",
            "/api/profiles/search",
            body=json.dumps({"query": "minor ward", "tier": "local", "category": "person"}),
            headers={"X-Signal-Ledger": "1", "Content-Type": "application/json"},
        )
        r_bad = conn.getresponse()
        r_bad.read()
        assert r_bad.status == 400

        conn.request(
            "POST",
            "/api/profiles/search",
            body=json.dumps({"query": "Morgan Ellis", "tier": "state", "category": "official", "role": "Appointed Board Member"}),
            headers={"X-Signal-Ledger": "1", "Content-Type": "application/json"},
        )
        r_ok = conn.getresponse()
        ok_body = json.loads(r_ok.read())
        assert r_ok.status == 200
        assert ok_body["profile"]["name"] == "Morgan Ellis"
        assert ok_body["profile"]["user_searched"] is True
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)
        handler.database, handler.port, handler.targets, handler.visible_levels = saved
