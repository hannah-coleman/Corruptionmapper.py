#!/usr/bin/env python3
"""Collect from documented public open-data APIs, preserving each response with provenance.

Only the hosts in API_SOURCES are contacted. Each is a government or nonprofit service that
publishes a free programmatic API for exactly this kind of public-records use. Nothing here
logs in, bypasses a control, or reads non-public data. API keys come from the environment and
are never written to disk or to the manifest.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.error import HTTPError
from urllib.request import Request

from collector import USER_AGENT, open_public
import irs990_officers

API_SOURCES = {
    "api.usaspending.gov": {"family": "federal-agencies", "basis": "Public U.S. Treasury open-data API (no key, no login); award data published under the DATA Act."},
    "projects.propublica.org": {"family": "nonprofit-filings", "basis": "ProPublica Nonprofit Explorer API; republishes public IRS Form 990 data. Attribute ProPublica when quoting."},
    "api.open.fec.gov": {"family": "campaign-finance", "basis": "Federal Election Commission public API; requires a free api.data.gov key supplied by the researcher."},
    "www.irs.gov": {"family": "nonprofit-registry", "basis": "IRS Exempt Organizations Business Master File extract, published for public download by the IRS Statistics of Income program."},
    "banks.data.fdic.gov": {"family": "bank-registry", "basis": "FDIC BankFind Suite public API (no key, no login); published for public use of insured-bank data."},
    "apps.irs.gov": {"family": "nonprofit-filings", "basis": "IRS Form 990 series e-file index published for public download (TEOS bulk data)."},
}
EO_BMF_URL = "https://www.irs.gov/pub/irs-soi/eo_{state}.csv"
FDIC_BASE = "https://banks.data.fdic.gov/api"
GREENE_COUNTY_AR_FIPS = "055"
MAX_BYTES = 10_000_000
STATE_CODES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri",
    "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia",
}


def _money(value) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return "amount not stated"


def render_usaspending(payload: dict) -> str:
    lines = []
    for row in payload.get("results", []):
        lines.append(
            f"Federal award {row.get('Award ID')} to {row.get('Recipient Name')}: {_money(row.get('Award Amount'))} "
            f"awarded by {row.get('Awarding Agency')}, start date {row.get('Start Date')}. {row.get('Description') or ''}".strip())
    return "\n".join(lines)


def render_propublica_search(payload: dict) -> str:
    return "\n".join(
        f"Nonprofit {org.get('name')} (EIN {org.get('ein')}), {org.get('city')}, {org.get('state')}; NTEE {org.get('ntee_code') or 'n/a'}."
        for org in payload.get("organizations", []))


def render_propublica_org(payload: dict) -> str:
    org = payload.get("organization", {})
    lines = [f"Nonprofit {org.get('name')} (EIN {org.get('ein')}), {org.get('city')}, {org.get('state')}."]
    for filing in payload.get("filings_with_data", []):
        lines.append(
            f"{org.get('name')} Form 990 tax year {filing.get('tax_prd_yr')}: revenue {_money(filing.get('totrevenue'))}, "
            f"expenses {_money(filing.get('totfuncexpns'))}, officer compensation {_money(filing.get('compnsatncurrofcr'))}.")
    return "\n".join(lines)


def render_fec(payload: dict) -> str:
    return "\n".join(
        f"FEC contribution of {_money(row.get('contribution_receipt_amount'))} on {row.get('contribution_receipt_date', '')[:10]} "
        f"from {row.get('contributor_name')} ({row.get('contributor_city')}, {row.get('contributor_state')}, employer {row.get('contributor_employer') or 'n/a'}) "
        f"to {row.get('committee', {}).get('name') or row.get('committee_id')}."
        for row in payload.get("results", []))


class Collector:
    def __init__(self, evidence_dir: Path | str = "evidence", delay: float = 1.0) -> None:
        self.dir = Path(evidence_dir)
        self.out = self.dir / "api"
        self.manifest = self.dir / "api-manifest.jsonl"
        self.search_history = self.dir / "api-search-history.jsonl"
        self.delay = delay
        self.known = self._known_hashes()
        self.stats = {"requests": 0, "new_captures": 0, "unchanged": 0, "errors": []}

    def _known_hashes(self) -> set[str]:
        if not self.manifest.exists():
            return set()
        hashes = set()
        for line in self.manifest.read_text(encoding="utf-8").splitlines():
            try:
                hashes.add(json.loads(line).get("sha256"))
            except json.JSONDecodeError:
                continue
        return hashes

    def _record(self, label: str, host: str, public_url: str, body: bytes, rendered: str,
                extension: str = "json", content_type: str = "application/json") -> None:
        source = API_SOURCES[host]
        now = datetime.now(timezone.utc)
        digest = hashlib.sha256(body).hexdigest()
        if digest in self.known:
            self.stats["unchanged"] += 1
            return
        self.out.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y%m%dT%H%M%SZ")
        raw_path = self.out / f"{stamp}-{digest[:12]}.{extension}"
        raw_path.write_bytes(body)
        entries = [{
            "status": "collected", "url": public_url, "host": host, "method": "API", "label": label,
            "raw_file": str(raw_path), "content_type": content_type, "sha256": digest, "bytes": len(body),
            "captured_at": now.isoformat(), "source_family": source["family"], "legal_basis": source["basis"],
        }]
        if rendered:
            text = rendered.encode("utf-8")
            text_path = self.out / f"{stamp}-{digest[:12]}.txt"
            text_path.write_bytes(text)
            entries.append({
                "status": "collected", "url": f"{public_url}#readable-rendering", "host": host, "method": "derived",
                "label": f"{label} (readable rendering)", "raw_file": str(text_path), "content_type": "text/plain",
                "sha256": hashlib.sha256(text).hexdigest(), "bytes": len(text), "captured_at": now.isoformat(),
                "source_family": source["family"], "derived_from_sha256": digest, "legal_basis": source["basis"],
            })
        with self.manifest.open("a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry, sort_keys=True) + "\n")
        self.known.add(digest)
        self.stats["new_captures"] += 1

    def _request(self, host: str, request: Request, coverage: str = "") -> bytes | None:
        if host not in API_SOURCES:
            raise ValueError(f"{host} is not an approved open-data API host.")
        parts = urlsplit(request.full_url)
        if parts.hostname != host or parts.username or parts.password:
            raise ValueError("Request URL does not match the approved host.")
        safe_query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
                      if key.lower() not in {"api_key", "apikey", "key", "token", "access_token", "password"}]
        history = {
            "requested_at": datetime.now(timezone.utc).isoformat(),
            "method": request.get_method(),
            "url": urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(safe_query), "")),
            "source_family": API_SOURCES[host]["family"],
            "request_body": json.loads(request.data) if host == "api.usaspending.gov" and request.data else None,
            "collection_limit": coverage,
        }
        if host == "api.usaspending.gov" and request.data:
            history["request_body_utf8"] = request.data.decode("utf-8")
            history["request_body_sha256"] = hashlib.sha256(request.data).hexdigest()
        self.stats["requests"] += 1
        try:
            with open_public(request, timeout=30) as response:
                body = response.read(MAX_BYTES + 1)
        except Exception as error:
            detail = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            self.stats["errors"].append(f"{host}: {detail} (request failed; details withheld to protect credentials).")
            history.update({"status": "failed", "error_type": type(error).__name__})
            if isinstance(error, HTTPError):
                history["http_status"] = error.code
            self._write_search_history(history)
            return None
        finally:
            time.sleep(self.delay)
        if len(body) > MAX_BYTES:
            self.stats["errors"].append(f"{host}: response exceeded {MAX_BYTES} bytes and was discarded.")
            history.update({"status": "discarded", "reason": "Response exceeded the configured size limit."})
            self._write_search_history(history)
            return None
        history.update({"status": "response-received", "response_sha256": hashlib.sha256(body).hexdigest(),
                        "response_bytes": len(body)})
        if host in {"api.usaspending.gov", "projects.propublica.org", "api.open.fec.gov", "banks.data.fdic.gov"}:
            try:
                payload = json.loads(body)
            except (UnicodeDecodeError, json.JSONDecodeError):
                history["coverage_note"] = "Response was not valid JSON; inspect the source response."
            else:
                if isinstance(payload, dict):
                    items = next((payload[key] for key in ("results", "organizations", "data") if isinstance(payload.get(key), list)), None)
                    if items is not None:
                        history["returned_count"] = len(items)
                    for field, keys in (("page_metadata", ("hasNext", "page", "total")),
                                        ("pagination", ("page", "pages", "count", "per_page"))):
                        value = payload.get(field)
                        if isinstance(value, dict):
                            history[field] = {key: value[key] for key in keys
                                              if isinstance(value.get(key), (int, bool))}
                    if isinstance(payload.get("total_results"), int):
                        history["total_results"] = payload["total_results"]
        self._write_search_history(history)
        return body

    def _write_search_history(self, entry: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.search_history.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")

    def usaspending_awards(self, start: str, end: str, pages: int = 5, state: str = "AR", county_fips: str = GREENE_COUNTY_AR_FIPS) -> None:
        host, url = "api.usaspending.gov", "https://api.usaspending.gov/api/v2/search/spending_by_award/"
        groups = {"contracts": ["A", "B", "C", "D"], "grants": ["02", "03", "04", "05"], "direct-payments": ["06", "10"]}
        for group, codes in groups.items():
            for page in range(1, pages + 1):
                body = json.dumps({
                    "filters": {"time_period": [{"start_date": start, "end_date": end}], "award_type_codes": codes,
                                "place_of_performance_locations": [{"country": "USA", "state": state, "county": county_fips}]},
                    "fields": ["Award ID", "Recipient Name", "Award Amount", "Awarding Agency", "Start Date", "Description"],
                    "sort": "Award Amount", "order": "desc", "limit": 100, "page": page,
                }).encode()
                request = Request(url, data=body, method="POST", headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"})
                raw = self._request(host, request, f"At most {pages} page(s) per award group; 100 results per page.")
                if raw is None:
                    break
                payload = json.loads(raw)
                public_url = f"{url}#request={hashlib.sha256(body).hexdigest()[:10]}"
                self._record(f"USAspending {group} awards in {state}, county FIPS {county_fips}, page {page}", host, public_url, raw, render_usaspending(payload))
                if not payload.get("page_metadata", {}).get("hasNext"):
                    break

    def propublica_nonprofits(self, query: str = "Paragould", state: str = "AR", max_orgs: int = 25) -> set[str]:
        host, base = "projects.propublica.org", "https://projects.propublica.org/nonprofits/api/v2"
        search_url = f"{base}/search.json?{urlencode({'q': query, 'state[id]': state})}"
        raw = self._request(host, Request(search_url, headers={"User-Agent": USER_AGENT}),
                            f"First search page only; details for at most {max_orgs} returned organizations.")
        if raw is None:
            return set()
        payload = json.loads(raw)
        self._record(f"Nonprofit Explorer search: {query}, {state}", host, search_url, raw, render_propublica_search(payload))
        organizations = payload.get("organizations", [])[:max_orgs]
        eins = {str(org["ein"]).zfill(9) for org in organizations if str(org.get("ein", "")).isdigit()}
        for org in organizations:
            if not str(org.get("ein", "")).isdigit():
                continue
            url = f"{base}/organizations/{int(org['ein'])}.json"
            detail = self._request(host, Request(url, headers={"User-Agent": USER_AGENT}))
            if detail is not None:
                self._record(f"Nonprofit Explorer filings: {org.get('name')}", host, url, detail, render_propublica_org(json.loads(detail)))
        return eins

    def irs_exempt_registry(self, state: str = "ar") -> None:
        """IRS Business Master File for one state: every registered exempt org (churches included), with 'in care of' names."""
        url = EO_BMF_URL.format(state=state.lower())
        raw = self._request("www.irs.gov", Request(url, headers={"User-Agent": USER_AGENT}))
        if raw is not None:
            self._record(f"IRS Exempt Organizations Business Master File, {state.upper()}", "www.irs.gov", url, raw, "",
                         extension="csv", content_type="text/csv")

    def fdic_bank_locations(self, state_name: str = "Arkansas", county: str = "Greene") -> None:
        """Every FDIC-insured branch in a county, plus each bank's holding company."""
        host = "banks.data.fdic.gov"
        filters = f'STNAME:"{state_name}" AND COUNTY:"{county}"'
        fields = "NAME,UNINAME,CERT,ADDRESS,CITY,ZIP,COUNTY,STNAME,MAINOFF,SERVTYPE_DESC"
        url = f"{FDIC_BASE}/locations?{urlencode({'filters': filters, 'fields': fields, 'limit': 500, 'format': 'json'})}"
        raw = self._request(host, Request(url, headers={"User-Agent": USER_AGENT}),
                            "At most 500 locations; additional pages are not collected.")
        if raw is None:
            return
        payload = json.loads(raw)
        self._record(f"FDIC branch locations, {county} County {state_name}", host, url, raw, "")
        certs = sorted({str(row.get("data", {}).get("CERT", "")) for row in payload.get("data", []) if row.get("data", {}).get("CERT")})
        for cert in certs:
            query = {"filters": f"CERT:{cert}", "fields": "NAME,CERT,NAMEHCR,CITY,STALP,ASSET,ESTYMD,ACTIVE,WEBADDR", "format": "json"}
            detail_url = f"{FDIC_BASE}/institutions?{urlencode(query)}"
            detail = self._request(host, Request(detail_url, headers={"User-Agent": USER_AGENT}))
            if detail is not None:
                self._record(f"FDIC institution record, certificate {cert}", host, detail_url, detail, "")

    def fec_contributions(self, city: str = "Paragould", state: str = "AR", cycles=(2024, 2026), pages: int = 3) -> None:
        key = os.environ.get("FEC_API_KEY", "").strip()
        if not key:
            self.stats["errors"].append("FEC skipped: set FEC_API_KEY (free key from api.data.gov) to enable campaign-finance collection.")
            return
        host, base = "api.open.fec.gov", "https://api.open.fec.gov/v1/schedules/schedule_a/"
        for cycle in cycles:
            for page in range(1, pages + 1):
                params = {"contributor_city": city, "contributor_state": state, "two_year_transaction_period": cycle,
                          "per_page": 100, "page": page, "sort": "-contribution_receipt_amount"}
                raw = self._request(host, Request(f"{base}?{urlencode({**params, 'api_key': key})}", headers={"User-Agent": USER_AGENT}),
                                    f"At most {pages} page(s) per cycle; 100 results per page.")
                if raw is None:
                    break
                payload = json.loads(raw)
                self._record(f"FEC contributions from {city}, {state}, cycle {cycle}, page {page}", host, f"{base}?{urlencode(params)}", raw, render_fec(payload))
                if page >= payload.get("pagination", {}).get("pages", 1):
                    break


def validate_scope(payload: dict | None = None) -> dict:
    payload = payload or {}
    if not isinstance(payload, dict):
        raise ValueError("Collection scope must be an object.")
    city = str(payload.get("city", "Paragould")).strip()
    state = str(payload.get("state", "AR")).strip().upper()
    county = str(payload.get("county", "Greene")).strip()
    county_fips = str(payload.get("county_fips", GREENE_COUNTY_AR_FIPS)).strip()
    start = str(payload.get("start", "2024-01-01")).strip()
    end = str(payload.get("end") or datetime.now(timezone.utc).strftime("%Y-%m-%d")).strip()
    include_campaign_finance = payload.get("include_campaign_finance", False)
    if not city or not county or state not in STATE_CODES:
        raise ValueError("A city, county, and valid two-letter state code are required.")
    if county_fips and not re.fullmatch(r"\d{3}", county_fips):
        raise ValueError("County FIPS must be three digits.")
    if not isinstance(include_campaign_finance, bool):
        raise ValueError("Campaign-finance opt-in must be true or false.")
    try:
        datetime.strptime(start, "%Y-%m-%d")
        datetime.strptime(end, "%Y-%m-%d")
    except (TypeError, ValueError) as error:
        raise ValueError("Collection dates must use YYYY-MM-DD.") from error
    if start > end:
        raise ValueError("Collection start date must not be after end date.")
    return {
        "city": city,
        "state": state,
        "county": county,
        "county_fips": county_fips,
        "start": start,
        "end": end,
        "include_campaign_finance": include_campaign_finance,
    }


def collect_all(evidence_dir: Path | str = "evidence", delay: float = 1.0, scope: dict | None = None) -> dict:
    if scope is None:
        start = "2024-01-01"
        try:
            start = json.loads((Path(evidence_dir) / "casefile.json").read_text(encoding="utf-8")).get("scope", {}).get("start") or start
        except (OSError, json.JSONDecodeError):
            pass
        scope = {"start": start}
    scope = validate_scope(scope)
    evidence_dir = Path(evidence_dir)
    city, state, county = scope["city"], scope["state"], scope["county"]
    start, end, county_fips = scope["start"], scope["end"], scope["county_fips"]
    collector = Collector(evidence_dir, delay)
    eins = collector.propublica_nonprofits(city, state)
    if county_fips:
        collector.usaspending_awards(start, end, state=state, county_fips=county_fips)
    else:
        collector.stats["errors"].append("USAspending skipped: provide the county's three-digit FIPS code.")
    collector.irs_exempt_registry(state.lower())
    collector.fdic_bank_locations(STATE_CODES[state], county)
    filing_stats = irs990_officers.collect_officers(evidence_dir, eins) if eins else {
        "eligible_filings": 0, "fetched": 0, "already_have": 0, "errors": []}
    collector.stats["form_990"] = filing_stats
    collector.stats["errors"].extend(f"IRS Form 990: {error}" for error in filing_stats["errors"])
    if scope["include_campaign_finance"]:
        collector.fec_contributions(city, state)
    else:
        collector.stats["campaign_finance"] = "Not run; researcher did not opt in."
    return collector.stats


if __name__ == "__main__":
    print(json.dumps(collect_all(), indent=2))
