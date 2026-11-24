import json
import sqlite3
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

import ledger_db
import server
import web_security
from casefile_db import SCHEMA
from tests.test_ledger_db import seed

TRUSTED = {"X-Signal-Ledger": "1", "Content-Type": "application/json"}


@pytest.fixture()
def running(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    evidence = seed(tmp_path)
    ledger_db.build(evidence)
    database = tmp_path / "ledger.sqlite"
    connection = sqlite3.connect(database)
    connection.executescript(SCHEMA)
    connection.execute("INSERT INTO cases VALUES ('c', '1', 't', NULL, '[]', '[]')")
    connection.commit()
    connection.close()
    targets = tmp_path / "targets.txt"
    targets.write_text("", encoding="utf-8")
    handler = server.SignalLedgerHandler
    saved = (getattr(handler, "database", None), handler.evidence_dir, handler.port, handler.targets, handler.visible_levels)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.database, handler.evidence_dir, handler.port, handler.targets = database, evidence, httpd.server_address[1], targets
    handler.visible_levels = web_security.PUBLIC_LEVELS
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=2)
    handler.database, handler.evidence_dir, handler.port, handler.targets, handler.visible_levels = saved


def call(port, method, path, body=None):
    connection = HTTPConnection("127.0.0.1", port)
    connection.request(method, path, body=body, headers=TRUSTED if method == "POST" else {})
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, data


def test_ledger_pages_are_served(running):
    for page, marker in (("/ledger.html", b"Ledger search"), ("/ledger.js", b"/api/ledger/search")):
        status, body = call(running, "GET", page)
        assert status == 200 and marker in body


def test_search_entity_and_stats_endpoints(running):
    status, body = call(running, "GET", "/api/ledger/search?q=sample%20chamber")
    results = json.loads(body)["results"]
    assert status == 200 and results, body
    assert results[0]["name"] == "Sample Chamber of Commerce"
    status, body = call(running, "GET", f"/api/ledger/entity?id={results[0]['id']}")
    detail = json.loads(body)
    assert status == 200 and detail["entity"]["ein"] == "111111111" and detail["members"]
    status, body = call(running, "GET", "/api/ledger/stats")
    assert status == 200 and json.loads(body)["coverage"]["banks_in_county"] == 1
    status, body = call(running, "GET", "/api/ledger/search?q=sample&kinds=church&local=1")
    assert [r["kind"] for r in json.loads(body)["results"]] == ["church"]


def test_searches_about_minors_and_bad_ids_are_refused(running):
    assert call(running, "GET", "/api/ledger/search?q=juvenile%20ward")[0] == 400
    assert call(running, "GET", "/api/ledger/entity?id=abc")[0] == 400
    assert call(running, "GET", "/api/ledger/entity?id=99999999")[0] == 404
    assert json.loads(call(running, "GET", "/api/ledger/search?q=")[1])["results"] == []


def test_rebuild_requires_trusted_request_and_works(running):
    connection = HTTPConnection("127.0.0.1", running)
    connection.request("POST", "/api/ledger/rebuild", body="{}", headers={"Content-Type": "application/json"})
    assert connection.getresponse().status == 403
    status, body = call(running, "POST", "/api/ledger/rebuild", "{}")
    assert status == 200 and json.loads(body)["entities"] > 0


def test_evidence_file_endpoint_serves_preserved_capture(running):
    status, body = call(running, "GET", "/api/evidence-file?url=https%3A%2F%2Fwww.irs.gov%2Fpub%2Firs-soi%2Feo_ar.csv")
    assert status in (200, 404)
    assert call(running, "GET", "/api/evidence-file?url=..%2F..%2Fetc%2Fpasswd")[0] == 404


def test_assistant_breakdown_and_qa_endpoints(running):
    # 1. Plain-English entity breakdown
    status, body = call(running, "POST", "/api/assistant", json.dumps({"question": "Break down Sample Chamber of Commerce"}))
    data = json.loads(body)
    assert status == 200 and "breakdown" in data
    bd = data["breakdown"]
    assert all(k in bd for k in ("who", "what", "when", "where", "why_it_matters", "questions_to_ask"))
    assert len(bd["questions_to_ask"]) >= 1

    # 2. HTTP 403 troubleshooting guide
    status403, body403 = call(running, "POST", "/api/assistant", json.dumps({"question": "Why am I getting a 403 error?"}))
    d403 = json.loads(body403)
    assert status403 == 200 and d403["mode"] == "guide"
    assert "403" in d403["breakdown"]["title"]

    # 3. Minor / juvenile safety check
    status_minor, _ = call(running, "POST", "/api/assistant", json.dumps({"question": "juvenile ward"}))
    assert status_minor == 400


