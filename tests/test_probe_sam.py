"""probe_sam.py, offline: no request ever reaches SAM.gov here (the API is replaced by a fake opener)."""
import datetime as dt
import hashlib
import io
import json
import urllib.error

import pytest

import probe_sam

KEY = "SAM-TEST0000-aaaa-bbbb-cccc-1234567890ab"      # invented, not a real key


class FakeResponse:
    def __init__(self, status, headers, body):
        self.status, self.headers, self._body = status, FakeHeaders(headers), body

    def read(self):
        return self._body.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHeaders(dict):
    pass


def notice(nid, ntype, setaside=None, psc="R408", naics="541611", links=0, dept="DEPT OF DEFENSE"):
    return {"noticeId": nid, "type": ntype, "baseType": ntype, "typeOfSetAside": setaside,
            "classificationCode": psc, "naicsCode": naics,
            "fullParentPathName": f"{dept}.SOME OFFICE",
            "resourceLinks": [f"https://example.invalid/{nid}/{i}" for i in range(links)] or None,
            "pointOfContact": [{"fullName": "Jane Officer", "email": "jane@agency.invalid",
                                "phone": "555-0100"}]}


PAGE = {"totalRecords": 4321, "limit": 3, "offset": 0, "opportunitiesData": [
    notice("a1", "Solicitation", "SBA", "R408", links=2),
    notice("a2", "Combined Synopsis/Solicitation", None, "7030", naics=None, dept="GENERAL SERVICES ADMINISTRATION"),
    notice("a3", "Sources Sought", "SDVOSBC", None, links=1),
]}


def make_env(tmp_path, text=f"SAM_API_KEY={KEY}"):
    env = tmp_path / ".env"
    env.write_text(text, encoding="utf-8")
    return str(env)


def opener_returning(status=200, headers=None, body=None, seen=None):
    def opener(request, timeout):
        if seen is not None:
            seen.append(request)
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "refused", headers or {},
                                         io.BytesIO((body or "").encode("utf-8")))
        return FakeResponse(200, headers or {}, body if body is not None else json.dumps(PAGE))
    return opener


def run(tmp_path, argv=(), **kw):
    out = tmp_path / "report.txt"
    code = probe_sam.main(["--out", str(out), *argv], env_path=kw.pop("env", None) or make_env(tmp_path),
                          save_folder=str(tmp_path / "probe"), today=dt.date(2026, 12, 16), **kw)
    return code, out.read_text(encoding="utf-8")


def test_read_key(tmp_path):
    assert probe_sam.read_key(make_env(tmp_path)) == KEY
    assert probe_sam.read_key(make_env(tmp_path, "SAM_API_KEY=  ")) is None
    assert probe_sam.read_key(str(tmp_path / "missing.env")) is None


def test_build_params_checks_dates_and_limit():
    p = probe_sam.build_params(KEY, "12/01/2026", "12/15/2026", 1000)
    assert p == {"api_key": KEY, "postedFrom": "12/01/2026", "postedTo": "12/15/2026",
                 "limit": "1000", "offset": "0"}
    for bad in (("2026-12-01", "12/15/2026", 10), ("12/15/2026", "12/01/2026", 10),
                ("01/01/2025", "12/15/2026", 10), ("12/01/2026", "12/15/2026", 1001),
                ("12/01/2026", "12/15/2026", 0)):
        with pytest.raises(ValueError):
            probe_sam.build_params(KEY, *bad)


def test_redact_plain_and_encoded():
    text = f"url?api_key={KEY}&x=1 and {KEY}"
    clean = probe_sam.redact(text, KEY)
    assert KEY not in clean and clean.count("***") == 2
    assert probe_sam.redact(None, KEY) is None


def test_rate_headers():
    h = {"X-RateLimit-Limit": "10", "X-RateLimit-Remaining": "9", "Retry-After": "3600",
         "Content-Type": "application/json"}
    assert [k for k, _ in probe_sam.rate_headers(h)] == ["X-RateLimit-Limit", "X-RateLimit-Remaining",
                                                         "Retry-After"]


def test_summarise_counts():
    data = {**PAGE, "opportunitiesData": [probe_sam.strip_contacts(n) for n in PAGE["opportunitiesData"]]}
    s = probe_sam.summarise(data)
    assert s["totalRecords"] == 4321 and s["on_page"] == 3
    assert s["type"]["Solicitation"] == 1 and s["type"]["Sources Sought"] == 1
    assert s["typeOfSetAside"] == {"SBA": 1, "(none)": 1, "SDVOSBC": 1}
    assert s["psc_first_char"] == {"R": 1, "7": 1, "?": 1}
    assert s["department"] == {"DEPT OF DEFENSE": 2, "GENERAL SERVICES ADMINISTRATION": 1}
    assert s["with_naics"] == 2
    assert (s["with_attachments"], s["attachment_links"], s["most_attachments"]) == (2, 3, 2)
    assert "pointOfContact" not in s["fields"]


def test_one_request_no_key_no_contacts(tmp_path):
    seen = []
    code, report = run(tmp_path, opener=opener_returning(headers={"X-RateLimit-Remaining": "9"}, seen=seen))
    assert code == 0 and len(seen) == 1
    assert "api_key=" in seen[0].full_url                # the key goes to SAM.gov ...
    assert KEY not in report                              # ... and nowhere else
    assert "requests made: 1" in report and "X-RateLimit-Remaining: 9" in report
    assert "totalRecords in the window: 4321" in report
    for contact in ("Jane", "jane@", "555-0100", "pointOfContact"):
        assert contact not in report
    saved = tmp_path / "probe" / "search-20261216.json"
    raw = saved.read_bytes()
    text = raw.decode("utf-8")
    assert KEY not in text and "Jane" not in text and "pointOfContact" not in text
    assert hashlib.sha256(raw).hexdigest() in report


def test_no_save(tmp_path):
    code, report = run(tmp_path, ["--no-save"], opener=opener_returning())
    assert code == 0 and not (tmp_path / "probe").exists() and "SHA-256" not in report


def test_refused_request_is_reported_redacted(tmp_path):
    body = f'{{"error": "API_KEY_INVALID", "echo": "{KEY}"}}'
    code, report = run(tmp_path, opener=opener_returning(429, {"Retry-After": "3600"}, body))
    assert code == 1
    assert "HTTP status: 429" in report and "Retry-After: 3600" in report
    assert "API_KEY_INVALID" in report and KEY not in report
    assert not (tmp_path / "probe").exists()


def test_not_json(tmp_path):
    code, report = run(tmp_path, opener=opener_returning(body=f"<html>{KEY}</html>"))
    assert code == 1 and "not JSON" in report and KEY not in report


def test_no_key_makes_no_request(tmp_path, capsys):
    seen = []
    code = probe_sam.main(["--out", str(tmp_path / "r.txt")], opener=opener_returning(seen=seen),
                          env_path=make_env(tmp_path, "OTHER=1"), save_folder=str(tmp_path / "p"))
    assert code == 2 and seen == [] and "No SAM_API_KEY" in capsys.readouterr().out


def test_bad_date_makes_no_request(tmp_path):
    seen = []
    code = probe_sam.main(["--from", "2026-12-01", "--out", str(tmp_path / "r.txt")],
                          opener=opener_returning(seen=seen), env_path=make_env(tmp_path),
                          save_folder=str(tmp_path / "p"))
    assert code == 2 and seen == []
