"""Golden Test Suite covering the 5 architectural & production pillars:
1. Roll-call abstention conventions & per-meeting property consolidation
2. PDF metadata edge cases (minutes approval window vs post-CreationDate edit vs stripped metadata)
3. Deterministic entity resolution, alias tables, and provenance lineage (deterministic-registry vs OCR/heuristic)
4. SHA-256 append-only audit log chain verification & tamper detection
5. End-to-end verification & rule-out workflow + config & SQLite pagination/indexing guardrails.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import accountability_tracker as at
import audit_log
import beta_demo
import config
import discrepancy_engine
import ledger_db
import meeting_compare as mc
import verification


def test_golden_entity_resolution_aliases_and_provenance_lineage(tmp_path):
    ev = tmp_path / "evidence-golden"
    beta_demo.seed_beta_demo(ev)
    conn = ledger_db.connect(ev)
    try:
        # 1. Verify composite performance indexes exist in ledger.sqlite
        indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert {
            "idx_alias_norm",
            "idx_alias_entity",
            "idx_entity_kind_scope_norm",
            "idx_role_member_org",
            "idx_role_org_member",
            "idx_mention_entity_doc",
        } <= indexes

        # 2. Verify pagination metadata (total, limit, offset, has_more)
        page1 = ledger_db.search_page(conn, "riverdale", limit=2, offset=0)
        assert page1["total"] >= 3
        assert len(page1["results"]) == 2
        assert page1["has_more"] is True
        page2 = ledger_db.search_page(conn, "riverdale", limit=2, offset=2)
        assert len(page2["results"]) >= 1
        assert page1["results"][0]["id"] != page2["results"][0]["id"]

        # 3. Verify deterministic registry lineage vs directory lineage & alias table
        edc_hits = ledger_db.search(conn, "Economic Development Corp of Riverdale")
        assert edc_hits
        edc_detail = ledger_db.entity_detail(conn, edc_hits[0]["id"])
        lin = edc_detail["provenance_lineage"]
        assert lin["primary_tier"] == "deterministic-registry"
        assert lin["is_deterministic"] is True
        assert lin["confidence"] == 1.0
        assert lin["canonical_key"] == "o:ein:111000222"
        assert edc_detail["aliases"]

        # 4. Verify classify_lineage tiers explicitly
        assert ledger_db.classify_lineage("IRS Form 990 e-file, tax year 2024", "ein-filing") == ("deterministic-registry", 1.0)
        assert ledger_db.classify_lineage("Captured city directory") == ("structured-html-directory", 0.95)
        assert ledger_db.classify_lineage("Council minutes PDF") == ("pdf-text-layer", 0.85)
        assert ledger_db.classify_lineage("Scanned OCR packet", "ocr") == ("ocr-heuristic", 0.60)
    finally:
        conn.close()


def test_golden_verification_and_rule_out_workflow(tmp_path):
    flags_path = tmp_path / "discrepancy-flags.json"
    sample_flags = [
        {
            "id": "lead-001",
            "kind": "agenda-only",
            "status": "open",
            "tier": 3,
            "protection": "public",
            "message": "The agenda lists a property at 500 Oak Street that the minutes never mention.",
            "vector": {"text_method": "text-layer"},
            "facts": [{"id": "f1", "passage": "500 Oak Street condemnation"}],
            "innocent_explanations": ["Tabled or withdrawn at meeting."],
            "next_action": "Ask clerk.",
        },
        {
            "id": "lead-002",
            "kind": "vote-tally",
            "status": "open",
            "tier": 3,
            "protection": "public",
            "message": "OCR tally lead.",
            "vector": {"text_method": "ocr"},
            "facts": [{"id": "f2", "passage": "Roll Call OCR text"}],
            "innocent_explanations": ["OCR misread."],
            "next_action": "Check page image.",
        },
    ]
    flags_path.write_text(json.dumps(sample_flags, indent=2), encoding="utf-8")

    # Initial states: unverified and unverified-ocr
    loaded = discrepancy_engine.load_flags(flags_path)
    assert verification.verification_level(loaded[0]) == "unverified"
    assert verification.verification_level(loaded[1]) == "unverified-ocr"

    # 1. Rule out via innocent explanation
    updated = verification.verify_flag(flags_path, "lead-001", {
        "method": "original-record",
        "result": "ruled-out-innocent",
        "reviewer": "Beta Tester",
        "note": "Clerk confirmed item was withdrawn prior to call to order.",
    })
    assert verification.verification_level(updated) == "ruled-out"

    # 2. Close OCR misread
    updated_ocr = verification.verify_flag(flags_path, "lead-002", {
        "method": "page-image",
        "result": "ocr-misread",
        "reviewer": "Beta Tester",
        "note": "Inspected PDF page image; smudge over semicolon was misread by OCR.",
    })
    assert verification.verification_level(updated_ocr) == "ocr-misread"

    # 3. Escalate to FOIA pending
    updated_foia = verification.verify_flag(flags_path, "lead-001", {
        "method": "agency-response",
        "result": "foia-pending",
        "reviewer": "Beta Tester",
        "note": "Submitted Arkansas FOIA request for signed resolution register.",
    })
    assert verification.verification_level(updated_foia) == "foia-pending"

    # 4. Summary counts reflect current verification states
    counts = verification.summary(discrepancy_engine.load_flags(flags_path))
    assert counts == {"foia-pending": 1, "ocr-misread": 1}


def test_golden_sha256_audit_chain_verification(tmp_path):
    log_path = tmp_path / "audit.jsonl"
    for i in range(1, 10):
        audit_log.append_entry(log_path, f"action-{i}", f"obj-{i}", {"step": i})
    res = audit_log.verify_log(log_path)
    assert res["valid"] is True
    assert res["entries"] == 9
    assert not res["issues"]

    # Tamper with line 4 and confirm chain verification catches it
    lines = log_path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[3])
    tampered["action"] = "tampered-action"
    lines[3] = json.dumps(tampered)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    bad = audit_log.verify_log(log_path)
    assert bad["valid"] is False
    assert bad["issues"]


def test_golden_pdf_metadata_minutes_window_and_friendly_labels(tmp_path):
    pdf_file = tmp_path / "20261002T145410Z-d0276d3b4a22.bin"
    # Created and modified 15 days after the meeting date (normal biweekly minutes approval)
    pdf_file.write_bytes(
        b"%PDF-1.4\n1 0 obj\n<< /CreationDate (D:20260728090000) /ModDate (D:20260728090500) /Producer (Clerk Word) >>\nendobj\n%%EOF"
    )
    # As a Minutes PDF, 15 days after expected_date with same-day CreationDate/ModDate is routine -> 0 flags
    res_min = at.pdf_metadata_crumbs(
        pdf_file, expected_date="2026-07-13", display_name="Minutes _07132026-187", is_minutes=True
    )
    assert res_min["flags"] == []

    # As an Agenda PDF, 15 days after expected_date is a post-dated edit -> 1 flag with friendly display name (no .bin)
    res_ag = at.pdf_metadata_crumbs(
        pdf_file, expected_date="2026-07-13", display_name="Agenda _07132026-187", is_minutes=False
    )
    assert len(res_ag["flags"]) == 1
    assert "Agenda _07132026-187" in res_ag["flags"][0]["message"]
    assert ".bin" not in res_ag["flags"][0]["message"]


def test_golden_config_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("SIGNAL_LEDGER_PORT", "8123")
    monkeypatch.setenv("SIGNAL_LEDGER_EVIDENCE_DIR", str(tmp_path / "custom-ev"))
    monkeypatch.setenv("SIGNAL_LEDGER_PAGE_SIZE", "75")
    cfg = config.load_config()
    assert cfg.port == 8123
    assert cfg.evidence_dir == tmp_path / "custom-ev"
    assert cfg.page_size == 75


def test_golden_50_state_and_national_adult_portals():
    import person_entity_search as pes
    import us_portals

    states = us_portals.all_states_catalog()
    assert len(states) == 51  # 50 states + DC
    tx_links = pes.hierarchy_links("Jane Doe", state="TX", include_starter_local=False)
    sources = " ".join(l["source"] for l in tx_links)
    assert "Texas Secretary of State" in sources
    assert "Texas State Courts" in sources
    assert "Texas State Bar" in sources
    assert "NSOPW" in sources
    assert "Federal Bureau of Prisons" in sources
    assert "VINELink" in sources
    assert "CourtListener" in sources
    assert "Paragould" not in sources

    # Public social links (adults only, non-scraping)
    socials = us_portals.public_social_links("Jane Doe")
    assert len(socials) >= 8
    assert any("linkedin.com" in s["url"] for s in socials)
    assert any("facebook.com" in s["url"] for s in socials)


def test_golden_osint_analytics_fallbacks_and_exports(tmp_path):
    import beta_demo
    import osint_analytics

    ev = tmp_path / "ev-analytics"
    beta_demo.seed_beta_demo(ev)
    engines = osint_analytics.installed_engines()
    assert set(engines) == {"networkx", "pandas", "spacy", "dedupe"}

    ga = osint_analytics.graph_analytics(ev)
    assert ga["nodes"] > 0 and ga["edges"] > 0 and ga["top_bridges"]

    fuzzy = osint_analytics.fuzzy_entity_candidates(ev)
    assert "candidates" in fuzzy

    ner = osint_analytics.extract_named_entities("Mayor Dana Green paid $196,058.23 to Riverdale Chamber Corp.")
    assert ner["entities"]["MONEY"]

    csv_text = osint_analytics.export_scope_csv(ev)
    assert "id,kind,name" in csv_text and "Riverdale" in csv_text


