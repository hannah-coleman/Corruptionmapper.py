import json

from statement_timeline import build_statement_timeline


def test_timeline_orders_public_statements_and_shows_only_safely_linked_leads():
    statements = [
        {"id": "a", "visibility": "public", "posted": "", "recorded_at": "2025-01-01", "quote": "Undated"},
        {"id": "b", "visibility": "public", "posted": "2025-04-03", "quote": "Public quote"},
        {"id": "c", "visibility": "restricted", "posted": "2026-01-01", "quote": "Private quote"},
    ]
    statement_fact = {"id": "b", "source": {"type": "public-post"}}
    public = {"type": "statement-vs-record", "id": "one", "status": "open", "protection": "public",
              "facts": [statement_fact, {"passage": "Record text", "protection": "public",
                                        "source": {"ref": "https://example.gov", "sha256": "abc"}}]}
    private = {**public, "id": "private", "facts": [statement_fact, {"protection": "restricted", "passage": "secret"}]}
    unlabeled = {**public, "id": "unknown", "facts": [statement_fact, {"passage": "unknown"}]}
    rows = build_statement_timeline(statements, [public, private, unlabeled, {**public, "id": "flag-private", "protection": "restricted"}])
    assert [row["id"] for row in rows] == ["b", "a"]
    assert [lead["id"] for lead in rows[0]["comparisons"]] == ["one"]
    assert rows[0]["comparisons"][0]["sources"][0]["sha256"] == "abc"
    assert "secret" not in json.dumps(rows)


def test_invalid_legacy_date_remains_undated():
    rows = build_statement_timeline([{"id": "a", "visibility": "public", "posted": "bad date"}], [])
    assert rows[0]["posted"] == ""
