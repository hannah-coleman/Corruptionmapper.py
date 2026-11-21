import pytest

import public_statements as ps


def test_unsupported_amount_is_flagged_and_supported_is_not(tmp_path):
    path = tmp_path / "s.json"
    item = ps.save_statement(path, {"url": "https://example.org/p", "author": "Official", "quote": "We saved $2 million and spent $47,739.23."})
    flags = ps.compare([item], [{"kind": "amount", "value": "47739.23"}])
    assert len(flags) == 1 and "2,000,000" in flags[0]["message"]
    assert flags[0]["innocent_explanations"] and flags[0]["facts"][0]["passage"]


@pytest.mark.parametrize("entry", [{"url": "http://a.onion", "author": "x", "quote": "q"}, {"url": "https://e.org", "author": "", "quote": "q"}, {"url": "https://e.org", "author": "x", "quote": ""}])
def test_rejects_bad_statements(tmp_path, entry):
    with pytest.raises(ValueError):
        ps.save_statement(tmp_path / "s.json", entry)


def test_denial_claim_and_timing_alignment(tmp_path):
    path = tmp_path / "s.json"
    item = ps.save_statement(
        path,
        {
            "url": "https://example.gov/press/1",
            "author": "Agency Director",
            "platform": "Facebook",
            "posted": "2026-06-12",
            "quote": "Our agency has zero complaints and 100% accounted for all wards as of 2026-06-10.",
        },
    )
    facts = [{"kind": "date", "value": "2026-06-08", "passage": "Agenda 2026-06-08", "source": {"ref": "https://x.gov/a.pdf", "title": "Agenda"}}]
    open_flags = [{"id": "f1", "kind": "no-minutes", "status": "open", "message": "Minutes missing", "link": {"detail": "2026-06-05 (#184)"}, "facts": [{"source": {"ref": "https://x.gov/b.pdf", "title": "Notice"}}]}]
    flags = ps.compare([item], facts, flags=open_flags)
    kinds = {f["kind"] for f in flags}
    assert "statement-denial-or-zero-claim" in kinds
    assert "statement-timing" in kinds
    assert all(f["innocent_explanations"] and f["next_action"] for f in flags)


def test_date_mentioned_in_quote_is_not_described_as_statement_date(tmp_path):
    item = ps.save_statement(tmp_path / "s.json", {
        "url": "https://example.gov/press", "author": "Official",
        "quote": "A meeting happened on 2025-03-01.",
    })
    facts = [{"kind": "date", "value": "2025-03-01", "source": {"ref": "https://example.gov/meeting"}}]
    assert not [flag for flag in ps.compare([item], facts) if flag["kind"] == "statement-timing"]


def test_invalid_date_and_corrupt_store_are_not_silently_overwritten(tmp_path):
    path = tmp_path / "s.json"
    with pytest.raises(ValueError, match="date"):
        ps.save_statement(path, {"url": "https://example.gov", "author": "A", "quote": "Q", "posted": "2025-02-30"})
    path.write_text("{bad")
    with pytest.raises(ValueError, match="statement store"):
        ps.save_statement(path, {"url": "https://example.gov", "author": "A", "quote": "Q"})
    assert path.read_text() == "{bad"
