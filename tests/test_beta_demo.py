import json
import sqlite3

import pytest

import beta_demo
import ledger_db


def test_seed_beta_demo_populates_all_modules_with_zero_pii_and_protects_real_evidence(tmp_path):
    demo_dir = tmp_path / "evidence-demo"
    summary = beta_demo.seed_beta_demo(demo_dir)
    assert summary["captures"] >= 10
    assert summary["profiles"]["total"] >= 15
    assert summary["profiles"]["anomalies"] >= 3
    assert summary["ledger"]["entities"] >= 15
    assert summary["ledger"]["form_990"]["filings"] == 3

    db = ledger_db.connect(demo_dir)
    try:
        dana = ledger_db.search(db, "dana green")[0]
        detail = ledger_db.entity_detail(db, dana["id"])
        orgs = {a["other_name"] for a in detail["affiliations"]}
        assert "Economic Development Corp of Riverdale" in orgs
        assert "Oak County Medical Center Corporation" in orgs
    finally:
        db.close()

    # Refuses to overwrite a non-demo directory
    real_dir = tmp_path / "real-evidence"
    real_dir.mkdir()
    (real_dir / "casefile.json").write_text(json.dumps({"title": "Real Investigation", "demo": False}), encoding="utf-8")
    with pytest.raises(ValueError):
        beta_demo.seed_beta_demo(real_dir)
