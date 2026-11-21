"""Present researcher-entered public statements with their stored comparison leads."""
from __future__ import annotations

from datetime import date


def build_statement_timeline(statements: list[dict], flags: list[dict]) -> list[dict]:
    comparisons: dict[str, list[dict]] = {}
    for flag in flags:
        if flag.get("type") != "statement-vs-record" or flag.get("protection") not in {"public", "public-graph"}:
            continue
        facts = flag.get("facts") or []
        if not facts:
            continue
        statement = facts[0]
        statement_id = statement.get("id")
        if not statement_id or (statement.get("source") or {}).get("type") != "public-post":
            continue
        if any(fact.get("protection") not in {"public", "public-graph"} for fact in facts[1:]):
            continue
        comparisons.setdefault(statement_id, []).append({
            "id": flag.get("id"), "status": flag.get("status", "unknown"),
            "kind": flag.get("kind"), "message": flag.get("message", ""),
            "next_action": flag.get("next_action", ""),
            "alternative_explanations": flag.get("innocent_explanations") or [],
            "sources": [
                {"passage": fact.get("passage", ""), "ref": (fact.get("source") or {}).get("ref", ""),
                 "title": (fact.get("source") or {}).get("title", ""),
                 "sha256": (fact.get("source") or {}).get("sha256", "")}
                for fact in facts[1:]
            ],
        })
    rows = []
    for item in statements:
        if item.get("visibility") != "public":
            continue
        posted = str(item.get("posted") or "")
        try:
            valid_date = date.fromisoformat(posted).isoformat() == posted
        except ValueError:
            valid_date = False
        rows.append({
            "id": item.get("id"), "author": item.get("author", ""), "role": item.get("role", ""),
            "platform": item.get("platform", ""), "posted": posted if valid_date else "",
            "recorded_at": item.get("recorded_at", ""), "url": item.get("url", ""),
            "quote": item.get("quote", ""), "comparisons": comparisons.get(item.get("id"), []),
        })
    return sorted(rows, key=lambda row: (bool(row["posted"]), row["posted"], row["recorded_at"]), reverse=True)
