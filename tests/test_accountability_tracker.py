import json
import re

import pytest

import accountability_tracker as at

BANNED = re.compile(r"\b(liar|lied|lying|perjur\w*|forg\w+|violat\w+|guilty|illegal|unlawful|corrupt\w*|fabricat\w+|manufactur\w+)\b", re.I)


def _assert_neutral(flags: list[dict]) -> None:
    for flag in flags:
        text = " ".join([flag["message"], flag["next_action"], *flag["innocent_explanations"]])
        assert not BANNED.search(text), f"Accusatory wording in flag: {text}"
        assert flag["facts"] and flag["innocent_explanations"] and flag["next_action"]


def test_reconcile_cohorts_flags_math_missing_wards_and_bed_days():
    flags = at.reconcile_cohorts([
        {
            "agency": "State Child Services",
            "jurisdiction": "Greene County",
            "period": "FY2025",
            "starting": 120,
            "entries": 45,
            "exits": 38,
            "ending": 122,
            "missing_from_care": 7,
            "clearinghouse_reported": 2,
            "billed_bed_days": 4500,
            "census_bed_days": 4120,
            "source": "annual-audit-fy2025.pdf",
        },
        {
            "agency": "Clean Cohort",
            "jurisdiction": "Statewide",
            "period": "FY2025",
            "starting": 10,
            "entries": 5,
            "exits": 3,
            "ending": 12,
            "missing_from_care": 1,
            "clearinghouse_reported": 1,
            "billed_bed_days": 300,
            "census_bed_days": 300,
            "source": "clean.pdf",
        },
    ])
    kinds = {f["kind"]: f for f in flags}
    assert set(kinds) == {"cohort-unaccounted-delta", "unreported-missing-wards", "bed-day-mismatch"}
    assert "delta: -5" in kinds["cohort-unaccounted-delta"]["message"]
    assert "5 without a matching public clearinghouse listing" in kinds["unreported-missing-wards"]["message"]
    assert "+380" in kinds["bed-day-mismatch"]["message"]
    _assert_neutral(flags)


def test_sequence_gaps_detects_skipped_identifiers():
    flags = at.sequence_gaps([
        {"id_str": "JV-2026-001", "kind": "custody-docket", "source": "docket-index.pdf"},
        {"id_str": "JV-2026-004", "kind": "custody-docket", "source": "docket-index.pdf"},
        {"id_str": "ME-100", "kind": "coroner-case", "source": "me-log.csv"},
        {"id_str": "ME-102", "kind": "coroner-case", "source": "me-log.csv"},
    ])
    assert len(flags) == 2
    messages = " ".join(f["message"] for f in flags)
    assert "JV-2026-002" in messages and "JV-2026-003" in messages
    assert "ME-101" in messages
    _assert_neutral(flags)


def test_pdf_metadata_crumbs_flags_postdated_edit_and_stripped(tmp_path):
    edited = tmp_path / "edited.pdf"
    edited.write_bytes(
        b"%PDF-1.4\n1 0 obj\n<< /CreationDate (D:20260110090000) /ModDate (D:20260325153000) /Producer (Acrobat Distiller) >>\nendobj\n%%EOF"
    )
    res_edited = at.pdf_metadata_crumbs(edited, expected_date="2026-01-10")
    assert res_edited["creation_date"] == "2026-01-10T09:00:00"
    assert res_edited["mod_date"] == "2026-03-25T15:30:00"
    assert res_edited["producer"] == "Acrobat Distiller"
    assert [f["kind"] for f in res_edited["flags"]] == ["metadata-postdated-edit"]
    _assert_neutral(res_edited["flags"])

    stripped = tmp_path / "stripped.pdf"
    stripped.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF")
    res_stripped = at.pdf_metadata_crumbs(stripped)
    assert [f["kind"] for f in res_stripped["flags"]] == ["metadata-stripped"]
    _assert_neutral(res_stripped["flags"])


def test_timing_alignments_pairs_cross_category_events_within_window():
    flags = at.timing_alignments([
        {"date": "2026-04-02", "category": "missing-person", "title": "Unaccounted ward report", "source": "ncmec.html"},
        {"date": "2026-04-10", "category": "pr-statement", "title": "Agency says 100% accounted", "source": "press.html"},
        {"date": "2026-04-12", "category": "unexplained-death", "title": "Coroner case ME-101", "source": "coroner.pdf"},
        {"date": "2026-04-05", "category": "missing-person", "title": "Another missing report", "source": "ncmec2.html"},
        {"date": "2026-08-01", "category": "record-gap", "title": "Distant gap", "source": "minutes.pdf"},
    ], window_days=14)
    # Same-category (missing-person vs missing-person) and distant (Aug 1) must not align.
    assert len(flags) == 5
    messages = "\n".join(f["message"] for f in flags)
    assert "Distant gap" not in messages
    assert "Unaccounted ward report" in messages and "Agency says 100% accounted" in messages
    _assert_neutral(flags)


def test_store_add_and_report_with_manifest_pdf_scan(tmp_path):
    store = tmp_path / "accountability.json"
    evidence = tmp_path / "evidence"
    raw_dir = evidence / "discovered-agendas"
    raw_dir.mkdir(parents=True)

    for bad_table, bad_row in (
        ("unknown", {"source": "s1"}),
        ("cohorts", {"agency": "DCFS", "period": "FY2025", "source": ""}),
        ("cohorts", {"agency": "DCFS", "period": "FY2025", "starting": "abc", "source": "s1"}),
        ("sequences", {"kind": "docket", "id_str": "no-digits", "source": "s1"}),
        ("events", {"date": "not-a-date", "category": "pr-statement", "title": "Notice", "source": "s1"}),
    ):
        with pytest.raises(ValueError):
            at.add(store, bad_table, bad_row)

    at.add(store, "cohorts", {
        "agency": "Child Services",
        "jurisdiction": "Greene County",
        "period": "FY2025",
        "starting": "50",
        "entries": "10",
        "exits": "5",
        "ending": "52",
        "missing_from_care": "4",
        "clearinghouse_reported": "1",
        "source": "annual-report.pdf",
    })
    at.add(store, "sequences", {"kind": "coroner-case", "id_str": "ME-10", "source": "me.csv"})
    at.add(store, "sequences", {"kind": "coroner-case", "id_str": "ME-12", "source": "me.csv"})
    at.add(store, "events", {"date": "2026-03-01", "category": "ward-custody-gap", "title": "Placement gap logged", "source": "dcfs.pdf"})
    at.add(store, "events", {"date": "2026-03-08", "category": "pr-statement", "title": "Press release issued", "source": "pr.html"})

    pdf_a = raw_dir / "a.bin"
    pdf_a.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /CreationDate (D:20260110090000) /ModDate (D:20260215120000) /Producer (TestPDF) >>\nendobj\n%%EOF")
    pdf_b = raw_dir / "b.bin"
    pdf_b.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF")

    manifest = evidence / "discovery-manifest.jsonl"
    manifest.write_text(
        "\n".join([
            json.dumps({
                "status": "collected",
                "content_type": "application/pdf",
                "url": "https://www.paragouldcityar.gov/AgendaCenter/ViewFile/Agenda/_01102026-100",
                "raw_file": str(pdf_a),
                "sha256": "sha-a",
                "captured_at": "2026-03-01T00:00:00Z",
            }),
            json.dumps({
                "status": "collected",
                "content_type": "application/pdf",
                "url": "https://www.paragouldcityar.gov/AgendaCenter/ViewFile/Agenda/_01242026-102",
                "raw_file": str(pdf_b),
                "sha256": "sha-b",
                "captured_at": "2026-03-01T00:00:00Z",
            }),
        ]) + "\n",
        encoding="utf-8",
    )

    loaded = at.load(store)
    assert len(loaded["cohorts"]) == 1 and len(loaded["sequences"]) == 2 and len(loaded["events"]) == 2

    res = at.report(store, evidence)
    assert len(res["pdfs"]) == 2
    assert res["pdfs"][0]["expected_date"] == "2026-01-10"
    kinds = {f["kind"] for f in res["flags"]}
    assert {
        "cohort-unaccounted-delta",
        "unreported-missing-wards",
        "sequence-gap",
        "timing-alignment",
        "metadata-postdated-edit",
        "metadata-stripped",
    } <= kinds
    _assert_neutral(res["flags"])
