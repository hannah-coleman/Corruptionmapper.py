import json

from accountability_matrix import build_matrix
from discrepancy_engine import build_flags, load_flags


def fact(identifier, value, ref, digest=None):
    return {"id": identifier, "kind": "amount", "value": value, "passage": "Contract 123 paving project",
            "status": "confirmed", "subject": "paving", "attribute": "price", "protection": "public",
            "source": {"ref": ref, "sha256": digest}}


def test_source_independence_is_not_assumed_and_missing_hashes_are_not_equal(tmp_path):
    a = fact("a", "10", "https://a.example/doc")
    b = fact("b", "20", "https://b.example/doc")
    flag = build_flags([a, b])[0]
    assert flag["vector"]["source_independence"] == "independence-unverified"
    a["source"]["ref"] = ""
    b["source"]["ref"] = ""
    assert build_flags([a, b])[0]["vector"]["source_independence"] == "independence-unverified"
    a["source"]["ref"] = "https://a.example/doc"
    b["source"]["ref"] = "https://a.example/doc#page=2"
    assert build_flags([a, b])[0]["vector"]["source_independence"] == "same-document"
    b["source"] = {"ref": "https://b.example/doc", "sha256": "hash"}
    a["source"]["sha256"] = "hash"
    assert build_flags([a, b])[0]["vector"]["source_independence"] == "same-document"
    path = tmp_path / "flags.json"
    flag["vector"]["source_independence"] = "independent-sources"
    path.write_text(json.dumps([flag]))
    assert load_flags(path)[0]["vector"]["source_independence"] == "independence-unverified"


def test_matrix_withholds_nonpublic_facts_and_requests_and_only_matches_exact_hosts():
    public = build_flags([fact("a", "10", "https://agency.example/doc"), fact("b", "20", "https://other.example/doc")])[0]
    registry = [{"id": "agency", "label": "Agency", "hosts": ["agency.example"], "request_route": "Ask clerk"},
                {"id": "wrong", "label": "Wrong", "hosts": ["example"], "request_route": "Unknown"}]
    requests = [{"id": "private", "lead_id": public["id"], "agency": "Secret"},
                {"id": "public", "lead_id": public["id"], "agency": "Agency", "protection": "public"},
                {"id": "unlinked", "agency": "Other", "protection": "public"}]
    private = {**public, "id": "private", "protection": "restricted"}
    missing = {**public, "id": "missing", "protection": None}
    mixed = {**public, "id": "mixed", "facts": [{**public["facts"][0], "protection": "restricted"}]}
    rows = build_matrix([public, private, missing, mixed], registry, requests)
    assert len(rows) == 1
    assert rows[0]["possible_custodians"] == [{"agency": "Agency", "route": "Ask clerk"}]
    assert [r["id"] for r in rows[0]["requests"]] == ["public"]
    assert rows[0]["sources"][0]["passage"] and "?" in rows[0]["question"]
    assert build_matrix([public], [], [])[0]["possible_custodians"] == []


def test_matrix_preserves_comparison_context_and_fact_review_status():
    first = {**fact("a", "10", "https://a.example/doc", "first-hash"), "unit": "USD", "page": 2}
    second = {**fact("b", "20", "https://b.example/doc", "second-hash"), "status": "proposed"}
    flag = build_flags([first, second])[0]
    row = build_matrix([flag], [], [])[0]

    assert row["link"] == {"basis": "reviewer-linked", "detail": "paving | price"}
    assert row["vector"]["fact_review"] == "one-confirmed"
    assert row["vector"]["source_independence"] == "independence-unverified"
    assert [(source["value"], source["status"], source["page"]) for source in row["sources"]] == [
        ("10", "confirmed", 2), ("20", "proposed", None)
    ]
    assert row["sources"][0]["sha256"] == "first-hash"

    legacy = build_matrix([{"id": "legacy", "protection": "public", "facts": []}], [], [])[0]
    assert legacy["link"] == {} and legacy["vector"] == {} and legacy["sources"] == []
