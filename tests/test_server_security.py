import json
import sqlite3
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import server
import web_security
from casefile_db import SCHEMA


@pytest.fixture
def running(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "records.json").write_text(json.dumps([
        {"id": "pub", "title": "Public", "protection": "public"},
        {"id": "res", "title": "Restricted", "protection": "restricted"},
        {"id": "unl", "title": "Unlabeled"},
    ]), encoding="utf-8")
    database = tmp_path / "ledger.sqlite"
    connection = sqlite3.connect(database)
    connection.executescript(SCHEMA)
    connection.execute("INSERT INTO cases VALUES ('c', '1', 't', NULL, '[]', '[]')")
    connection.execute("INSERT INTO entities VALUES ('e1', 'c', 'Open Office', 'Government', 'public', 'public-graph', 'fact', 'visible', 0, 0)")
    connection.execute("INSERT INTO entities VALUES ('e2', 'c', 'Protected Witness', 'Person', 'restricted', 'restricted-vault', 'fact', 'hidden', 0, 0)")
    connection.execute("INSERT INTO relationships VALUES ('r1', 'c', 'e1', 'e2', 'contacted', 'fact', '[]')")
    connection.commit()
    connection.close()
    targets = tmp_path / "targets.txt"
    targets.write_text("https://www.sos.arkansas.gov/\n", encoding="utf-8")
    registry = tmp_path / "source_registry.json"
    registry.write_text(json.dumps([{
        "id": "arkansas-sos", "hosts": ["www.sos.arkansas.gov"],
        "access_method": "manual-or-request", "access_note": "Manual lookup only.",
    }]), encoding="utf-8")

    handler = server.SignalLedgerHandler
    saved = (getattr(handler, "database", None), handler.evidence_dir, handler.port, handler.targets, handler.registry, handler.visible_levels)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    handler.database, handler.evidence_dir, handler.port, handler.targets, handler.registry = database, evidence, port, targets, registry
    handler.visible_levels = web_security.PUBLIC_LEVELS
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield port, tmp_path
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=2)
    handler.database, handler.evidence_dir, handler.port, handler.targets, handler.registry, handler.visible_levels = saved


def request(port, method, path, body=None, headers=None):
    connection = HTTPConnection("127.0.0.1", port)
    connection.request(method, path, body=body, headers=headers or {})
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, data


TRUSTED = {"X-Signal-Ledger": "1", "Content-Type": "application/json"}


def test_static_serving_is_limited_to_the_allowlist(running):
    port, tmp_path = running
    (tmp_path.parent / "outside-probe.js").write_text("// secret", encoding="utf-8")
    (tmp_path / "other.js").write_text("// not listed", encoding="utf-8")
    status, page = request(port, "GET", "/")
    assert status == 200 and b"Signal Ledger" in page
    assert request(port, "GET", "/../outside-probe.js")[0] == 404
    assert request(port, "GET", "/%2e%2e/outside-probe.js")[0] == 404
    assert request(port, "GET", "/other.js")[0] == 404


def test_case_endpoint_feeds_ui_initialization(running):
    port, _ = running
    status, body = request(port, "GET", "/api/case")
    assert status == 200 and json.loads(body)["title"] == "t"


def test_request_deadlines_endpoint_responds(running):
    port, _ = running
    status, body = request(port, "GET", "/api/request-deadlines")
    assert status == 200 and isinstance(json.loads(body), list)


def test_statement_timeline_reads_only_public_entries_from_configured_directory(running):
    port, tmp_path = running
    status, body = request(port, "POST", "/api/statements", body=json.dumps({
        "url": "https://example.gov/release", "author": "Official", "posted": "2025-03-01", "quote": "A public statement."
    }), headers=TRUSTED)
    assert status == 200
    path = tmp_path / "evidence" / "statements.json"
    assert path.exists()
    entries = json.loads(path.read_text())
    entries.append({"visibility": "restricted", "quote": "private"})
    path.write_text(json.dumps(entries))
    status, body = request(port, "GET", "/api/statement-timeline")
    assert status == 200 and len(json.loads(body)) == 1 and b"private" not in body
    path.write_text("{broken")
    assert request(port, "GET", "/api/statement-timeline")[0] == 500


def test_search_history_uses_configured_evidence_and_reports_invalid_data(running):
    port, tmp_path = running
    status, body = request(port, "GET", "/api/search-history")
    assert status == 200 and json.loads(body)["searches"] == []
    path = tmp_path / "evidence" / "api-search-history.jsonl"
    path.write_text(json.dumps({"status": "response-received", "url": "https://example.gov/"}) + "\n")
    status, body = request(port, "GET", "/api/search-history")
    assert status == 200 and json.loads(body)["searches"][0]["url"] == "https://example.gov/"
    path.write_text("invalid\n")
    status, body = request(port, "GET", "/api/search-history")
    assert status == 500 and "Could not read" in json.loads(body)["error"]


def test_accountability_matrix_uses_configured_directory_and_excludes_private_data(running):
    port, tmp_path = running
    flags = [
        {"id": "open", "message": "Public lead", "protection": "public",
         "link": {"basis": "shared-identifier", "detail": "contract:123"},
         "vector": {"fact_review": "unconfirmed", "source_independence": "independent-sources"},
         "facts": [{"protection": "public", "passage": "Public text", "value": "0", "status": "proposed", "page": 2,
                    "source": {"ref": "https://www.sos.arkansas.gov/a"}}]},
        {"id": "secret", "message": "Private text", "protection": "restricted"},
    ]
    (tmp_path / "evidence" / "discrepancy-flags.json").write_text(json.dumps(flags))
    (tmp_path / "evidence" / "requests.json").write_text(json.dumps([{"lead_id": "open", "agency": "Private request"}]))
    status, body = request(port, "GET", "/api/accountability-matrix")
    assert status == 200
    rows = json.loads(body)["rows"]
    assert [row["id"] for row in rows] == ["open"]
    assert rows[0]["link"]["detail"] == "contract:123"
    assert rows[0]["vector"]["source_independence"] == "independence-unverified"
    assert (rows[0]["sources"][0]["value"], rows[0]["sources"][0]["status"], rows[0]["sources"][0]["page"]) == ("0", "proposed", 2)
    assert b"Private" not in body
    for path in ("/api/counsel-packet", "/api/counsel-packet-print", "/api/case-review/packet"):
        assert request(port, "GET", path)[0] == 404


def test_ledger_routes_use_configured_evidence_directory(running):
    port, tmp_path = running
    status, body = request(port, "POST", "/api/ledger/rebuild", body=b"{}", headers=TRUSTED)
    assert status == 200 and json.loads(body)["status"] == "ok"
    assert (tmp_path / "evidence" / "ledger.sqlite").is_file()
    status, body = request(port, "GET", "/api/ledger/stats")
    assert status == 200 and "built_at" in json.loads(body)


def test_collection_pipeline_validates_scope_and_queues_work(running, monkeypatch):
    import jobs

    port, _ = running
    queued = []
    monkeypatch.setattr(jobs, "submit", lambda name, work: queued.append((name, work)) or {"id": "job1", "status": "queued"})
    status, data = request(port, "POST", "/api/collect-approved", body=json.dumps({
        "city": "Austin", "state": "TX", "county": "Travis", "county_fips": "453",
        "start": "2025-01-01", "end": "2025-12-31",
    }), headers=TRUSTED)
    assert status == 202 and json.loads(data)["job"]["id"] == "job1"
    assert queued[0][0].startswith("collection:")
    status, _ = request(port, "POST", "/api/collect-approved", body=json.dumps({
        "city": "Dallas", "state": "TX", "county": "Dallas", "county_fips": "113",
        "start": "2025-01-01", "end": "2025-12-31",
    }), headers=TRUSTED)
    assert status == 202 and queued[0][0] != queued[1][0]
    assert request(port, "POST", "/api/collect-approved", body=json.dumps({"state": "Texas"}), headers=TRUSTED)[0] == 400


def test_manual_only_sources_are_not_fetched():
    allowed, skipped = server.split_collection_targets(
        ["https://city.example.gov/minutes.pdf", "https://caseinfo.arcourts.gov/cconnect/"],
        Path(__file__).parent.parent / "source_registry.json",
    )
    assert allowed == ["https://city.example.gov/minutes.pdf"]
    assert len(skipped) == 1 and skipped[0]["status"] == "not-collected"
    assert "manual" in skipped[0]["reason"].lower() or "search by hand" in skipped[0]["reason"].lower()


def test_unexpected_host_header_is_rejected(running):
    port, _ = running
    assert request(port, "GET", "/api/health", headers={"Host": "evil.example"})[0] == 403
    assert request(port, "GET", "/api/health")[0] == 200


def test_posts_require_csrf_header_and_same_origin(running):
    port, _ = running
    assert request(port, "POST", "/api/backup")[0] == 403
    assert request(port, "POST", "/api/backup", headers={"Origin": "http://evil.example", **TRUSTED})[0] == 403
    assert request(port, "POST", "/api/historical-archive-search", body=b"{}", headers={"Content-Type": "application/json"})[0] == 403


def test_archive_search_validates_payload_before_access(running):
    port, _ = running
    status, data = request(port, "POST", "/api/historical-archive-search",
                           body=json.dumps({"query": "Paragould", "start_date": "2025-01-01", "end_date": "1900-01-01"}),
                           headers=TRUSTED)
    assert status == 400
    assert "Start date must not be after end date" in json.loads(data)["error"]


def test_archive_search_route_indexes_and_returns_archive_results(running, monkeypatch):
    port, tmp_path = running
    other_dir = tmp_path / "other-working-directory"
    other_dir.mkdir()
    monkeypatch.chdir(other_dir)
    expected = {
        "query": "Paragould",
        "archives": [
            {"archive": "Arkansas State Archives Digital Archives", "pages_searched": 1},
            {"archive": "Library of Congress, Chronicling America", "pages_searched": 1},
        ],
        "pages_preserved": 1,
        "catalog_only": 0,
        "errors": [],
    }
    indexed = {"indexed": 2, "facts_proposed": 1, "discrepancies": {"flags": 3, "added": 1}}
    paths = []

    def search(_query, evidence_dir, *_args, **_kwargs):
        paths.append(evidence_dir)
        return expected

    monkeypatch.setattr("historical_archives.search_archives", search)
    monkeypatch.setattr(server.SignalLedgerHandler, "run_autopopulate", lambda _self: indexed)
    status, data = request(port, "POST", "/api/historical-archive-search",
                           body=json.dumps({"query": "Paragould"}), headers=TRUSTED)

    assert status == 200
    payload = json.loads(data)["result"]
    assert payload["archives"] == expected["archives"]
    assert payload["ingest"] == indexed
    assert paths == [tmp_path / "evidence"]
    assert (tmp_path / "evidence" / "audit.jsonl").exists()
    assert not (other_dir / "evidence").exists()


def test_oversized_json_body_is_rejected(running):
    port, _ = running
    status, _ = request(port, "POST", "/api/claims", body=b"{}", headers={**TRUSTED, "Content-Length": "5000000"})
    assert status == 400


def test_collect_rejects_urls_outside_approved_scope(running):
    port, _ = running
    payload = json.dumps({"urls": ["http://169.254.169.254/latest/meta-data/"]})
    status, data = request(port, "POST", "/api/collect", body=payload, headers=TRUSTED)
    assert status == 400
    assert "approved" in json.loads(data)["error"]


def test_protected_material_is_withheld_by_default(running):
    port, _ = running
    evidence = json.loads(request(port, "GET", "/api/evidence-live")[1])
    assert [r["id"] for r in evidence] == ["pub"]
    entities = json.loads(request(port, "GET", "/api/entities")[1])
    assert [e["id"] for e in entities] == ["e1"]
    assert json.loads(request(port, "GET", "/api/relationships")[1]) == []
    assert json.loads(request(port, "GET", "/api/search?q=Protected")[1]) == []
    assert len(json.loads(request(port, "GET", "/api/search?q=Open")[1])) == 1


def test_upload_roundtrip_preserves_file_and_hash(running):
    port, tmp_path = running
    boundary = "XBOUNDARYX"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"title\"\r\n\r\nMinutes\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"../minutes.txt\"\r\nContent-Type: text/plain\r\n\r\nhello bytes\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    headers = {"X-Signal-Ledger": "1", "Content-Type": f"multipart/form-data; boundary={boundary}"}
    status, data = request(port, "POST", "/api/evidence-upload", body=body, headers=headers)
    assert status == 200, data
    record = json.loads(data)["record"]
    assert record["title"] == "Minutes"
    assert record["protection"] == "restricted"
    assert record["original_filename"] == "minutes.txt"
    assert Path(record["stored_file"]).read_bytes() == b"hello bytes"


def test_text_search_filters_by_agency_and_kind(running, monkeypatch):
    port, tmp_path = running
    database = sqlite3.connect(tmp_path / "evidence" / "search.sqlite")
    database.execute("CREATE VIRTUAL TABLE documents USING fts5(url, title, content, source_family, captured_at, raw_file, sha256, content_type)")
    database.executemany("INSERT INTO documents VALUES (?, ?, ?, '', '', '', '', ?)", [
        ("https://city.example.gov/minutes.pdf", "minutes", "paving contract approved", "application/pdf"),
        ("https://city.example.gov/news", "news", "paving contract news", "text/html"),
        ("https://other.example.gov/news", "other", "paving contract elsewhere", "text/html"),
    ])
    database.commit()
    database.close()
    (tmp_path / "registry.json").write_text(json.dumps([{"id": "city", "hosts": ["city.example.gov"]}]), encoding="utf-8")
    monkeypatch.setattr(server.SignalLedgerHandler, "registry", tmp_path / "registry.json")
    monkeypatch.setattr(server.SignalLedgerHandler, "search_database", tmp_path / "evidence" / "search.sqlite")
    urls = lambda query: sorted(r["url"] for r in json.loads(request(port, "GET", f"/api/search-text?{query}")[1]))
    assert len(urls("q=paving")) == 3
    assert urls("q=paving&agency=city") == ["https://city.example.gov/minutes.pdf", "https://city.example.gov/news"]
    assert urls("q=paving&agency=city&kind=pdf") == ["https://city.example.gov/minutes.pdf"]
    question_urls = urls("q=Where%20are%20the%20paving%20minutes%3F&mode=question")
    assert question_urls == ["https://city.example.gov/minutes.pdf"]
    assert request(port, "GET", "/api/search-text?q=paving&agency=nope")[0] == 400


def upload(port, name, content, protection=None):
    boundary = "XBX"
    extra = f"--{boundary}\r\nContent-Disposition: form-data; name=\"protection\"\r\n\r\n{protection}\r\n" if protection else ""
    body = (extra + f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: text/plain\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    status, data = request(port, "POST", "/api/evidence-upload", body=body, headers={"X-Signal-Ledger": "1", "Content-Type": f"multipart/form-data; boundary={boundary}"})
    assert status == 200, data
    return json.loads(data)["record"]


def post_json(port, path, payload):
    status, data = request(port, "POST", path, body=json.dumps(payload), headers=TRUSTED)
    return status, json.loads(data)


def test_fact_extraction_review_flow_and_default_protection(running, monkeypatch):
    port, tmp_path = running
    record = upload(port, "notes.txt", b"The county approved $5,000 on May 5, 2025 by a vote of 4-1.")
    status, summary = post_json(port, "/api/facts/extract", {"evidence_id": record["id"]})
    assert status == 200 and summary["added"] == 3 and summary["protection"] == "restricted"
    assert post_json(port, "/api/facts/extract", {"evidence_id": record["id"]})[1]["added"] == 0

    connection = HTTPConnection("127.0.0.1", port)
    connection.request("GET", "/api/facts")
    response = connection.getresponse()
    assert json.loads(response.read()) == [] and response.getheader("X-Protected-Withheld") == "3"
    connection.close()

    monkeypatch.setattr(server.SignalLedgerHandler, "visible_levels", web_security.ALL_LEVELS)
    facts = json.loads(request(port, "GET", "/api/facts?kind=amount")[1])
    assert len(facts) == 1 and "$5,000" in facts[0]["passage"] and facts[0]["status"] == "proposed"

    fact_id = facts[0]["id"]
    assert post_json(port, f"/api/facts/{fact_id}/review", {"disposition": "confirmed"})[0] == 400
    status, reviewed = post_json(port, f"/api/facts/{fact_id}/review", {"disposition": "confirmed", "reviewer": "H"})
    assert status == 200 and reviewed["record"]["status"] == "confirmed"
    assert len(json.loads(request(port, "GET", "/api/facts?status=confirmed")[1])) == 1

    entries = [json.loads(line)["action"] for line in (tmp_path / "evidence" / "audit.jsonl").read_text().splitlines()]
    assert {"facts-extracted", "fact-reviewed"} <= set(entries)


def test_extraction_refuses_tampered_files_and_unknown_sources(running):
    port, _ = running
    record = upload(port, "notes.txt", b"Paid $1 on May 5, 2025.")
    Path(record["stored_file"]).write_bytes(b"tampered")
    status, payload = post_json(port, "/api/facts/extract", {"evidence_id": record["id"]})
    assert status == 400 and "Integrity" in payload["error"]
    assert post_json(port, "/api/facts/extract", {"url": "https://nowhere.example/x"})[0] == 400
    assert post_json(port, "/api/facts/extract", {})[0] == 400


def test_manual_fact_requires_source_and_name(running, monkeypatch):
    port, _ = running
    record = upload(port, "w.txt", b"Warrant issued 2026-02-27 by clerk.", protection="counsel")
    entry = {"evidence_id": record["id"], "kind": "date", "value": "2026-02-27", "passage": "Warrant issued 2026-02-27 by clerk."}
    assert post_json(port, "/api/facts", entry)[0] == 400
    status, saved = post_json(port, "/api/facts", {**entry, "reviewer": "H"})
    assert status == 200 and saved["record"]["protection"] == "counsel" and saved["record"]["status"] == "confirmed"
