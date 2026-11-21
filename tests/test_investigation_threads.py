import json
import re
import sqlite3
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from casefile_db import SCHEMA
import investigation_threads as it
import server
import web_security

BANNED = re.compile(
    r"\b(liar|lied|lying|perjur\w*|forg\w+|violat\w+|guilty|illegal|unlawful|corrupt\w*|fabricat\w+|manufactur\w+)\b",
    re.I,
)


def _assert_neutral(text: str) -> None:
    assert not BANNED.search(text), f"Accusatory wording found: {text}"


def _seed_thread_evidence(evidence: Path) -> None:
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "casefile.json").write_text(json.dumps({"jurisdiction": ["Paragould", "Arkansas"]}))
    raw = evidence / "raw"
    raw.mkdir()
    api = evidence / "api"
    api.mkdir()

    dir_html = raw / "directory.html"
    dir_html.write_text(
        """
        <ul>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=1">Alice Smith</a>
            <div class="d-sm-block d-none">Chief of Police</div>
            <ul class="departments"><li><a href="/m/directory/department?did=10">Police Department</a></li></ul>
          </li>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=2">Bob Jones</a>
            <div class="d-sm-block d-none">Chief of Police</div>
            <ul class="departments"><li><a href="/m/directory/department?did=10">Police Department</a></li></ul>
          </li>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=3">Carol White</a>
            <div class="d-sm-block d-none">Sample Valley Chamber of Commerce</div>
            <ul class="departments"><li><a href="/m/directory/department?did=12">Economic Development Corporation</a></li></ul>
          </li>
          <li class="list-group-item">
            <a class="fw-bold no-underline-link" href="/m/directory/employee?eid=4">Dana Green</a>
            <div class="d-sm-block d-none">Mayor</div>
            <ul class="departments"><li><a href="/m/directory/department?did=1">Mayor's Office</a></li></ul>
          </li>
        </ul>
        """,
        encoding="utf-8",
    )

    minutes_text = (
        "COUNCIL MEETING August 10, 2026 Those present were Dana Green and Evan Black. "
        "Finance reported a motion to transfer $196,058.23 from the EDC fund to the General Fund for police cruisers. "
        "Finance reported a $5 million CD placed with RiverBank at 4.25% APR, and the authorized signers are Dana Green and Alice Smith."
    )

    db = sqlite3.connect(evidence / "search.sqlite")
    db.execute(
        "CREATE VIRTUAL TABLE documents USING fts5(url, title, content, source_family, captured_at, raw_file, sha256, content_type)"
    )
    db.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("https://city.example.gov/directory.aspx", "directory.aspx", "Directory", "city", "2026-08-15", str(dir_html), "h1", "text/html"),
    )
    db.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("https://city.example.gov/AgendaCenter/ViewFile/Minutes/_08102026-10", "_08102026-10", minutes_text, "city", "2026-08-10", str(raw / "m.pdf"), "h2", "application/pdf"),
    )
    db.commit()
    db.close()

    (api / "propublica-1.json").write_text(json.dumps({
        "organization": {"ein": 111111111, "name": "Sample Chamber Of Commerce", "address": "PO BOX 124", "city": "Sample City", "state": "AR"},
        "filings_with_data": [{"tax_prd_yr": 2024, "totrevenue": 500000, "compnsatncurrofcr": 90000, "pdf_url": "https://example.org/990.pdf"}],
    }), encoding="utf-8")
    (api / "propublica-2.json").write_text(json.dumps({
        "organization": {"ein": 222222222, "name": "Sample Economic Development Corp", "address": "PO BOX 124", "city": "Sample City", "state": "AR"},
        "filings_with_data": [],
    }), encoding="utf-8")

    (evidence / "discrepancy-flags.json").write_text(json.dumps([
        {
            "id": "flag-agenda-1",
            "kind": "agenda-only",
            "status": "open",
            "tier": 2,
            "message": "The agenda lists a property at 500 Oak Street that the minutes never mention.",
            "link": {"detail": "2026-08-10 meeting"},
            "facts": [{"passage": "The property is located at 500 Oak Street and is owned by Sample Holdings LLC.", "source": {"ref": "https://city.example.gov/Agenda/_08102026-10"}}],
        },
        {
            "id": "flag-no-min-1",
            "kind": "no-minutes",
            "status": "open",
            "tier": 1,
            "message": "An agenda was collected for the meeting on 2026-03-23 but no minutes exist.",
            "link": {"detail": "2026-03-23 meeting"},
            "facts": [{"passage": "Special Council Agenda", "source": {"ref": "https://city.example.gov/Agenda/_03232026-5"}}],
        },
    ]), encoding="utf-8")


def test_threads_graph_and_neutral_foia_generation(tmp_path: Path):
    evidence = tmp_path / "evidence"
    _seed_thread_evidence(evidence)

    bundle = it.build_threads_and_graph(evidence)
    assert len(bundle["threads"]) == 4
    assert bundle["condemned_properties"][0]["address"] == "500 Oak Street"
    assert bundle["condemned_properties"][0]["owner"] == "Sample Holdings LLC"

    # Condemned property synced into places.json
    places = json.loads((evidence / "places.json").read_text(encoding="utf-8"))
    assert any(p["name"] == "500 Oak Street" and p["owner"] == "Sample Holdings LLC" for p in places)

    # Graph contains nodes and edges
    node_labels = {n["label"] for n in bundle["graph"]["nodes"]}
    assert {"RiverBank", "500 Oak Street", "Title: Chief of Police (Directory)"}.issubset(node_labels)
    assert len(bundle["graph"]["edges"]) >= 4
    assert all(edge["relation"] != "authorized CD signer" for edge in bundle["graph"]["edges"])
    assert all("$500k Delta grant" not in edge["relation"] for edge in bundle["graph"]["edges"])

    for th in bundle["threads"]:
        _assert_neutral(th["title"])
        _assert_neutral(th["summary"])
        _assert_neutral(th["next_action"])
        for exp in th["innocent_explanations"]:
            _assert_neutral(exp)
        for draft in th["foia_drafts"]:
            _assert_neutral(draft["description"])
            _assert_neutral(draft["request_text"])
            assert "$5,000,000 Street Department" not in draft["description"]

    first_q = it.queue_thread_foia_requests(evidence)
    assert first_q["added"] >= 4
    second_q = it.queue_thread_foia_requests(evidence)
    assert second_q["added"] == 0
    assert second_q["total_requests"] == first_q["total_requests"]


def test_thread_requests_skip_unknown_jurisdiction(tmp_path):
    result = it.queue_thread_foia_requests(tmp_path)
    assert result["added"] == 0
    assert "skipped" in result["note"]
    assert not (tmp_path / "requests.json").exists()


def test_thread_templates_are_not_shown_without_explicit_jurisdiction(tmp_path):
    evidence = tmp_path / "evidence"
    _seed_thread_evidence(evidence)
    (evidence / "casefile.json").write_text(json.dumps({"jurisdiction": ["Another city", "Arkansas"]}))
    bundle = it.build_threads_and_graph(evidence)
    assert bundle["threads"] == [] and "Paragould" in bundle["note"]


def test_threads_api_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    evidence = tmp_path / "evidence"
    _seed_thread_evidence(evidence)

    db = tmp_path / "ledger.sqlite"
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO cases VALUES ('c', '1', 'Test', NULL, '[]', '[]')")
    con.commit()
    con.close()
    targets = tmp_path / "targets.txt"
    targets.write_text("", encoding="utf-8")

    handler = server.SignalLedgerHandler
    saved = (getattr(handler, "database", None), handler.port, handler.targets, handler.visible_levels)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    handler.database, handler.port, handler.targets = db, port, targets
    handler.visible_levels = web_security.PUBLIC_LEVELS
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection("127.0.0.1", port)
        conn.request("GET", "/api/threads")
        res = conn.getresponse()
        data = json.loads(res.read())
        assert res.status == 200
        assert len(data["threads"]) == 4
        assert len(data["graph"]["nodes"]) > 0

        conn.request("POST", "/api/threads/foia", body="{}", headers={"X-Signal-Ledger": "1", "Content-Type": "application/json"})
        res2 = conn.getresponse()
        queued = json.loads(res2.read())
        assert res2.status == 200
        assert queued["status"] == "ok" and queued["added"] >= 4
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)
        handler.database, handler.port, handler.targets, handler.visible_levels = saved
