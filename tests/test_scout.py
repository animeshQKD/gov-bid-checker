"""scout.py and run_scout.py, offline: a fake opener stands in for SAM.gov; the key is invented."""
import datetime as dt
import json
import urllib.parse

import pytest

import run_scout
import scout
from tests.test_probe_sam import FakeResponse

KEY = "SAM-TEST0000-aaaa-bbbb-cccc-1234567890ab"      # invented, not a real key
NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.timezone.utc)


def rec(nid, deadline="2026-12-29T13:00:00-06:00", ntype="Solicitation", psc="S201", active="Yes", naics="561720"):
    return {"noticeId": nid, "title": f"Notice {nid}", "solicitationNumber": f"SOL-{nid}", "type": ntype,
            "classificationCode": psc, "naicsCode": naics, "active": active, "responseDeadLine": deadline,
            "postedDate": "2026-12-14", "typeOfSetAside": "SBA",
            "typeOfSetAsideDescription": "Total Small Business Set-Aside (FAR 19.5)",
            "fullParentPathName": "DEPT OF X.AGENCY Y.OFFICE Z", "resourceLinks": ["https://example.invalid/a"],
            "uiLink": f"https://sam.gov/workspace/contract/opp/{nid}/view",
            "pointOfContact": [{"fullName": "Jane Officer", "email": "jane@agency.invalid"}]}


class Opener:
    def __init__(self, pages):
        self.pages, self.urls = list(pages), []

    def __call__(self, request, timeout=None):
        self.urls.append(request.full_url)
        status, body = self.pages.pop(0)
        if isinstance(body, Exception):
            raise body
        return FakeResponse(status, {}, body if isinstance(body, str) else json.dumps(body))


def page(*records, total=None):
    return {"totalRecords": len(records) if total is None else total, "opportunitiesData": list(records)}


def test_checks_and_params():
    assert scout.check_key(f"  {KEY} ") == KEY
    for bad in ("", "short", "has space in it 1234567890"):
        with pytest.raises(ValueError) as e:
            scout.check_key(bad)
        assert KEY not in str(e.value)
    assert scout.check_naics("561720, 561720 541611") == ["561720", "541611"]
    for bad in ("56172x", "1234567", "", "11,22,33,44"):
        with pytest.raises(ValueError):
            scout.check_naics(bad)
    p = scout.params(KEY, "561720", NOW, 30, "SBA")
    assert (p["postedFrom"], p["postedTo"], p["rdlfrom"], p["ncode"], p["typeOfSetAside"], p["limit"]) == \
        ("11/21/2026", "12/21/2026", "12/21/2026", "561720", "SBA", "1000")
    with pytest.raises(ValueError):
        scout.params(KEY, "561720", NOW, 30, "SBA&x=1")
    a = {"NAICS": [{"Code": "541611", "Primary": "No", "Small under this code": "Yes"},
                   {"Code": "561720", "Primary": "Yes", "Small under this code": "Yes"},
                   {"Code": "561990", "Primary": "No", "Small under this code": "No"}]}
    assert scout.profile_naics(a) == ["561720", "541611"]


def test_open_state_and_reasons():
    assert scout.open_state(rec("a"), NOW)[0] == "open"
    assert scout.open_state(rec("a", "2026-12-21T05:00:00-06:00"), NOW)[0] == "closed"      # 11:00 UTC < 12:00
    assert scout.open_state(rec("a", "2026-12-21T07:00:00-06:00"), NOW)[0] == "open"        # 13:00 UTC
    assert scout.open_state(rec("a", "2026-12-21"), NOW)[0] == "open"                       # a date: same day kept
    assert scout.open_state(rec("a", "2026-12-20"), NOW)[0] == "closed"
    assert scout.open_state(rec("a", None), NOW) == ("unknown", None)
    assert scout.why_left_out(rec("a", ntype="Award Notice"), NOW) == "not a solicitation"
    assert scout.why_left_out(rec("a", psc="Y1AA"), NOW) == "not services (PSC)"
    assert scout.why_left_out(rec("a", psc="6515"), NOW) == "not services (PSC)"
    assert scout.why_left_out(rec("a", active="No"), NOW) == "archived"
    assert scout.why_left_out(rec("a", "2026-12-01T10:00:00-05:00"), NOW) == "closed (response deadline passed)"
    assert scout.why_left_out(rec("a", ntype="Combined Synopsis/Solicitation"), NOW) is None


def test_search_two_codes_dedupe_sort_and_problems():
    first = page(rec("n1", "2027-01-15T12:00:00-05:00"), rec("n2", "2026-12-29T13:00:00-06:00"),
                 rec("n3", "2026-12-01T10:00:00-05:00"), rec("n4", psc="Z1AA"), total=5)
    second = page(rec("n2"), rec("n5", None, naics="541611"))
    op = Opener([(200, first), (200, second)])
    out = scout.search(KEY, "561720,541611", NOW, 30, None, op)
    assert out["requests"] == 2 and len(op.urls) == 2
    q = urllib.parse.parse_qs(urllib.parse.urlparse(op.urls[1]).query)
    assert q["ncode"] == ["541611"] and q["rdlfrom"] == ["12/21/2026"]
    assert [r["notice_id"] for r in out["rows"]] == ["n2", "n1", "n5"]           # soonest first, unknown last
    assert out["rows"][2]["response_deadline"] == "not given" and not out["rows"][2]["deadline_known"]
    assert out["rows"][0]["set_aside"] == "Total Small Business Set-Aside (FAR 19.5) (SBA)"
    assert out["rows"][0]["place"] == "not given"
    assert scout.place({"city": None, "state": "VT", "country": None}) == "VT (country not given)"
    assert scout.place({"city": "Townshend", "state": "VT", "country": "USA"}) == "Townshend, VT, USA"
    assert "| no attachment: the description only |" in scout.report_lines(
        {"rows": [dict(out["rows"][0], attachments=0)], "left_out": {}, "problems": [], "requests": 1},
        ["561720"], 30, NOW)[2]
    assert out["left_out"] == {"closed (response deadline passed)": 1, "not services (PSC)": 1}
    assert out["problems"] == ["NAICS 561720: 5 notices match, 4 read (one page)"]
    assert all("pointOfContact" not in r for r in out["records"].values())
    assert "jane" not in json.dumps(out["rows"]) + json.dumps(out["records"])
    lines = scout.report_lines(out, ["561720", "541611"], 30, NOW)
    assert lines[1] == ("open service solicitations: 3; left out: closed (response deadline passed) 1; "
                        "not services (PSC) 1")


def test_search_errors_never_show_the_key():
    op = Opener([(403, f"bad key {KEY}"), (429, "limit"), (200, page())])
    out = scout.search(KEY, ["561720", "541611", "561990"], NOW, 30, None, op)
    assert out["requests"] == 2 and len(op.urls) == 2                          # stops at the daily limit
    assert out["problems"] == ["NAICS 561720: HTTP 403: bad key ***", "NAICS 541611: HTTP 429: limit",
                               "SAM.gov's daily limit for this key is reached: no more requests today"]
    down = scout.search(KEY, "561720", NOW, 30, None, Opener([(200, TimeoutError())]))
    assert down["problems"] == ["NAICS 561720: no answer (TimeoutError)"] and KEY not in str(down)
    bad = scout.search(KEY, "561720", NOW, 30, None, Opener([(200, "<html>")]))
    assert bad["problems"] == ["NAICS 561720: the answer was not JSON"]


def test_run_scout_reads_the_key_from_env_and_writes_results(tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text(f"SAM_API_KEY={KEY}\n", encoding="utf-8")
    op = Opener([(200, page(rec("n1"), rec("n2", ntype="Presolicitation")))])
    code = run_scout.main(["--naics", "561720"], op, str(env), str(tmp_path / "results"), NOW)
    assert code == 0
    printed = capsys.readouterr().out
    assert KEY not in printed and "open service solicitations: 1; left out: not a solicitation 1" in printed
    txt = (tmp_path / "results" / "scout-20261221-1200.txt").read_text(encoding="utf-8")
    saved = json.loads((tmp_path / "results" / "scout-20261221-1200.json").read_text(encoding="utf-8"))
    assert KEY not in txt and list(saved) == ["n1"] and "pointOfContact" not in saved["n1"]
    assert run_scout.main(["--naics", "561720"], op, str(tmp_path / "none.env"), str(tmp_path)) == 2
    code = run_scout.main(["--profile", "profiles/firm_a.json"], Opener([(200, page())] * 3), str(env),
                          str(tmp_path / "r2"), NOW)
    assert code == 0 and "NAICS 561720, 561990, 541611" in capsys.readouterr().out
