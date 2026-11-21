import io
import json
import re
import zipfile

import pytest

import irs990_officers as irs

NS = 'xmlns="http://www.irs.gov/efile"'

FORM_990 = f"""<?xml version="1.0"?>
<Return {NS}><ReturnHeader><TaxYr>2024</TaxYr><TaxPeriodEndDt>2024-12-31</TaxPeriodEndDt><ReturnTypeCd>990</ReturnTypeCd>
<Filer><EIN>111111111</EIN><BusinessName><BusinessNameLine1Txt>Sample Chamber Of Commerce</BusinessNameLine1Txt></BusinessName></Filer></ReturnHeader>
<ReturnData><IRS990>
<Form990PartVIISectionAGrp><PersonNm>JANE Q PUBLIC</PersonNm><TitleTxt>President</TitleTxt><AverageHoursPerWeekRt>10.0</AverageHoursPerWeekRt>
<IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><OfficerInd>X</OfficerInd><ReportableCompFromOrgAmt>85000</ReportableCompFromOrgAmt>
<ReportableCompFromRltdOrgAmt>0</ReportableCompFromRltdOrgAmt><OtherCompensationAmt>4000</OtherCompensationAmt></Form990PartVIISectionAGrp>
<Form990PartVIISectionAGrp><PersonNm>SAMPLE BOARD MEMBER</PersonNm><TitleTxt>Director</TitleTxt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><ReportableCompFromOrgAmt>0</ReportableCompFromOrgAmt></Form990PartVIISectionAGrp>
<ContractorCompensationGrp><ContractorName><BusinessName><BusinessNameLine1Txt>Acme Paving LLC</BusinessNameLine1Txt></BusinessName></ContractorName><ServicesDesc>Lot repair</ServicesDesc><CompensationAmt>42000</CompensationAmt></ContractorCompensationGrp>
</IRS990>
<IRS990ScheduleL><BusTrnsctnsWithInterestedPrsnGrp><NameOfInterestedPerson>SAMPLE BOARD MEMBER</NameOfInterestedPerson><RelationshipDescriptionTxt>Director owns vendor</RelationshipDescriptionTxt><TransactionAmt>12500</TransactionAmt><TransactionDesc>Printing services</TransactionDesc></BusTrnsctnsWithInterestedPrsnGrp></IRS990ScheduleL>
<IRS990ScheduleR><IdRelatedTaxExemptOrgGrp><RelatedOrganizationName><BusinessNameLine1Txt>Sample Chamber Foundation</BusinessNameLine1Txt></RelatedOrganizationName></IdRelatedTaxExemptOrgGrp></IRS990ScheduleR>
</ReturnData></Return>"""

FORM_990EZ = f"""<Return {NS}><ReturnHeader><TaxYr>2024</TaxYr><ReturnTypeCd>990EZ</ReturnTypeCd><Filer><EIN>222222222</EIN><BusinessName><BusinessNameLine1Txt>Small Club</BusinessNameLine1Txt></BusinessName></Filer></ReturnHeader>
<ReturnData><IRS990EZ><OfficerDirectorTrusteeEmplGrp><PersonNm>JANE PUBLIC</PersonNm><TitleTxt>Secretary</TitleTxt><AverageHrsPerWkDevotedToPosRt>2</AverageHrsPerWkDevotedToPosRt><CompensationAmt>0</CompensationAmt></OfficerDirectorTrusteeEmplGrp></IRS990EZ></ReturnData></Return>"""

FORM_990PF = f"""<Return {NS}><ReturnHeader><TaxYr>2024</TaxYr><ReturnTypeCd>990PF</ReturnTypeCd><Filer><EIN>333333333</EIN><BusinessName><BusinessNameLine1Txt>Family Foundation</BusinessNameLine1Txt></BusinessName></Filer></ReturnHeader>
<ReturnData><IRS990PF><OfficerDirTrstKeyEmplInfoGrp><OfficerDirTrstKeyEmplGrp><PersonNm>RICHARD ROE</PersonNm><TitleTxt>Trustee</TitleTxt><CompensationAmt>0</CompensationAmt></OfficerDirTrstKeyEmplGrp></OfficerDirTrstKeyEmplInfoGrp></IRS990PF></ReturnData></Return>"""


def test_parse_990_officers_contractors_insiders_and_related_orgs():
    parsed = irs.parse_return(FORM_990.encode())
    assert parsed["ein"] == "111111111" and parsed["name"] == "Sample Chamber Of Commerce" and parsed["tax_year"] == "2024"
    jane = parsed["officers"][0]
    assert jane["name"] == "JANE Q PUBLIC" and jane["title"] == "President" and jane["comp"] == 85000.0 and jane["other_comp"] == 4000.0
    assert set(jane["flags"]) == {"officer", "director/trustee"}
    assert parsed["contractors"] == [{"name": "Acme Paving LLC", "services": "Lot repair", "comp": 42000.0}]
    assert parsed["insiders"][0]["name"] == "SAMPLE BOARD MEMBER" and parsed["insiders"][0]["amount"] == 12500.0
    assert parsed["related_orgs"] == ["Sample Chamber Foundation"]


def test_parse_990ez_and_990pf():
    ez = irs.parse_return(FORM_990EZ.encode())
    assert ez["form"] == "990EZ" and ez["officers"][0]["name"] == "JANE PUBLIC" and ez["officers"][0]["title"] == "Secretary"
    pf = irs.parse_return(FORM_990PF.encode())
    assert pf["officers"][0]["name"] == "RICHARD ROE" and "foundation officer" in pf["officers"][0]["flags"]


def test_xml_with_entities_or_dtd_is_refused():
    evil = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><Return><ReturnHeader/></Return>'
    with pytest.raises(irs.UnsafeXml):
        irs.parse_return(evil)


def test_range_file_reads_zip_members_with_few_requests():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for number in range(200):
            archive.writestr(f"{number}_public.xml", f"<x>{'filler ' * 400}{number}</x>")
    blob = buffer.getvalue()
    calls = []

    def fetch(start, end):
        calls.append((start, end))
        return blob[start:end + 1]

    remote = irs.RangeFile(len(blob), fetch)
    with zipfile.ZipFile(remote) as archive:
        assert archive.read("123_public.xml").endswith(b"123</x>")
    assert len(calls) <= 6 and remote.requests == len(calls)


class FakeIrs:
    """Serves an index CSV, a HEAD for the batch zip, and Range reads of it."""

    def __init__(self, object_ids):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for oid in object_ids:
                archive.writestr(f"{oid}_public.xml", FORM_990)
        self.zip = buffer.getvalue()
        rows = ["RETURN_ID,FILING_TYPE,EIN,TAX_PERIOD,SUB_DATE,TAXPAYER_NAME,RETURN_TYPE,DLN,OBJECT_ID,XML_BATCH_ID"]
        for number, oid in enumerate(object_ids):
            rows.append(f"{number},EFILE,111111111,20241{number},2025,SAMPLE CHAMBER,990,x,{oid},2025_TEOS_XML_01A")
        rows.append("9,EFILE,999999999,202412,2025,OTHER ORG,990,x,other,2025_TEOS_XML_01A")
        rows.append("8,EFILE,111111111,202412,2025,SAMPLE CHAMBER,990N,x,postcard,2025_TEOS_XML_01A")
        self.index = ("\r\n".join(rows) + "\r\n").encode()

    def __call__(self, request, timeout=30):
        url, method = request.full_url, request.get_method()
        if url.endswith("index_2025.csv"):
            return _Response(self.index)
        if url.endswith("2025_TEOS_XML_01A.zip"):
            if method == "HEAD":
                return _Response(b"", {"Content-Length": str(len(self.zip))})
            match = re.match(r"bytes=(\d+)-(\d+)", request.get_header("Range"))
            start, end = int(match.group(1)), int(match.group(2))
            return _Response(self.zip[start:end + 1], {"Content-Range": f"bytes {start}-{end}/{len(self.zip)}"}, status=206)
        raise AssertionError(f"unexpected {method} {url}")


class _Response(io.BytesIO):
    def __init__(self, body, headers=None, status=200):
        super().__init__(body)
        self.headers = headers or {}
        self.status = status


def test_range_fetch_rejects_servers_that_ignore_range_headers():
    def ignored_range(_request, timeout=30):
        return _Response(b"entire archive", status=200)

    with pytest.raises(OSError, match="did not honor"):
        irs._http_fetcher("https://apps.irs.gov/archive.zip", 0, ignored_range)(0, 3)


def test_find_filings_keeps_newest_two_efile_returns_for_requested_eins(tmp_path):
    fake = FakeIrs(["a", "b", "c"])
    rows = irs.find_filings({"111111111"}, years=(2025,), per_org=2, opener=fake)
    assert len(rows) == 2 and {r["RETURN_TYPE"] for r in rows} == {"990"} and all(r["EIN"] == "111111111" for r in rows)


def test_dropped_index_connection_is_retried_and_each_year_is_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(irs.time, "sleep", lambda _s: None)
    fake = FakeIrs(["a", "b"])
    calls = {"n": 0}

    def flaky(request, timeout=30):
        if request.full_url.endswith("index_2025.csv"):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ConnectionResetError("reset by peer")
        return fake(request, timeout)
    errors: list[str] = []
    rows = irs.find_filings({"111111111"}, years=(2025,), per_org=2, opener=flaky, cache_dir=tmp_path, errors=errors)
    assert len(rows) == 2 and calls["n"] == 2 and not errors
    again = irs.find_filings({"111111111"}, years=(2025,), per_org=2, opener=lambda *a, **k: (_ for _ in ()).throw(AssertionError("cache not used")), cache_dir=tmp_path)
    assert len(again) == 2


def test_index_year_that_keeps_failing_is_reported_not_fatal(tmp_path, monkeypatch):
    monkeypatch.setattr(irs.time, "sleep", lambda _s: None)

    def down(request, timeout=30):
        raise ConnectionResetError("reset")
    errors: list[str] = []
    assert irs.find_filings({"111111111"}, years=(2025,), opener=down, cache_dir=tmp_path, errors=errors) == []
    assert errors and "index 2025 failed" in errors[0]


def test_collect_officers_saves_hashed_xml_logs_provenance_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(irs.time, "sleep", lambda _s: None)
    fake = FakeIrs(["objA", "objB"])
    first = irs.collect_officers(tmp_path / "evidence", {"111111111"}, years=(2025,), per_org=2, delay=0, opener=fake)
    assert first["fetched"] == 2 and not first["errors"]
    manifest = [json.loads(line) for line in (tmp_path / "evidence" / "api-manifest.jsonl").read_text().splitlines()]
    assert all(m["content_type"] == "application/xml" and m["sha256"] and m["legal_basis"] for m in manifest)
    second = irs.collect_officers(tmp_path / "evidence", {"111111111"}, years=(2025,), per_org=2, delay=0, opener=fake)
    assert second["fetched"] == 0 and second["already_have"] == 2
    filings = irs.load_filings(tmp_path / "evidence")
    assert len(filings) == 2 and filings[0]["officers"][0]["name"] == "JANE Q PUBLIC" and filings[0]["sha256"]


def test_unsupported_compression_skips_only_that_filing(tmp_path, monkeypatch):
    monkeypatch.setattr(irs.time, "sleep", lambda _s: None)
    original = zipfile.ZipFile.read

    def unsupported(self, name, *args, **kwargs):
        if name.filename == "objA_public.xml":
            raise NotImplementedError("unsupported")
        return original(self, name, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "read", unsupported)
    result = irs.collect_officers(tmp_path, {"111111111"}, years=(2025,), per_org=2,
                                  delay=0, opener=FakeIrs(["objA", "objB"]))
    assert result["fetched"] == 1
    assert len(result["errors"]) == 1 and "objA" in result["errors"][0]
    assert "compression method" in result["errors"][0]
    assert (tmp_path / "irs990" / "objB_public.xml").exists()
