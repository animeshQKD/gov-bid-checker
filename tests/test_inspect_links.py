"""inspect_links.py: offline, on an invented page shaped like the probe's."""
import json

import inspect_links as il

NID = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"


def notice(nid=NID, ntype="Solicitation", psc="R408", links=2, setaside="SBA", dept="DEPT OF DEFENSE"):
    return {"noticeId": nid, "type": ntype, "classificationCode": psc, "typeOfSetAside": setaside,
            "fullParentPathName": f"{dept}.OFFICE",
            "resourceLinks": [f"https://sam.gov/api/prod/opps/v3/opportunities/resources/files/"
                              f"f{i}9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4/download?api_key=null&token="
                              for i in range(links)] or None,
            "description": f"https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid={nid}",
            "additionalInfoLink": None,
            "uiLink": f"https://sam.gov/opp/{nid}/view",
            "links": [{"rel": "self", "href": f"https://api.sam.gov/prod/opportunities/v2/search?noticeid={nid}"}]}


PAGE = {"opportunitiesData": [
    notice(),
    notice(ntype="Combined Synopsis/Solicitation", psc="J065", links=1, setaside=None, dept="VETERANS AFFAIRS"),
    notice(psc="6515", links=3),                    # goods: a digit
    notice(ntype="Award Notice", links=1),          # not a solicitation
    notice(links=0),                                # no attachment
    notice(psc=None, links=1),                      # no PSC
]}


def test_urls_in_handles_strings_lists_and_dicts():
    assert il.urls_in("not a link") == [] and il.urls_in(None) == []
    assert il.urls_in([{"rel": "self", "href": "https://a.example/x"}, "https://b.example/y"]) == [
        "https://a.example/x", "https://b.example/y"]


def test_shape_hides_ids_and_values():
    url = (f"https://sam.gov/api/prod/opps/v3/opportunities/resources/files/{NID}/download"
           f"?api_key=SECRETVALUE&token=abc")
    s = il.shape(url)
    assert s == "sam.gov/api/prod/opps/v3/opportunities/resources/files/{id}/download  ?api_key&token"
    assert "SECRETVALUE" not in s and NID not in s
    assert il.shape("https://API.sam.gov/prod/opportunities/v1/noticedesc?noticeid=1") == \
        "api.sam.gov/prod/opportunities/v1/noticedesc  ?noticeid"


def test_key_values():
    assert il.key_values("https://x.example/?api_key=null") == []
    assert il.key_values("https://x.example/?api_key=***") == []
    assert il.key_values("https://x.example/?api_key=SAM-abc") == ["SAM-abc"]


def test_report_counts_and_candidates():
    lines, leaks = il.report(PAGE)
    text = "\n".join(lines)
    assert leaks == 0
    assert "resourceLinks: 8 links on 5 notices" in text            # 2+1+3+1+0+1
    assert "description: 6 links on 6 notices" in text
    assert "additionalInfoLink: 0 links on 0 notices" in text
    assert "    8  sam.gov/api/prod/opps/v3/opportunities/resources/files/{id}/download  ?api_key&token" in text
    assert "notices: 2; attachment links: 3; most on one notice: 2" in text
    assert "(none)" in text and "VETERANS AFFAIRS" in text
    assert NID not in text


def test_main_flags_a_leaked_key(tmp_path, capsys):
    page = {"opportunitiesData": [dict(notice(), uiLink="https://sam.gov/opp/x/view?api_key=REALKEY")]}
    path = tmp_path / "page.json"
    path.write_text(json.dumps(page), encoding="utf-8")
    out = tmp_path / "r.txt"
    assert il.main([str(path), "--out", str(out)]) == 1
    text = out.read_text(encoding="utf-8")
    assert "requests made: 0" in text and "links still holding an api_key value: 1" in text
    assert "REALKEY" not in text


def test_main_clean_page(tmp_path):
    path = tmp_path / "page.json"
    path.write_text(json.dumps(PAGE), encoding="utf-8")
    assert il.main([str(path), "--out", str(tmp_path / "r.txt")]) == 0
