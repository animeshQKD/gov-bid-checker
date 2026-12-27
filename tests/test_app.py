"""app.py, offline: a fake SAM.gov, a stub in place of the model, and no browser."""
import json
import os
import tempfile

import pytest

import app
from tests.test_pipeline import KEY, NID, Opener, Stub, record


def find_temp(prefix):
    return [n for n in os.listdir(tempfile.gettempdir()) if n.startswith(prefix)]


def stub_factory():
    return Stub(), {"by_provider": {}}


FIRM_A = list(app.INVENTED)[0]


class SearchOpener:
    def __init__(self, body):
        self.body, self.urls = body, []

    def __call__(self, request, timeout=None):
        from tests.test_pipeline import FakeResponse
        self.urls.append(request.full_url)
        return FakeResponse(200, {}, json.dumps(self.body))


def test_profile_and_limits(tmp_path):
    p, why = app.profile_of(FIRM_A, None)
    assert p["company"]["Name"].startswith("Firm A") and why == ""
    assert app.profile_of(app.OWN, None) == (None, "Upload your firm's profile, or choose an invented firm.")
    bad = tmp_path / "p.json"
    bad.write_text("{}", encoding="utf-8")
    assert app.profile_of(app.OWN, str(bad))[0] is None
    small = tmp_path / "a.txt"
    small.write_text("x", encoding="utf-8")
    assert app.limits([str(small)]) == ""
    assert app.limits([str(small)] * (app.MAX_FILES + 1)).startswith(f"At most {app.MAX_FILES} files")
    t = app.template()
    assert t.endswith("company_profile.xlsx") and os.path.exists(t)


def test_search_with_the_users_key():
    op = SearchOpener({"totalRecords": 1, "opportunitiesData": [dict(record(), responseDeadLine="2099-01-15T14:00:00-05:00",
                                                                     pointOfContact=[{"email": "jane@x.invalid"}])]})
    status, rows, records, pick = app.search(KEY, "561720", 30, "", FIRM_A, None, op)
    assert status.startswith("**1 open service solicitation** (1 SAM.gov request; left out: none)")
    assert rows[0][-1] == NID and list(records) == [NID] and "pointOfContact" not in records[NID]
    assert pick["value"] == NID
    status, rows, *_ = app.search("bad key", "561720", 30, "", FIRM_A, None, op)
    assert status == "that does not look like a SAM.gov API key" and rows == []
    _s, _r, _rec, _p = app.search(KEY, "", 30, "", FIRM_A, None, SearchOpener({"opportunitiesData": []}))
    assert _s.startswith("**0 open service solicitations** (3 SAM.gov requests")       # the profile's 3 codes


def test_check_found_fetches_checks_and_deletes():
    before = set(find_temp("check-"))
    summary, rows, xlsx, notes = app.check_found(NID, {NID: record()}, KEY, FIRM_A, None, True, stub_factory,
                                                 Opener())
    assert summary.startswith("## ") and rows and xlsx.endswith("matrix_W912WJ27QA012.xlsx") and os.path.exists(xlsx)
    assert "Fetched from SAM.gov: the description (HTTP 200, one request with your key) and 2 of 2 attachments" in notes
    assert KEY not in summary + notes and set(find_temp("check-")) == before          # the folder is gone
    assert app.check_found(NID, {}, KEY, FIRM_A, None)[0] == "Search for open notices first, then choose one."
    assert app.check_found(NID, {NID: record()}, "", FIRM_A, None)[0].startswith("no SAM.gov API key given")


def test_check_uploaded_and_its_record(tmp_path):
    f = tmp_path / "Solicitation W912.txt"
    f.write_text("Offerors shall submit three (3) past performance references.", encoding="utf-8")
    summary, rows, xlsx, notes = app.check_uploaded([str(f)], "", "561720", "sba", "2027-01-15", FIRM_A, None, True,
                                                    stub_factory)
    assert summary.startswith("## ") and "the uploaded solicitation (1 file)" in summary and rows
    assert not f.exists()                                                               # the upload is deleted
    assert "Your uploaded files have been deleted" in notes
    rec = app.uploaded_record(["x.pdf"], "", "", "", "")
    assert rec["title"] == "the uploaded solicitation (1 file)" and rec["naicsCode"] is None
    assert rec["responseDeadLine"] is None
    assert app.deadline_text("2026-12-28T14:00:00-05:00") == "2026-12-28 14:00 (UTC\u201105:00)"
    assert app.deadline_text("2027-01-15T14:00:00Z") == "2027-01-15 14:00 (UTC)"
    assert app.deadline_text("not given") == "not given"
    for bad in (("56172x", "", ""), ("", "SBA;x", ""), ("", "", "15/01/2027")):
        with pytest.raises(ValueError):
            app.uploaded_record(["x.pdf"], "", *bad)
    again = app.check_uploaded([str(f)], "", "", "", "", FIRM_A, None, True, stub_factory)
    assert again[0].startswith("Solicitation W912.txt: deleted after the previous check")
    none = app.check_uploaded([], "", "", "", "", FIRM_A, None, True, stub_factory)
    assert none[0].startswith("Upload the solicitation's files")
    g = tmp_path / "g.txt"
    g.write_text("Offerors shall be registered in SAM.", encoding="utf-8")
    nomodel = app.check_uploaded([str(g)], "", "", "", "", FIRM_A, None, True, lambda: (None, "No model."))
    assert nomodel[0] == "No model. The checker needs it to find the solicitation's requirements." and not g.exists()


def test_the_page_builds_with_exactly_two_public_tools():
    demo = app.build()
    public = sorted(f.api_name for f in demo.fns.values() if f.api_visibility == "public")
    assert public == ["check_solicitation", "search_notices"]


def test_mcp_search_returns_links_and_never_the_key():
    sam = dict(record(), responseDeadLine="2099-01-15T14:00:00-05:00",
               resourceLinks=["https://sam.gov/api/prod/opps/v3/opportunities/resources/files/f1/download",
                              "https://example.invalid/elsewhere"], pointOfContact=[{"email": "jane@x.invalid"}])
    op = SearchOpener({"totalRecords": 1, "opportunitiesData": [sam]})
    out = json.loads(app.find_notices(KEY, "561720", 30, "", "A", "", op))
    assert out["status"].startswith("1 open service solicitation (1 SAM.gov request")
    n = out["notices"][0]
    assert n["notice_id"] == NID and n["attachment_links"] == [sam["resourceLinks"][0]]   # only sam.gov links
    assert "jane@" not in json.dumps(out) and KEY not in json.dumps(out)
    bad = json.loads(app.find_notices("bad key", "561720", 30, "", "A", "", op))
    assert bad["status"] == "that does not look like a SAM.gov API key." and bad["notices"] == []
    assert json.loads(app.find_notices(KEY, "", 30, "", "D", "", op))["status"].startswith('firm must be "A"')
    assert json.loads(app.find_notices(KEY, "", 30, "", "own", "", op))["status"].startswith('with firm "own"')


def test_mcp_check_reads_data_urls_and_sam_links_only():
    import base64
    before = set(find_temp("mcp-")) | set(find_temp("check-"))
    text = base64.b64encode(b"Offerors shall submit three (3) past performance references.").decode()
    out = json.loads(app.check_documents(f"data:text/plain;base64,{text}", "A", "", "", "561720", "SBA",
                                         "2027-01-15T14:00:00-05:00", stub_factory))
    assert out["summary"] in ("No-bid", "Bid only after checking", "Bid") or out["summary"].startswith("Bid after")
    assert out["rows"] and set(out["rows"][0]) == set(app.SHOWN) and out["why"].startswith("the uploaded solicitation")
    assert out["notes"][0] == "The documents were deleted after the check."
    assert not any(n.startswith("Your uploaded files") for n in out["notes"])
    assert set(find_temp("mcp-")) | set(find_temp("check-")) == before                  # nothing left behind
    op = Opener()
    link = "https://sam.gov/api/prod/opps/v3/opportunities/resources/files/f1/download"
    out = json.loads(app.check_documents(link, "B", "", "", "", "", "", stub_factory, op))
    assert op.urls == [link] and out["rows"] == []         # no NAICS and a model that finds nothing: no row
    assert out["summary"].startswith("No requirement was found in these files (1 passage read")
    for refs, why in (("https://example.invalid/a.pdf", "document 1: give a base64 data: URL or a SAM.gov"),
                      ("http://sam.gov/x", "document 1: give a base64 data: URL"),
                      ("https://sam.gov.evil.invalid/x", "document 1: give a base64 data: URL"),
                      ("data:image/png;base64,AAAA", "document 1: a data: URL must be base64, of a PDF"),
                      ("data:application/pdf;base64,***", "document 1: its base64 does not decode"),
                      ("", "Give the solicitation's documents.")):
        assert json.loads(app.check_documents(refs, "A", "", "", "", "", "", stub_factory))["summary"].startswith(why)
    many = " ".join([f"data:text/plain;base64,{text}"] * (app.MAX_FILES + 1))
    assert json.loads(app.check_documents(many, "A", "", "", "", "", "", stub_factory))["summary"].startswith("At most")
    own = json.loads(app.check_documents(f"data:text/plain;base64,{text}", "own", "{}", "", "", "", "", stub_factory))
    assert own["summary"].startswith("The profile") and own["rows"] == []


class Req:
    def __init__(self, forwarded="", host="10.0.0.1"):
        self.headers = {"X-Forwarded-For": forwarded} if forwarded else {}
        self.client = type("C", (), {"host": host})()


def test_checks_per_visitor_are_counted_by_a_salted_hash(monkeypatch):
    monkeypatch.setattr(app, "_CHECKS", {})
    a, b = Req("203.0.113.5, 10.1.1.1"), Req("198.51.100.7")
    assert app.visitor(a) != app.visitor(b) and "203.0.113.5" not in app.visitor(a)
    assert app.visitor(Req(host="192.0.2.9")) == app.visitor(Req(host="192.0.2.9")) != ""
    assert app.visitor(None) == ""
    assert app.checks_left(a, limit=0) is None                       # no limit on a computer
    assert app.checks_left(a, limit=2) == 2
    app.count_check(a)
    app.count_check(a)
    assert app.checks_left(a, limit=2) == 0 and app.checks_left(b, limit=2) == 2
    assert all("203.0.113.5" not in str(k) for k in app._CHECKS)    # no address is kept
    app._CHECKS[("2000-01-01", "old")] = 5
    app.count_check(b)
    assert ("2000-01-01", "old") not in app._CHECKS                   # yesterday's counts go
    assert app.over_limit(2).startswith("This free app allows 2 checks per visitor per day (UTC)")
    assert app.spent("## Bid\n...") and app.spent("No requirement was found in these files (1 passage")
    assert not app.spent("Upload the solicitation's files first.")


def test_no_telemetry_to_hugging_face_or_gradio():
    import subprocess
    import sys
    env = {k: v for k, v in os.environ.items() if k not in ("HF_HUB_DISABLE_TELEMETRY", "GRADIO_ANALYTICS_ENABLED")}
    out = subprocess.run([sys.executable, "-c", "import os, app; import huggingface_hub.constants as c; "
                          "print(os.environ['GRADIO_ANALYTICS_ENABLED'], c.HF_HUB_DISABLE_TELEMETRY)"],
                         capture_output=True, text=True, env=env, cwd=os.path.dirname(os.path.dirname(__file__)))
    assert out.stdout.split() == ["False", "True"], out.stderr[-500:]


def test_the_intro_names_the_daily_limit_only_where_there_is_one():
    assert app.intro(0) == app.INTRO + "\n\n" + app.MEASURED_NOTE
    assert app.intro(3) == app.INTRO + (" This free app allows 3 checks per visitor per day (UTC): a visitor is counted "
                                        "by a salted hash of their address, kept in memory for the day and never "
                                        "written anywhere.") + "\n\n" + app.MEASURED_NOTE
    assert "41 %" in app.MEASURED_NOTE and "26 of 48" in app.MEASURED_NOTE
    assert app.CHECKING.startswith("**Checking…**") and app.SEARCHING == "**Searching SAM.gov…**"


def test_every_button_shows_it_is_working_then_runs_then_comes_back():
    deps = app.build().config["dependencies"]
    clicks = [i for i, d in enumerate(deps) if d["targets"] and d["targets"][0][1] == "click"]
    assert len(clicks) == 3                                              # search, check a notice, check files
    for i in clicks:
        work, back = deps[i + 1], deps[i + 2]
        assert deps[i]["queue"] is False and work["trigger_after"] == i and back["trigger_after"] == i + 1
        assert work["show_progress_on"] and back["queue"] is False
