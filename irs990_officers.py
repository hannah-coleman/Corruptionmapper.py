"""Officers, directors, trustees, contractors and insider transactions from IRS Form 990-series e-file XML.

This is the structured "who sits on which board / who is paid / who transacts with the organization" data
that Nonprofit Explorer's summary API does not carry. The IRS publishes every e-filed return for public
download (an index CSV per year plus batch zip files). Each batch zip is ~100 MB, so instead of downloading
whole zips this module reads only the zip directory and the individual filings it needs, using ordinary HTTP
range requests against the IRS's own public files, at a polite request rate. Nothing logs in or bypasses anything.

Parsed facts are source records, not findings: a name on a Form 990 shows who the organization reported, and
the same name at two organizations is a name match until identity is confirmed another way.
"""
from __future__ import annotations

import csv
import hashlib
import http.client
import io
import json
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from urllib.request import Request

from collector import USER_AGENT, open_public

IRS_BASE = "https://apps.irs.gov/pub/epostcard/990/xml"
RETURN_TYPES = {"990", "990EZ", "990PF"}
MAX_XML_BYTES = 20_000_000
BLOCK = 256 * 1024


class UnsafeXml(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _kids(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element if _local(child.tag) == name]


def _first(element: ET.Element | None, *path: str) -> ET.Element | None:
    current = element
    for name in path:
        if current is None:
            return None
        found = _kids(current, name)
        current = found[0] if found else None
    return current


def _text(element: ET.Element | None, *path: str) -> str:
    node = _first(element, *path)
    return " ".join((node.text or "").split()) if node is not None and node.text else ""


def _amount(element: ET.Element | None, *path: str) -> float | None:
    raw = _text(element, *path).replace(",", "")
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


def _name(element: ET.Element | None) -> str:
    """A person or business name from whichever naming element the schema year used."""
    if element is None:
        return ""
    person = _text(element, "PersonNm")
    if person:
        return person
    for holder in ("BusinessName", "ContractorName", "NameOfInterestedPerson", "RelatedOrganizationName", "DisregardedEntityName"):
        node = _first(element, holder)
        if node is None:
            continue
        if node.text and node.text.strip():
            return " ".join(node.text.split())
        person = _text(node, "PersonNm")
        if person:
            return person
        line1, line2 = _text(node, "BusinessNameLine1Txt") or _text(node, "BusinessNameLine1"), _text(node, "BusinessNameLine2Txt") or _text(node, "BusinessNameLine2")
        if line1:
            return f"{line1} {line2}".strip()
    line1 = _text(element, "BusinessNameLine1Txt") or _text(element, "BusinessNameLine1")
    if line1:  # the element is itself a business-name container (e.g. RelatedOrganizationName)
        return f"{line1} {_text(element, 'BusinessNameLine2Txt') or _text(element, 'BusinessNameLine2')}".strip()
    return ""


def parse_return(data: bytes) -> dict:
    """Parse one 990 / 990-EZ / 990-PF e-file XML document into a plain dict."""
    if len(data) > MAX_XML_BYTES:
        raise UnsafeXml("Filing is larger than the safety limit.")
    upper = data.upper()
    if b"<!ENTITY" in upper or b"<!DOCTYPE" in upper:
        raise UnsafeXml("Filing declares entities or a DTD and was refused.")
    root = ET.fromstring(data)
    header = _first(root, "ReturnHeader")
    filer = _first(header, "Filer")
    result = {
        "ein": _text(filer, "EIN"),
        "name": _name(filer),
        "tax_year": _text(header, "TaxYr") or _text(header, "TaxYear"),
        "period_end": _text(header, "TaxPeriodEndDt") or _text(header, "TaxPeriodEndDate"),
        "form": _text(header, "ReturnTypeCd") or _text(header, "ReturnType"),
        "officers": [], "contractors": [], "insiders": [], "related_orgs": [],
    }
    def add_officer(person: str, title: str, hours, comp, related=None, other=None, flags: Iterable[str] = ()) -> None:
        if person:
            result["officers"].append({"name": person, "title": title, "hours": hours, "comp": comp,
                                       "related_comp": related, "other_comp": other, "flags": list(flags)})

    for node in root.iter():
        tag = _local(node.tag)
        if tag == "Form990PartVIISectionAGrp":
            flags = [label for tagname, label in (("OfficerInd", "officer"), ("IndividualTrusteeOrDirectorInd", "director/trustee"),
                                                  ("KeyEmployeeInd", "key employee"), ("HighestCompensatedEmployeeInd", "highest compensated"),
                                                  ("FormerOfcrDirectorTrusteeInd", "former")) if _text(node, tagname) in {"1", "true", "X"}]
            add_officer(_name(node), _text(node, "TitleTxt"), _amount(node, "AverageHoursPerWeekRt"),
                        _amount(node, "ReportableCompFromOrgAmt"), _amount(node, "ReportableCompFromRltdOrgAmt"),
                        _amount(node, "OtherCompensationAmt"), flags)
        elif tag == "OfficerDirectorTrusteeEmplGrp":  # 990-EZ
            add_officer(_name(node), _text(node, "TitleTxt"), _amount(node, "AverageHrsPerWkDevotedToPosRt"),
                        _amount(node, "CompensationAmt"), flags=["officer/director"])
        elif tag == "OfficerDirTrstKeyEmplGrp":  # 990-PF
            add_officer(_name(node), _text(node, "TitleTxt"), _amount(node, "AvgHoursPerWkDevotedToPosRt"),
                        _amount(node, "CompensationAmt"), flags=["foundation officer"])
        elif tag == "ContractorCompensationGrp":
            name = _name(_first(node, "ContractorName")) or _name(node)
            if name:
                result["contractors"].append({"name": name, "services": _text(node, "ServicesDesc"), "comp": _amount(node, "CompensationAmt")})
        elif tag in {"BusTrnsctnsWithInterestedPrsnGrp", "LoansToFromInterestedPrsnGrp", "GrantsToRelatedPersonsGrp"}:
            name = _name(node) or _text(node, "NameOfInterestedPerson")
            if name:
                kind = "loan" if tag.startswith("Loans") else ("grant" if tag.startswith("Grants") else "transaction")
                result["insiders"].append({"name": name, "relationship": _text(node, "RelationshipDescriptionTxt") or _text(node, "RelationshipWithOrganizationTxt"),
                                           "amount": _amount(node, "TransactionAmt") or _amount(node, "LoanBalanceDueAmt") or _amount(node, "OriginalPrincipalAmt"),
                                           "description": _text(node, "TransactionDesc") or _text(node, "PurposeOfLoanTxt") or _text(node, "BusinessTransactionDesc"),
                                           "kind": kind})
        elif tag in {"IdRelatedTaxExemptOrgGrp", "IdRelatedOrgTxblCorpTrGrp", "IdRelatedOrgTxblPartnershipGrp", "IdDisregardedEntitiesGrp"}:
            name = _name(_first(node, "RelatedOrganizationName")) or _name(_first(node, "DisregardedEntityName"))
            if name:
                result["related_orgs"].append(name)
    return result


# ---------------------------------------------------------------- remote reading of single filings

class RangeFile(io.RawIOBase):
    """A read-only, seekable view of a remote file that fetches only the byte ranges that are read."""

    def __init__(self, size: int, fetch: Callable[[int, int], bytes]) -> None:
        self.size, self._fetch, self._pos = size, fetch, 0
        self._cache_start, self._cache = 0, b""
        self.requests = 0

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self._pos = {0: offset, 1: self._pos + offset, 2: self.size + offset}[whence]
        self._pos = max(0, min(self._pos, self.size))
        return self._pos

    def readinto(self, buffer) -> int:
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self.size - self._pos
        size = min(size, self.size - self._pos)
        if size <= 0:
            return b""
        end = self._pos + size
        if not (self._cache_start <= self._pos and end <= self._cache_start + len(self._cache)):
            want_end = min(self.size, max(end, self._pos + BLOCK))
            self._cache = self._fetch(self._pos, want_end - 1)
            self._cache_start = self._pos
            self.requests += 1
        chunk = self._cache[self._pos - self._cache_start:end - self._cache_start]
        self._pos += len(chunk)
        return chunk


def _http_fetcher(url: str, delay: float, opener=None) -> Callable[[int, int], bytes]:
    opener = opener or open_public

    def fetch(start: int, end: int) -> bytes:
        request = Request(url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={start}-{end}"})
        with opener(request, timeout=60) as response:
            if response.status != 206:
                raise OSError("IRS archive server did not honor the byte-range request.")
            content_range = response.headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(?:\d+|\*)", content_range)
            if not match or int(match.group(1)) != start or int(match.group(2)) != end:
                raise OSError("IRS archive server returned an unexpected byte range.")
            body = response.read(end - start + 1)
        if len(body) != end - start + 1:
            raise OSError("IRS archive server returned an incomplete byte range.")
        time.sleep(delay)
        return body
    return fetch


def _remote_size(url: str, opener=None) -> int:
    opener = opener or open_public
    with opener(Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD"), timeout=60) as response:
        return int(response.headers.get("Content-Length", "0"))


def _scan_index(year: int, wanted: set[str], opener, attempts: int = 4) -> list[dict]:
    """Stream one year's public e-file index, keeping rows for the wanted EINs. Retries a dropped connection."""
    url = f"{IRS_BASE}/{year}/index_{year}.csv"
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        rows: list[dict] = []
        try:
            with opener(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as response:
                reader = csv.DictReader(io.TextIOWrapper(response, encoding="utf-8", errors="replace", newline=""))
                for row in reader:
                    if row.get("EIN", "").zfill(9) in wanted and row.get("RETURN_TYPE") in RETURN_TYPES and row.get("XML_BATCH_ID"):
                        rows.append({**row, "index_year": year})
            return rows
        except (OSError, http.client.HTTPException) as error:
            last_error = error
            time.sleep(min(30, 5 * attempt))
    raise OSError(f"index {year} failed after {attempts} attempts: {last_error}")


def find_filings(eins: set[str], years: Iterable[int] = (2026, 2025, 2024), per_org: int = 2, opener=None,
                 cache_dir: Path | None = None, errors: list[str] | None = None) -> list[dict]:
    """Keep the newest e-filed returns for the given EINs. Each year's scan is cached so a retry never starts over."""
    opener = opener or open_public
    wanted = {e.zfill(9) for e in eins}
    signature = hashlib.sha1(",".join(sorted(wanted)).encode()).hexdigest()[:12]
    rows: list[dict] = []
    for year in years:
        cache = cache_dir / f"_index_{year}_{signature}.json" if cache_dir else None
        if cache and cache.exists():
            rows += json.loads(cache.read_text(encoding="utf-8"))
            continue
        try:
            found = _scan_index(year, wanted, opener)
        except OSError as error:
            if errors is not None:
                errors.append(str(error))
            continue
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(found), encoding="utf-8")
        rows += found
    rows.sort(key=lambda r: (r["EIN"], r["TAX_PERIOD"], r["SUB_DATE"]), reverse=True)
    kept: dict[str, list[dict]] = {}
    for row in rows:
        group = kept.setdefault(row["EIN"].zfill(9), [])
        if len(group) < per_org and all(g["TAX_PERIOD"] != row["TAX_PERIOD"] for g in group):
            group.append(row)
    return [row for group in kept.values() for row in group]


def collect_officers(evidence_dir: Path | str, eins: set[str], years: Iterable[int] = (2026, 2025, 2024), per_org: int = 2,
                     max_filings: int = 250, delay: float = 1.0, opener=None) -> dict:
    """Fetch the newest filings for these EINs, keep each XML as a hashed capture, and log provenance."""
    base = Path(evidence_dir)
    out = base / "irs990"
    out.mkdir(parents=True, exist_ok=True)
    manifest = base / "api-manifest.jsonl"
    index_errors: list[str] = []
    filings = find_filings(eins, years, per_org, opener, cache_dir=out, errors=index_errors)[:max_filings]
    stats = {"eligible_filings": len(filings), "fetched": 0, "already_have": 0, "errors": index_errors}
    by_batch: dict[tuple[int, str], list[dict]] = {}
    for row in filings:
        by_batch.setdefault((row["index_year"], row["XML_BATCH_ID"]), []).append(row)
    for (year, batch), group in by_batch.items():
        zip_url = f"{IRS_BASE}/{year}/{batch}.zip"
        todo = [r for r in group if not (out / f"{r['OBJECT_ID']}_public.xml").exists()]
        stats["already_have"] += len(group) - len(todo)
        if not todo:
            continue
        try:
            remote = RangeFile(_remote_size(zip_url, opener), _http_fetcher(zip_url, delay, opener))
            with zipfile.ZipFile(remote) as archive:
                names = {Path(n).name: n for n in archive.namelist()}
                for row in todo:
                    member = names.get(f"{row['OBJECT_ID']}_public.xml")
                    if not member:
                        stats["errors"].append(f"{row['OBJECT_ID']}: not in {batch}")
                        continue
                    info = archive.getinfo(member)
                    if info.file_size > MAX_XML_BYTES:
                        stats["errors"].append(f"{row['OBJECT_ID']}: filing exceeds the {MAX_XML_BYTES} byte safety limit")
                        continue
                    try:
                        body = archive.read(info)
                    except NotImplementedError:
                        stats["errors"].append(
                            f"{row['OBJECT_ID']}: ZIP compression method {info.compress_type} is not supported by this Python runtime; "
                            f"obtain this public filing separately from {zip_url}."
                        )
                        continue
                    path = out / f"{row['OBJECT_ID']}_public.xml"
                    path.write_bytes(body)
                    entry = {"status": "collected", "url": f"{zip_url}#{member}", "host": "apps.irs.gov", "method": "range-read",
                             "label": f"IRS Form {row['RETURN_TYPE']} e-file, {row['TAXPAYER_NAME']}, period {row['TAX_PERIOD']}",
                             "raw_file": str(path), "content_type": "application/xml", "sha256": hashlib.sha256(body).hexdigest(),
                             "bytes": len(body), "captured_at": datetime.now(timezone.utc).isoformat(), "source_family": "nonprofit-filings",
                             "ein": row["EIN"], "object_id": row["OBJECT_ID"],
                             "legal_basis": "IRS Form 990 series e-file data published for public download (TEOS bulk data); read with HTTP range requests."}
                    with manifest.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(entry, sort_keys=True) + "\n")
                    stats["fetched"] += 1
        except Exception as error:
            stats["errors"].append(f"{batch}: {type(error).__name__}: {error}")
    return stats


def load_filings(evidence_dir: Path | str) -> list[dict]:
    """Parse every captured or manually supplied 990-series XML under evidence/irs990/."""
    results = []
    folder = Path(evidence_dir) / "irs990"
    for path in sorted(folder.glob("*.xml")) if folder.is_dir() else []:
        try:
            if path.stat().st_size > MAX_XML_BYTES:
                continue
            data = path.read_bytes()
            parsed = parse_return(data)
        except (OSError, ET.ParseError, UnsafeXml):
            continue
        parsed["sha256"] = hashlib.sha256(data).hexdigest()
        parsed["file"] = str(path)
        results.append(parsed)
    return results
