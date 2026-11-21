"""Turn public discrepancy leads into neutral, reviewable follow-up questions."""
from __future__ import annotations

from urllib.parse import urlparse


def build_matrix(flags: list[dict], registry: list[dict], requests: list[dict]) -> list[dict]:
    """Suggest possible record custodians without asserting who holds a record."""
    hosts: dict[str, list[dict]] = {}
    for source in registry:
        if source.get("access") == "restricted":
            continue
        for host in source.get("hosts", []) + source.get("api_hosts", []):
            hosts.setdefault(str(host).lower(), []).append(source)

    rows = []
    for flag in flags:
        if flag.get("status", "open") != "open" or flag.get("protection") not in {"public", "public-graph"}:
            continue
        facts = flag.get("facts") or []
        if any(fact.get("protection", "restricted") not in {"public", "public-graph"} for fact in facts):
            continue
        sources = []
        candidates: dict[str, dict] = {}
        for fact in facts:
            source = fact.get("source") or {}
            ref = str(source.get("ref") or "")
            sources.append({
                "title": source.get("title") or "Source title not recorded",
                "ref": ref,
                "sha256": source.get("sha256") or "",
                "passage": fact.get("passage") or "",
                "value": fact.get("value"),
                "unit": fact.get("unit") or "",
                "page": fact.get("page"),
                "status": fact.get("status") or "",
            })
            for entry in hosts.get((urlparse(ref).hostname or "").lower(), []):
                candidates[entry["id"]] = {
                    "agency": entry.get("label") or "Agency not recorded",
                    "route": entry.get("request_route") or "Confirm the appropriate records custodian.",
                }
        lead_id = flag.get("id")
        linked_requests = [
            {"id": request.get("id"), "agency": request.get("agency"), "status": request.get("status") or "not recorded"}
            for request in requests
            if request.get("protection") in {"public", "public-graph"}
            and lead_id and (request.get("lead_id") == lead_id or lead_id in (request.get("lead_ids") or []))
        ]
        rows.append({
            "id": lead_id,
            "lead": flag.get("message") or "Lead description not recorded.",
            "question": "What do the controlling records show, and how can the reported difference be explained?",
            "next_action": flag.get("next_action") or "Review the original records and identify the responsible custodian.",
            "link": flag.get("link") or {},
            "vector": flag.get("vector") or {},
            "possible_custodians": list(candidates.values()),
            "sources": sources,
            "alternative_explanations": flag.get("innocent_explanations") or [],
            "requests": linked_requests,
        })
    return rows
