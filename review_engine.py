from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List
from evidence_workflow import ReviewDisposition
from claim_store import load_claims


class ReviewEngine:
    """
    Central engine to manage the transition of claims and evidence 
    through the Evidence Ladder.
    """
    def __init__(self, claims_path: Path, evidence_path: Path, audit_path: Path):
        self.claims_path = claims_path
        self.evidence_path = evidence_path
        self.audit_path = audit_path

    def review_claim(self, claim_id: str, reviewer: str, disposition: ReviewDisposition, rationale: str, next_action: str) -> dict:
        """
        Processes a human review of a claim and updates its status 
        based on the Evidence Ladder rules.
        """
        claims = load_claims(self.claims_path)
        claim = next((c for c in claims if c["id"] == claim_id), None)
        if not claim:
            raise ValueError("Claim not found.")

        # 1. Record the review
        review_entry = {
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "reviewer": reviewer,
            "disposition": disposition,
            "rationale": rationale,
            "next_action": next_action,
        }
        claim.setdefault("reviews", []).append(review_entry)
        claim["review_status"] = disposition

        # 2. Evidence Ladder Logic
        # A claim becomes a 'finding' only if it is SUPPORTED and has >= 2 sources.
        source_ids = claim.get("source_ids", [])
        if disposition == ReviewDisposition.SUPPORTED and len(source_ids) >= 2:
            claim["status"] = "finding"
        elif disposition == ReviewDisposition.CONTRADICTED:
            claim["status"] = "contradicted"
        elif disposition == ReviewDisposition.INSUFFICIENT_EVIDENCE:
            claim["status"] = "question"
        else:
            claim["status"] = "working-hypothesis"

        # 3. Save and Audit
        from audit_log import append_entry
        append_entry(self.audit_path, "claim-reviewed", claim_id, {
            "reviewer": reviewer,
            "disposition": disposition,
            "new_status": claim["status"]
        })

        # Save back to disk
        self._save_claims(claims)
        return claim

    def _save_claims(self, claims: List[dict]):
        self.claims_path.write_text(json.dumps(claims, indent=2), encoding="utf-8")
