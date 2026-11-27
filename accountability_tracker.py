"""Deterministic public-record reconciliation, sequence-gap, PDF metadata, and timing checks.

Every check produces neutral leads pinned to named public sources with ordinary explanations to rule out
first. No minor PII or private individual records belong here; cohort reconciliation operates on
aggregate agency/county counts and public clearinghouse totals.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from uuid import uuid4

_PDF_DATE = re.compile(r"D:(\d{4})(\d{2})(\d{2})(?:(\d{2})(\d{2})(\d{2}))?")
_ISO_DAY = re.compile(r"(\d{4}-\d{2}-\d{2})")
_PDF_FIELD = re.compile(rb"/(CreationDate|ModDate|Producer|Author|Title)\s*\(([^()\\]*(?:\\.[^()\\]*)*)\)")
_SEQ_ID = re.compile(r"^(.*?)([-/#\s])(\d+)$")
_AGENDA_URL_RE = re.compile(r"_(\d{2})(\d{2})(\d{4})-(\d+)")
_POST_EDIT_DAYS = 7
TABLES = ("cohorts", "sequences", "events")
_COHORT_INT_FIELDS = (
    "starting",
    "entries",
    "exits",
    "ending",
    "missing_from_care",
    "clearinghouse_reported",
    "billed_bed_days",
    "census_bed_days",
)


def _flag(
    prefix: str,
    kind: str,
    key: str,
    message: str,
    detail: str,
    facts: list[dict],
    explanations: list[str],
    next_action: str,
    text_method: str = "deterministic-check",
) -> dict:
    flag_id = hashlib.sha256(f"{prefix}|{kind}|{key}".encode("utf-8")).hexdigest()[:16]
    return {
        "id": flag_id,
        "type": prefix,
        "kind": kind,
        "message": message,
        "link": {"basis": prefix, "detail": detail},
        "vector": {"text_method": text_method},
        "tier": 2,
        "facts": facts,
        "innocent_explanations": explanations,
        "protection": "public",
        "status": "open",
        "next_action": next_action,
    }


def _fact(fact_id: str, passage: str, source: str, title: str = "") -> dict:
    return {
        "id": fact_id,
        "kind": "record-passage",
        "value": "",
        "passage": passage,
        "status": "proposed",
        "protection": "public",
        "source": {"type": "public-record", "ref": source, "title": title or source},
    }


def _opt_int(record: dict, key: str) -> int | None:
    value = record.get(key)
    if value in (None, ""):
        return None
    return int(value)


def reconcile_cohorts(records: list[dict]) -> list[dict]:
    """Compare aggregate agency cohort numbers, clearinghouse totals, and bed-day counts."""
    flags: list[dict] = []
    for index, record in enumerate(records):
        agency = str(record.get("agency", "")).strip() or "Agency"
        jurisdiction = str(record.get("jurisdiction", "")).strip() or "unspecified jurisdiction"
        period = str(record.get("period", "")).strip() or "unspecified period"
        source = str(record.get("source", "")).strip() or "source not specified"
        label = f"{agency} ({jurisdiction}, {period})"

        starting = _opt_int(record, "starting")
        entries = _opt_int(record, "entries")
        exits = _opt_int(record, "exits")
        ending = _opt_int(record, "ending")
        if None not in (starting, entries, exits, ending):
            expected = starting + entries - exits
            if expected != ending:
                delta = ending - expected
                passage = f"starting={starting}, entries={entries}, exits={exits}, expected_ending={expected}, reported_ending={ending}"
                flags.append(_flag(
                    "cohort-reconcile", "cohort-unaccounted-delta", f"{index}|{label}",
                    f"{label}: starting ({starting}) + entries ({entries}) - documented exits ({exits}) = {expected} expected ending count, but reported ending count is {ending} (delta: {delta:+d}).",
                    period,
                    [_fact(f"cohort-{index}-math", passage, source, label)],
                    [
                        "Aggregate tables may omit inter-county transfers, aged-out exits, or end-of-period pending reconciliations.",
                        "Different sections of a report may use point-in-time snapshots versus cumulative counts.",
                    ],
                    "Request the agency's cohort reconciliation table, transfer log, and aggregate exit-category breakdown for this period.",
                ))

        missing = _opt_int(record, "missing_from_care")
        clearinghouse = _opt_int(record, "clearinghouse_reported")
        if missing is not None and clearinghouse is not None and missing > clearinghouse:
            gap = missing - clearinghouse
            passage = f"missing_from_care={missing}, clearinghouse_reported={clearinghouse}, gap={gap}"
            flags.append(_flag(
                "cohort-reconcile", "unreported-missing-wards", f"{index}|{label}",
                f"{label}: agency reports {missing} ward(s) missing from care, while public clearinghouse filings show {clearinghouse} ({gap} without a matching public clearinghouse listing).",
                period,
                [_fact(f"cohort-{index}-missing", passage, source, label)],
                [
                    "Public clearinghouse listings may lag behind internal agency status changes or reflect statutory publication rules.",
                    "Some youth may have returned to placement before a clearinghouse entry was posted.",
                ],
                "Compare agency missing-from-care counts against NCMEC and NamUs public tallies and request aggregate reporting-compliance logs under FOIA.",
            ))

        billed = _opt_int(record, "billed_bed_days")
        census = _opt_int(record, "census_bed_days")
        if billed is not None and census is not None and billed != census:
            diff = billed - census
            passage = f"billed_bed_days={billed}, census_bed_days={census}, diff={diff:+d}"
            flags.append(_flag(
                "cohort-reconcile", "bed-day-mismatch", f"{index}|{label}",
                f"{label}: billed bed-days ({billed}) differ from documented census bed-days ({census}) by {diff:+d}.",
                period,
                [_fact(f"cohort-{index}-beds", passage, source, label)],
                [
                    "Contracts may authorize reserved-bed or therapeutic-leave billing when a child is temporarily away.",
                    "Billing invoices and licensing census logs may use different monthly cutoff dates.",
                ],
                "Compare Title IV-E or contractor billing summaries against daily licensing census logs and contract bed-hold clauses.",
            ))
    return flags


def sequence_gaps(identifiers: list[dict]) -> list[dict]:
    """Identify missing sequential numbers in docket, coroner, incident, or voucher series."""
    grouped: dict[tuple[str, str, str], list[tuple[int, int, str, str]]] = defaultdict(list)
    for item in identifiers:
        raw = str(item.get("id_str", "")).strip()
        match = _SEQ_ID.match(raw)
        if not match:
            continue
        prefix, sep, digits = match.group(1).strip(), match.group(2), match.group(3)
        kind = str(item.get("kind", "public-record")).strip() or "public-record"
        source = str(item.get("source", "")).strip() or raw
        width = len(digits) if digits.startswith("0") else 0
        grouped[(kind, prefix, sep)].append((int(digits), width, raw, source))

    flags: list[dict] = []
    for (kind, prefix, sep), entries in sorted(grouped.items()):
        numbers = sorted({num for num, _, _, _ in entries})
        if len(numbers) < 2:
            continue
        pad = max(width for _, width, _, _ in entries)
        missing = [n for n in range(numbers[0], numbers[-1] + 1) if n not in numbers]
        if not missing:
            continue
        formatted = [f"{prefix}{sep}{str(n).zfill(pad) if pad else n}" for n in missing]
        shown = ", ".join(formatted[:12]) + ("…" if len(formatted) > 12 else "")
        series_name = f"{prefix}{sep}*"
        facts = [
            _fact(f"seq-{i}", f"Observed {kind} identifier: {raw}", source, kind)
            for i, (_, _, raw, source) in enumerate(sorted(entries)[:4])
        ]
        flags.append(_flag(
            "sequence-gap", "sequence-gap", f"{kind}|{series_name}",
            f"{len(missing)} sequential {kind} identifier(s) between {prefix}{sep}{str(numbers[0]).zfill(pad) if pad else numbers[0]} and {prefix}{sep}{str(numbers[-1]).zfill(pad) if pad else numbers[-1]} are absent from collected records: {shown}.",
            series_name,
            facts,
            [
                "Sequential numbers may be skipped when a draft is voided, sealed by court order, or assigned to a non-public docket.",
                "Missing numbers may belong to records held by a separate custodian or not yet produced.",
            ],
            f"Request the agency's master {kind} register or numerical index covering {series_name} to account for the uncollected numbers.",
        ))
    return flags


def _parse_pdf_date(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    match = _PDF_DATE.search(text)
    if match:
        y, m, d, hh, mm, ss = match.groups()
        try:
            day = date(int(y), int(m), int(d)).isoformat()
            return f"{day}T{hh}:{mm}:{ss}" if hh else day
        except ValueError:
            return text
    iso = _ISO_DAY.search(text)
    return iso.group(1) if iso else text


def _iso_day(raw: str) -> date | None:
    match = _ISO_DAY.match(str(raw or "").strip())
    if not match:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _extract_pdf_metadata(target: Path) -> dict[str, str]:
    fields = {"creation_date": "", "mod_date": "", "producer": "", "author": "", "title": ""}
    key_map = {"/CreationDate": "creation_date", "/ModDate": "mod_date", "/Producer": "producer", "/Author": "author", "/Title": "title"}
    try:
        from pypdf import PdfReader
        meta = PdfReader(str(target)).metadata or {}
        for pdf_key, out_key in key_map.items():
            if meta.get(pdf_key):
                fields[out_key] = str(meta[pdf_key]).strip()
    except Exception:
        pass
    raw = target.read_bytes()
    for name_b, val_b in _PDF_FIELD.findall(raw):
        out_key = key_map.get("/" + name_b.decode("ascii", errors="ignore"))
        if out_key and not fields[out_key]:
            fields[out_key] = val_b.decode("latin-1", errors="replace").replace("\\(", "(").replace("\\)", ")").strip()
    fields["creation_date"] = _parse_pdf_date(fields["creation_date"])
    fields["mod_date"] = _parse_pdf_date(fields["mod_date"])
    return fields


def _friendly_pdf_label(target: Path, url: str = "") -> str:
    if url:
        m = re.search(r"AgendaCenter/ViewFile/(Agenda|Minutes)/(_\d{8}-\d+)", url, re.IGNORECASE)
        if m:
            return f"{m.group(1).title()} {m.group(2)}"
        tail = url.rstrip("/").split("/")[-1].split("?")[0]
        if tail and not tail.endswith(".bin"):
            return tail
    return target.name


def pdf_metadata_crumbs(path: Path | str, expected_date: str = "", display_name: str = "", is_minutes: bool = False) -> dict:
    """Extract PDF document properties and flag post-dated edits or stripped metadata."""
    target = Path(path)
    if not target.is_file():
        raise ValueError(f"PDF file not found: {target}")
    label = display_name or target.name
    meta = _extract_pdf_metadata(target)
    flags: list[dict] = []
    mod_day = _iso_day(meta["mod_date"])
    created_day = _iso_day(meta["creation_date"])
    expected_day = _iso_day(expected_date)

    comparisons: list[str] = []
    if mod_day and created_day and (mod_day - created_day).days > _POST_EDIT_DAYS:
        comparisons.append(f"{(mod_day - created_day).days} day(s) after CreationDate ({meta['creation_date']})")
    # Minutes are normally approved and exported at the following council session (14-35 days after the meeting date),
    # whereas agendas are published prior to the meeting. Only flag expected_date lag on minutes when >45 days (or when CreationDate != ModDate).
    expected_threshold = 45 if is_minutes else _POST_EDIT_DAYS
    if mod_day and expected_day and (mod_day - expected_day).days > expected_threshold:
        if not is_minutes or not created_day or (mod_day - created_day).days > _POST_EDIT_DAYS or (mod_day - expected_day).days > 45:
            comparisons.append(f"{(mod_day - expected_day).days} day(s) after expected document date ({expected_day.isoformat()})")

    passage = ", ".join(f"{k}={v}" for k, v in meta.items() if v) or "no standard PDF metadata fields present"
    if comparisons:
        flags.append(_flag(
            "pdf-metadata", "metadata-postdated-edit", f"{target.name}|{meta['mod_date']}",
            f"PDF metadata on {label} shows ModDate ({meta['mod_date']}) is " + " and ".join(comparisons) + ".",
            label,
            [_fact(f"meta-{target.name}", passage, str(target), label)],
            [
                "A clerk or records officer may have re-saved, OCR'd, Bates-stamped, or applied redactions prior to release.",
                "Workstation or scanner clocks may have been misconfigured.",
            ],
            "Request the native electronic file and any revision or audit log from the records custodian.",
            text_method="pdf-metadata",
        ))
    elif not any((meta["creation_date"], meta["mod_date"], meta["producer"])):
        flags.append(_flag(
            "pdf-metadata", "metadata-stripped", target.name,
            f"PDF {label} contains no creation date, modification date, or producer metadata.",
            label,
            [_fact(f"meta-empty-{target.name}", passage, str(target), label)],
            ["Print-to-PDF exports, automated redaction pipelines, or web CMS sanitization commonly strip document properties."],
            "Ask the records custodian whether the original unstripped electronic file is available.",
            text_method="pdf-metadata",
        ))
    return {"path": str(target), **meta, "flags": flags}


def timing_alignments(events: list[dict], window_days: int = 14) -> list[dict]:
    """Find cross-category public events occurring within window_days of each other."""
    parsed: list[tuple[date, dict]] = []
    for event in events:
        day = _iso_day(event.get("date", ""))
        category = str(event.get("category", "")).strip()
        title = str(event.get("title", "")).strip()
        if day and category and title:
            parsed.append((day, {**event, "category": category, "title": title, "day_iso": day.isoformat(), "source": str(event.get("source", "")).strip() or "source not specified"}))
    parsed.sort(key=lambda item: (item[0], item[1]["category"], item[1]["title"]))

    flags: list[dict] = []
    for i, (day_a, ev_a) in enumerate(parsed):
        for day_b, ev_b in parsed[i + 1:]:
            delta = (day_b - day_a).days
            if delta > window_days:
                break
            if ev_a["category"] == ev_b["category"]:
                continue
            relation = "on the same day as" if delta == 0 else f"{delta} day(s) before"
            key = f"{ev_a['day_iso']}|{ev_a['category']}|{ev_a['title']}|{ev_b['day_iso']}|{ev_b['category']}|{ev_b['title']}"
            flags.append(_flag(
                "timing-alignment", "timing-alignment", key,
                f"[{ev_a['category']}] {ev_a['title']} ({ev_a['day_iso']}) occurred {relation} [{ev_b['category']}] {ev_b['title']} ({ev_b['day_iso']}).",
                f"{ev_a['day_iso']} .. {ev_b['day_iso']}",
                [
                    _fact(f"ev-a-{i}", f"{ev_a['category']}: {ev_a['title']} ({ev_a['day_iso']})", ev_a["source"], ev_a["title"]),
                    _fact(f"ev-b-{i}", f"{ev_b['category']}: {ev_b['title']} ({ev_b['day_iso']})", ev_b["source"], ev_b["title"]),
                ],
                [
                    "Events occurring within days of each other may be unrelated coincidences.",
                    "Administrative filings, public statements, and dockets often cluster around fixed meeting or court schedules.",
                ],
                "Inspect the primary records for both events (dockets, minutes, dispatch/coroner logs, and custody ledgers) for any shared entity, address, or identifier.",
            ))
    return flags


def load(path: Path | str) -> dict:
    """Load persisted cohort, sequence, and timing-event records from JSON."""
    target = Path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    return {name: data.get(name, []) if isinstance(data, dict) and isinstance(data.get(name), list) else [] for name in TABLES}


def add(path: Path | str, table: str, row: dict) -> dict:
    """Validate and persist one source-cited accountability entry."""
    if table not in TABLES:
        raise ValueError("Unknown accountability table.")
    if not isinstance(row, dict):
        raise ValueError("Entry must be an object.")
    source = str(row.get("source", "")).strip()
    if not source:
        raise ValueError("'source' is required (every entry must cite its source).")

    item = {str(k): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if str(k) != "id"}
    item["source"] = source

    if table == "cohorts":
        if not str(item.get("agency", "")).strip() or not str(item.get("period", "")).strip():
            raise ValueError("'agency' and 'period' are required for cohort reconciliation entries.")
        for field in _COHORT_INT_FIELDS:
            raw_val = item.get(field)
            if raw_val in (None, ""):
                item.pop(field, None)
                continue
            try:
                number = int(str(raw_val).strip())
            except ValueError as error:
                raise ValueError(f"'{field}' must be a whole number.") from error
            if number < 0:
                raise ValueError(f"'{field}' cannot be negative.")
            item[field] = number
    elif table == "sequences":
        if not str(item.get("id_str", "")).strip() or not str(item.get("kind", "")).strip():
            raise ValueError("'kind' and 'id_str' are required for sequential identifier entries.")
        if not _SEQ_ID.match(str(item["id_str"]).strip()):
            raise ValueError("'id_str' must end with a sequential number (e.g. JV-2026-001 or ME-100).")
    elif table == "events":
        parsed_day = _iso_day(str(item.get("date", "")))
        if parsed_day is None:
            raise ValueError("'date' must be formatted like YYYY-MM-DD.")
        item["date"] = parsed_day.isoformat()
        if not str(item.get("category", "")).strip() or not str(item.get("title", "")).strip():
            raise ValueError("'category' and 'title' are required for dated event entries.")

    item["id"] = str(uuid4())
    data = load(path)
    data[table].append(item)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return item


def _resolve_raw_file(evidence_dir: Path, raw_file: str) -> Path | None:
    root = evidence_dir.resolve()
    raw = Path(raw_file)
    candidates = [raw] if raw.is_absolute() else [evidence_dir.parent / raw, evidence_dir / raw]
    for candidate in candidates:
        resolved = candidate.resolve()
        if root in resolved.parents and candidate.is_file():
            return candidate
    return None


def scan_evidence_pdfs(evidence_dir: Path | str) -> dict:
    """Scan collected PDF captures in manifests for metadata crumbs and AgendaCenter sequence gaps."""
    evidence_path = Path(evidence_dir)
    if not evidence_path.exists():
        return {"pdfs": [], "flags": []}

    seen: set[str] = set()
    pdfs: list[dict] = []
    pdf_flags: list[dict] = []
    auto_sequences: list[dict] = []

    for manifest in sorted(evidence_path.glob("*manifest*.jsonl")):
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("status") != "collected" or item.get("content_type") != "application/pdf" or not item.get("raw_file"):
                continue
            raw_path = _resolve_raw_file(evidence_path, str(item["raw_file"]))
            if raw_path is None:
                continue
            dedupe_key = str(item.get("sha256") or raw_path.resolve())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            url = str(item.get("url", "")).strip()
            if "packet=true" in url.lower():
                continue
            expected_date = ""
            match = _AGENDA_URL_RE.search(url)
            if match:
                mm, dd, yyyy, num = match.groups()
                try:
                    expected_date = date(int(yyyy), int(mm), int(dd)).isoformat()
                except ValueError:
                    expected_date = ""
                auto_sequences.append({"id_str": f"AgendaCenter-{num}", "kind": "agenda-center-id", "source": url or raw_path.name})

            friendly_label = _friendly_pdf_label(raw_path, url)
            is_minutes_doc = "/minutes/" in url.lower()
            crumbs = pdf_metadata_crumbs(raw_path, expected_date=expected_date, display_name=friendly_label, is_minutes=is_minutes_doc)
            if url:
                for flag in crumbs["flags"]:
                    flag["link"]["detail"] = friendly_label
                    flag["message"] = f"{flag['message']} Source URL: {url}"
                    for fact in flag.get("facts", []):
                        fact["source"] = {
                            "type": "capture",
                            "ref": url,
                            "title": friendly_label,
                            "sha256": str(item.get("sha256", "")),
                        }
            pdf_flags.extend(crumbs["flags"])
            pdfs.append({
                "url": url or raw_path.name,
                "sha256": str(item.get("sha256", "")),
                "captured_at": str(item.get("captured_at", "")),
                "expected_date": expected_date,
                **crumbs,
            })

    seq_flags = sequence_gaps(auto_sequences)
    return {"pdfs": pdfs, "flags": pdf_flags + seq_flags}


def report(path: Path | str, evidence_dir: Path | str | None = None) -> dict:
    """Return persisted accountability tables, scanned PDF metadata, and all derived lead flags."""
    data = load(path)
    flags = reconcile_cohorts(data["cohorts"]) + sequence_gaps(data["sequences"]) + timing_alignments(data["events"])
    pdfs: list[dict] = []
    if evidence_dir is not None and Path(evidence_dir).exists():
        scanned = scan_evidence_pdfs(evidence_dir)
        pdfs = scanned["pdfs"]
        flags = flags + scanned["flags"]
    return {"data": data, "pdfs": pdfs, "flags": flags}
