import json
import hashlib
from urllib.request import Request

import pytest

import open_data


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self, _limit=None):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _fake_open(request, timeout=30):
    url = request.full_url
    if "usaspending" in url:
        return FakeResponse(json.dumps({"results": [{"Award ID": "X1", "Recipient Name": "ACME LLC", "Award Amount": 1500.5,
                                                       "Awarding Agency": "DoD", "Start Date": "2025-02-03", "Description": "REPAIR"}],
                                        "page_metadata": {"hasNext": False}}).encode())
    if url.endswith("search.json?q=Paragould&state%5Bid%5D=AR"):
        return FakeResponse(json.dumps({"organizations": [{"ein": 123, "name": "Test Org", "city": "Paragould", "state": "AR"}]}).encode())
    if "/organizations/" in url:
        return FakeResponse(json.dumps({"organization": {"name": "Test Org", "ein": 123},
                                        "filings_with_data": [{"tax_prd_yr": 2023, "totrevenue": 100000}]}).encode())
    raise AssertionError(f"unexpected URL {url}")


def test_collect_all_preserves_responses_with_provenance_and_skips_duplicates(tmp_path, monkeypatch):
    monkeypatch.delenv("FEC_API_KEY", raising=False)
    monkeypatch.setattr(open_data, "open_public", _fake_open)
    monkeypatch.setattr(open_data.time, "sleep", lambda _s: None)
    filings = []
    monkeypatch.setattr(open_data.irs990_officers, "collect_officers", lambda _path, eins: filings.append(eins) or {
        "eligible_filings": 2, "fetched": 2, "already_have": 0, "errors": []})
    stats = open_data.collect_all(tmp_path / "evidence", delay=0)
    assert stats["new_captures"] >= 3
    assert stats["form_990"]["fetched"] == 2 and filings == [{"000000123"}]
    assert stats["campaign_finance"] == "Not run; researcher did not opt in."
    manifest = [json.loads(line) for line in (tmp_path / "evidence" / "api-manifest.jsonl").read_text().splitlines()]
    assert all(item["legal_basis"] and item["sha256"] for item in manifest)
    readable = [m for m in manifest if m["method"] == "derived"]
    assert any("$1,500.50" in open(m["raw_file"]).read() for m in readable)
    assert open_data.collect_all(tmp_path / "evidence", delay=0)["new_captures"] == 0


def test_validate_scope_requires_real_supported_geography_dates_and_opt_in(tmp_path):
    scope = open_data.validate_scope({
        "city": "Austin", "state": "tx", "county": "Travis", "county_fips": "453",
        "start": "2025-01-01", "end": "2025-12-31", "include_campaign_finance": True,
    })
    assert scope["state"] == "TX" and scope["include_campaign_finance"] is True
    with pytest.raises(ValueError, match="state code"):
        open_data.validate_scope({"state": "Texas"})
    with pytest.raises(ValueError, match="FIPS"):
        open_data.validate_scope({"county_fips": "55"})
    with pytest.raises(ValueError, match="not be after"):
        open_data.validate_scope({"start": "2025-02-01", "end": "2025-01-01"})
    with pytest.raises(ValueError, match="opt-in"):
        open_data.validate_scope({"include_campaign_finance": "yes"})


def test_unapproved_host_is_refused(tmp_path):
    with pytest.raises(ValueError):
        open_data.Collector(tmp_path)._request("example.com", Request("https://example.com/"))


def test_api_key_is_never_written_to_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("FEC_API_KEY", "SECRETKEY123")
    seen = []

    def fake(request, timeout=30):
        seen.append(request.full_url)
        return FakeResponse(json.dumps({"results": [], "pagination": {"pages": 1}}).encode())

    monkeypatch.setattr(open_data, "open_public", fake)
    monkeypatch.setattr(open_data.time, "sleep", lambda _s: None)
    open_data.Collector(tmp_path / "evidence", 0).fec_contributions()
    assert any("SECRETKEY123" in url for url in seen)
    for path in (tmp_path / "evidence").rglob("*"):
        if path.is_file():
            assert "SECRETKEY123" not in path.read_text()


def test_search_history_keeps_exact_request_and_every_attempt_even_duplicate_results(tmp_path, monkeypatch):
    seen = []

    def fake(request, timeout=30):
        seen.append(request.data)
        return FakeResponse(json.dumps({"results": [{"Award ID": "X1"}],
                                        "page_metadata": {"hasNext": True}}).encode())

    monkeypatch.setattr(open_data, "open_public", fake)
    collector = open_data.Collector(tmp_path / "evidence", 0)
    collector.usaspending_awards("2025-01-01", "2025-12-31", pages=1, state="TX", county_fips="453")
    history = [json.loads(line) for line in collector.search_history.read_text().splitlines()]
    assert len(history) == 3 and collector.stats["new_captures"] == 1
    for event, body in zip(history, seen):
        assert event["request_body_utf8"].encode() == body
        assert event["request_body_sha256"] == hashlib.sha256(body).hexdigest()
        assert event["request_body"]["filters"]["place_of_performance_locations"][0]["state"] == "TX"
        assert event["returned_count"] == 1 and event["page_metadata"]["hasNext"] is True
        assert "At most 1 page" in event["collection_limit"]
        assert event["response_sha256"] and event["status"] == "response-received"


def test_failed_fec_search_does_not_expose_key_in_history_or_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("FEC_API_KEY", "sensitive-key")

    def fail(request, timeout=30):
        raise OSError("request failed for " + request.full_url)

    monkeypatch.setattr(open_data, "open_public", fail)
    collector = open_data.Collector(tmp_path, 0)
    collector.fec_contributions(cycles=(2026,), pages=1)
    event = json.loads(collector.search_history.read_text())
    assert event["status"] == "failed" and event["error_type"] == "OSError"
    assert "sensitive-key" not in collector.search_history.read_text()
    assert "sensitive-key" not in str(collector.stats)
