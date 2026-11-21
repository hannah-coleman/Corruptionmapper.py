"""Register public statements (e.g. an official's public post or PR release) and test them against collected records.

Only content the author made public. Nothing is scraped from a platform; the researcher records the
link, date and a short quote. Each check is a lead: a figure or date in a statement that no collected
record contains may simply mean the record has not been collected yet.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

_AMOUNT = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s*(million|billion|k)?", re.IGNORECASE)
_SCALE = {"million": 1_000_000, "billion": 1_000_000_000, "k": 1_000}
_INSTRUMENT = re.compile(r"\b(?:resolution|ordinance)\s+(?:no\.?\s*)?(\d{4}-\d{1,3})", re.IGNORECASE)
_DENIAL = re.compile(
    r"\b(zero\s+(?:complaints?|incidents?|missing|discrepancies)|0\s+(?:complaints?|incidents?|missing|discrepancies)"
    r"|no\s+(?:missing|records?|complaints?|discrepancies)|100%\s+accounted(?:\s+for)?|all\s+accounted\s+for|fully\s+compliant)\b",
    re.IGNORECASE,
)
_TIMING_WINDOW_DAYS = 14


def load_statements(path: Path | str) -> list[dict]:
    target = Path(path)
    if not target.exists():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Cannot read statement store: {error}") from error
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ValueError("Statement store must contain a list of objects.")
    return data


def save_statement(path: Path | str, entry: dict) -> dict:
    url = str(entry.get("url", "")).strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.netloc.lower().endswith(".onion"):
        raise ValueError("A statement needs a public http(s) link to the post or page.")
    quote = str(entry.get("quote", "")).strip()
    author = str(entry.get("author", "")).strip()
    if not quote or len(quote) > 600:
        raise ValueError("Quote the relevant words exactly (600 characters or fewer).")
    if not author:
        raise ValueError("Say who made the statement.")
    posted = str(entry.get("posted", "")).strip()
    if posted:
        try:
            if date.fromisoformat(posted).isoformat() != posted:
                raise ValueError
        except ValueError:
            raise ValueError("The statement date must be a valid YYYY-MM-DD date.") from None
    record = {
        "id": str(uuid4()), "recorded_at": datetime.now(timezone.utc).isoformat(), "url": url,
        "platform": str(entry.get("platform", "")).strip(), "author": author, "role": str(entry.get("role", "")).strip(),
        "posted": posted, "quote": quote, "visibility": "public",
    }
    items = load_statements(path)
    items.append(record)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(items, indent=2), encoding="utf-8")
    return record


def _amounts(text: str) -> list[float]:
    values = []
    for match in _AMOUNT.finditer(text):
        try:
            values.append(float(match.group(1).replace(",", "")) * _SCALE.get((match.group(2) or "").lower(), 1))
        except ValueError:
            continue
    return values


def _parse_day(raw: str) -> date | None:
    text = str(raw or "").strip()[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _statement_fact(item: dict) -> dict:
    label = f"{item['author']} ({item.get('platform') or 'public statement'}, {item.get('posted') or 'undated'})"
    return {
        "id": item["id"], "kind": "statement", "value": "", "passage": item["quote"], "protection": "public",
        "source": {"type": "public-post", "ref": item["url"], "title": label},
    }


def _flag(flag_id: str, kind: str, message: str, item: dict, explanations: list[str], next_action: str, extra_facts: list[dict] | None = None) -> dict:
    return {
        "id": flag_id, "type": "statement-vs-record", "kind": kind, "message": message,
        "tier": 3, "status": "open", "protection": "public",
        "facts": [_statement_fact(item), *(extra_facts or [])],
        "link": {"basis": "researcher-registered", "detail": item.get("posted", "")},
        "vector": {"text_method": "researcher-quote"},
        "innocent_explanations": explanations,
        "next_action": next_action,
    }


def _dated_targets(facts: list[dict], open_flags: list[dict]) -> list[tuple[date, str, dict | None]]:
    targets: list[tuple[date, str, dict | None]] = []
    for fact in facts:
        if fact.get("kind") != "date":
            continue
        day = _parse_day(fact.get("value", ""))
        if day:
            src = fact.get("source") or {}
            label = src.get("title") or fact.get("passage", "")[:60] or "dated record"
            targets.append((day, label, fact if src else None))
    for flag in open_flags:
        if flag.get("status", "open") != "open":
            continue
        detail = str((flag.get("link") or {}).get("detail", ""))
        day = _parse_day(detail) or _parse_day(flag.get("date", ""))
        if day:
            label = str(flag.get("kind") or "discrepancy") + ": " + str(flag.get("message", ""))[:80]
            first_fact = (flag.get("facts") or [None])[0]
            targets.append((day, label, first_fact))
    return targets


def compare(statements: list[dict], facts: list[dict], flags: list[dict] | None = None) -> list[dict]:
    known = {round(float(f["value"]), 2) for f in facts if f.get("kind") == "amount" and f.get("value")}
    targets = _dated_targets(facts, flags or [])
    out = []
    for item in statements:
        quote = item["quote"]
        for value in [v for v in _amounts(quote) if round(v, 2) not in known]:
            out.append(_flag(
                f"stmt-{item['id'][:8]}-{int(value)}", "statement-amount",
                f"{item['author']} stated ${value:,.0f}; no matching amount was found among the extracted public facts.", item,
                ["The relevant record may not have been collected yet.", "The figure may be rounded, a total, or a different fiscal period than the records collected.", "The quote may have been transcribed imprecisely."],
                "Find the budget, contract or minutes the figure should come from and add or request it; compare the two figures directly.",
            ))
        for number in _INSTRUMENT.findall(quote):
            if not any(number in str(f.get("passage", "")) for f in facts):
                out.append(_flag(
                    f"stmt-{item['id'][:8]}-{number}", "statement-instrument",
                    f"{item['author']} cited {number}; no match was found in the extracted public fact passages.", item,
                    ["The measure may be in minutes or an agenda not yet collected.", "The number may have been mistyped in the post."],
                    "Search the issuing body's records and confirm the appropriate custodian for the instrument.",
                ))
        seen_denials: set[str] = set()
        for match in _DENIAL.finditer(quote):
            phrase = " ".join(match.group(0).split())
            if phrase.lower() in seen_denials:
                continue
            seen_denials.add(phrase.lower())
            digest = hashlib.sha256(phrase.lower().encode("utf-8")).hexdigest()[:8]
            out.append(_flag(
                f"stmt-claim-{item['id'][:8]}-{digest}", "statement-denial-or-zero-claim",
                f"{item['author']} stated '{phrase}', which can be checked directly against collected records and FOIA logs.", item,
                ["The statement may refer to a narrower reporting period, office, or statutory definition than the records being checked.", "Supporting records may exist outside the currently collected set."],
                "Compare the stated claim against audit reports, cohort totals, complaint logs, and FOIA responses for the same period and agency.",
            ))
        stmt_days: list[date] = []
        posted_day = _parse_day(item.get("posted", ""))
        if posted_day:
            stmt_days.append(posted_day)
        seen_timing: set[tuple[str, str, str]] = set()
        for stmt_day in stmt_days:
            for target_day, target_label, target_fact in targets:
                delta = (stmt_day - target_day).days
                if abs(delta) > _TIMING_WINDOW_DAYS:
                    continue
                key = (stmt_day.isoformat(), target_day.isoformat(), target_label)
                if key in seen_timing:
                    continue
                seen_timing.add(key)
                relation = "on the same day as" if delta == 0 else (f"{delta} day(s) after" if delta > 0 else f"{abs(delta)} day(s) before")
                digest = hashlib.sha256("|".join(key).encode("utf-8")).hexdigest()[:8]
                out.append(_flag(
                    f"stmt-time-{item['id'][:8]}-{digest}", "statement-timing",
                    f"{item['author']} issued a public statement ({stmt_day.isoformat()}) {relation} {target_label} ({target_day.isoformat()}).",
                    item,
                    ["Public statements frequently cluster around scheduled meeting cycles or routine announcements.", "Chronological proximity alone does not establish a connection between the statement and the record."],
                    "Review the full statement alongside the dated record and any surrounding filings before drawing a connection.",
                    [target_fact] if target_fact else None,
                ))
    return out
