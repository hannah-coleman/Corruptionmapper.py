import hashlib
import json
import sqlite3

import autopopulate
import facts


def _capture(evidence, name, text, url):
    raw = evidence / "raw" / name
    raw.parent.mkdir(parents=True, exist_ok=True)
    data = f"<html><body>{text}</body></html>".encode()
    raw.write_bytes(data)
    return {"status": "collected", "url": url, "raw_file": str(raw), "content_type": "text/html",
            "sha256": hashlib.sha256(data).hexdigest(), "captured_at": "2026-01-01T00:00:00+00:00"}


def test_ingest_registers_indexes_extracts_and_is_idempotent(tmp_path):
    evidence = tmp_path / "evidence"
    items = [
        _capture(evidence, "a.bin", "The council approved the Main Street paving contract for $100,000 on March 3, 2025.", "https://example.gov/a"),
        _capture(evidence, "b.bin", "The council approved the Main Street paving contract for $250,000 on March 3, 2025.", "https://example.gov/b"),
    ]
    (evidence / "manifest.jsonl").write_text("\n".join(json.dumps(i) for i in items) + "\n", encoding="utf-8")

    first = autopopulate.ingest(evidence)
    assert first["captures"] == 2 and first["indexed"] == 2 and first["records_added"] == 2
    assert first["facts_proposed"] > 0
    assert first["foia_requests"]["added"] == 0
    assert not (evidence / "requests.json").exists()
    records = json.loads((evidence / "records.json").read_text())
    assert all(r["protection"] == "public" for r in records)
    assert all(f["status"] == "proposed" for f in facts.load_facts(evidence / "facts.json"))

    second = autopopulate.ingest(evidence)
    assert second["records_added"] == 0 and second["facts_proposed"] == 0


def test_tampered_capture_is_rejected(tmp_path):
    evidence = tmp_path / "evidence"
    item = _capture(evidence, "a.bin", "Budget $5,000", "https://example.gov/a")
    (evidence / "manifest.jsonl").write_text(json.dumps(item) + "\n", encoding="utf-8")
    (evidence / "raw" / "a.bin").write_bytes(b"changed")
    summary = autopopulate.ingest(evidence)
    assert summary["captures"] == 0 and summary["rejected_failed_integrity"] == 1


def test_ingest_searches_and_extracts_collected_text_and_csv(tmp_path):
    evidence = tmp_path / "evidence"
    raw_dir = evidence / "raw"
    raw_dir.mkdir(parents=True)
    items = []
    for name, content_type, text in [
        ("text.bin", "text/plain", "The council approved $5,000 on March 3, 2025."),
        ("table.bin", "text/csv", "agency,amount\nExample Agency,$6,000\n"),
    ]:
        raw = raw_dir / name
        data = text.encode("utf-8")
        raw.write_bytes(data)
        items.append({"status": "collected", "url": f"https://example.gov/{name}",
                      "raw_file": str(raw), "content_type": content_type,
                      "sha256": hashlib.sha256(data).hexdigest()})
    (evidence / "manifest.jsonl").write_text("\n".join(map(json.dumps, items)), encoding="utf-8")

    summary = autopopulate.ingest(evidence)
    with sqlite3.connect(evidence / "search.sqlite") as db:
        matches = db.execute(
            "SELECT url FROM documents WHERE content MATCH 'Agency'").fetchall()
    assert matches == [("https://example.gov/table.bin",)]
    assert summary["unreadable_or_scanned"] == []
    assert summary["facts_proposed"] > 0
    assert any(f["source"]["ref"] == "https://example.gov/text.bin"
               for f in facts.load_facts(evidence / "facts.json"))


def test_statement_comparison_receives_only_public_inputs(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "statements.json").write_text(json.dumps([
        {"id": "public", "visibility": "public", "quote": "Quote", "author": "Official", "url": "https://example.gov"},
        {"id": "private", "visibility": "restricted", "quote": "Private"},
    ]))
    monkeypatch.setattr(autopopulate.facts_module, "load_facts", lambda path: [
        {"id": "p", "protection": "public"},
        {"id": "r", "protection": "restricted"},
        {"id": "u"},
    ])
    seen = []
    monkeypatch.setattr(autopopulate.public_statements, "compare",
                        lambda statements, facts: seen.append((statements, facts)) or [])
    monkeypatch.setattr(autopopulate.discrepancy_engine, "scan",
                        lambda *args: {"flags": 0, "added": 0, "marked_stale": 0})
    autopopulate.ingest(evidence)
    assert [item["id"] for item in seen[0][0]] == ["public"]
    assert [item["id"] for item in seen[0][1]] == ["p"]
