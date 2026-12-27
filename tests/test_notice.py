"""notice.py, offline, on invented records."""
import json
import os

import notice

REC = {"noticeId": "d1", "solicitationNumber": "W912-27-Q-0001", "title": "Janitorial services",
       "type": "Combined Synopsis/Solicitation", "postedDate": "2026-12-14", "naicsCode": "561720",
       "naicsCodes": ["561720", "561790"], "classificationCode": "S201", "typeOfSetAside": "SBA",
       "typeOfSetAsideDescription": "Total Small Business Set-Aside (FAR 19.5)",
       "responseDeadLine": "2026-12-29T14:00:00-05:00", "fullParentPathName": "DEPT OF DEFENSE.DEPT OF THE ARMY.W6QK ACC",
       "placeOfPerformance": {"city": {"code": "1", "name": "Pensacola"}, "state": {"code": "FL", "name": "Florida"},
                              "zip": "32501", "country": {"code": "USA", "name": "UNITED STATES"}},
       "resourceLinks": ["https://sam.gov/api/prod/opps/v3/opportunities/resources/files/x/download"],
       "pointOfContact": [{"fullName": "Jane Officer", "email": "jane@agency.invalid"}], "active": "Yes"}


def test_facts():
    f = notice.facts(REC)
    assert f["set_aside_code"] == "SBA" and f["set_aside_text"] == "Total Small Business Set-Aside (FAR 19.5)"
    assert f["naics"] == ["561720", "561790"] and f["psc"] == "S201"
    assert f["response_deadline"] == "2026-12-29T14:00:00-05:00"
    assert f["response_deadline_parsed"] == "2026-12-29T14:00:00-05:00"
    assert f["place"] == {"city": "Pensacola", "state": "Florida", "zip": "32501", "country": "USA"}
    assert (f["department"], f["agency"], f["office"]) == ("DEPT OF DEFENSE", "DEPT OF THE ARMY", "W6QK ACC")
    assert f["attachment_links"] == 1 and "pointOfContact" not in json.dumps(f)


def test_no_set_aside_and_missing_fields():
    for code in ("", "NONE", None):
        f = notice.facts(dict(REC, typeOfSetAside=code, typeOfSetAsideDescription="None"))
        assert f["set_aside_code"] is None and f["set_aside_text"] is None
    f = notice.facts({"noticeId": "x", "responseDeadLine": "29 Dec 2026", "placeOfPerformance": None})
    assert f["response_deadline"] == "29 Dec 2026" and f["response_deadline_parsed"] is None
    assert f["place"]["country"] is None and f["naics"] == [] and f["department"] is None


def test_main_writes_notice_json_and_hides_held_out(tmp_path):
    pool_dir = tmp_path / "pool2"
    pool_dir.mkdir()
    held = dict(REC, noticeId="h1", title="Secret held-out title")
    (pool_dir / "search-o.json").write_text(json.dumps({"opportunitiesData": [REC, held]}), encoding="utf-8")
    (pool_dir / "search-k.json").write_text(json.dumps({"opportunitiesData": []}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["d1"], "held_out": ["h1"], "reserves": []}), encoding="utf-8")
    docs, out = tmp_path / "documents", tmp_path / "r.txt"
    rounds = {2: {"sets": str(sets), "pool_dir": str(pool_dir)}}
    assert notice.main(["--out", str(out)], docs_dir=str(docs), rounds=rounds) == 0
    saved = json.loads((docs / "d1" / "notice.json").read_text(encoding="utf-8"))
    assert saved["noticeId"] == "d1" and "pointOfContact" not in saved
    assert (docs / "h1" / "notice.json").exists()
    text = out.read_text(encoding="utf-8")
    assert "written for 2 notices (1 development, 1 held out)" in text
    assert "1. d1  Combined Synopsis/Solicitation; set-aside SBA (Total Small Business Set-Aside (FAR 19.5))" in text
    assert "h1" not in text and "Secret" not in text and "Jane" not in text


def test_extract_skips_notice_json(tmp_path):
    import extract
    (tmp_path / "notice.json").write_text("{}", encoding="utf-8")
    assert extract.read_notice(str(tmp_path)) == []
