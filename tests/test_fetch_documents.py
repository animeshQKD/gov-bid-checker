"""fetch_documents.py, offline: SAM.gov is replaced by a fake opener; notices and files are invented."""
import io
import json
import os
import urllib.error
import urllib.parse

import fetch_documents as fd
from test_probe_sam import KEY, FakeResponse

PDF = b"%PDF-1.7\n invented test file"
DOCX = b"PK\x03\x04 invented docx"


def file_link(nid, i):
    return f"https://sam.gov/api/prod/opps/v3/opportunities/resources/files/{nid}f{i}/download"


def make_world(tmp_path, dev=("d1", "d2"), held=("h1",), links=2):
    pool_dir = tmp_path / "pool"
    pool_dir.mkdir()
    data = [{"noticeId": n, "type": "Solicitation", "resourceLinks": [file_link(n, i) for i in range(links)]}
            for n in (*dev, *held)]
    (pool_dir / "search-o.json").write_text(json.dumps({"opportunitiesData": data}), encoding="utf-8")
    (pool_dir / "search-k.json").write_text(json.dumps({"opportunitiesData": []}), encoding="utf-8")
    sets = tmp_path / "sets.json"
    sets.write_text(json.dumps({"development": list(dev), "held_out": list(held), "reserves": ["r1"]}),
                    encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text(f"SAM_API_KEY={KEY}", encoding="utf-8")
    return str(pool_dir), str(sets), str(env)


def fake_sam(seen, desc_status=200, fail_link=None):
    def opener(request, timeout):
        url = request.full_url
        seen.append(url)
        if "noticedesc" in url:
            if desc_status != 200:
                raise urllib.error.HTTPError(url, desc_status, "x", {}, io.BytesIO(b"{}"))
            nid = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["noticeid"]
            return FakeResponse(200, {}, json.dumps({"description": f"<p>text of {nid}</p>"}))
        if url == fail_link:
            raise urllib.error.HTTPError(url, 404, "gone", {}, io.BytesIO(b""))
        name = "Statement of Work.pdf" if url.endswith("f0/download") else "Pricing:Sheet.docx"
        body = PDF if name.endswith(".pdf") else DOCX
        resp = FakeResponse(200, {"Content-Type": "application/octet-stream",
                                  "Content-Disposition": f'attachment; filename="{name}"'}, "")
        resp.read = lambda n=-1: body
        return resp
    return opener


def run(tmp_path, world, max_requests, opener, sleeps=None):
    pool_dir, sets, env = world
    out = tmp_path / "fetch.txt"
    code = fd.main(["--max-requests", str(max_requests), "--out", str(out)], opener=opener,
                   sleep=(sleeps.append if sleeps is not None else (lambda s: None)), env_path=env,
                   docs_dir=str(tmp_path / "docs"), pool_dir=pool_dir, sets_path=sets)
    return code, out.read_text(encoding="utf-8")


def test_names_and_sniff():
    assert fd.safe_name('Pricing:Sheet "v2".docx', 3) == "03_Pricing_Sheet _v2_.docx"
    assert fd.safe_name("", 1, "application/pdf") == "01_attachment.pdf"
    assert fd.filename_from('attachment; filename="SOW.pdf"') == "SOW.pdf"
    assert fd.filename_from("attachment; filename*=UTF-8''Sch%C3%A9ma%20A.pdf") == "Schéma A.pdf"
    assert fd.filename_from("attachment; filename=plain.pdf") == "plain.pdf"
    assert fd.filename_from(None) == ""
    assert [fd.sniff(x) for x in (PDF, DOCX, b"\xd0\xcf\x11\xe0abc", b"  <!DOCTYPE html>", b"xyz")] == [
        "pdf", "zip", "ole", "html", "other"]


def test_first_run_then_resume(tmp_path):
    world = make_world(tmp_path)
    seen, sleeps = [], []
    code, report = run(tmp_path, world, 2, fake_sam(seen), sleeps)
    assert code == 0
    desc = [u for u in seen if "noticedesc" in u]
    assert len(desc) == 2                                  # --max-requests 2: d1, d2; h1 waits
    assert len(seen) - len(desc) == 6                      # 3 notices x 2 attachments
    assert sleeps == [fd.PAUSE_S] * 5                      # a pause between files, none before the first
    assert KEY not in report and "Statement" not in report and "h1" not in report
    assert "API requests made: 2 (at most 2); attachment downloads made: 6" in report
    assert "descriptions waiting: 1" in report
    folder = tmp_path / "docs" / "d1"
    assert sorted(os.listdir(folder)) == ["01_Statement of Work.pdf", "02_Pricing_Sheet.docx",
                                          "description.json", "manifest.json"]
    assert KEY not in (folder / "description.json").read_text(encoding="utf-8")
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert [e["sniff"] for e in m["files"]] == ["pdf", "zip"] and m["description"]["status"] == 200
    assert not (tmp_path / "docs" / "r1").exists()          # reserves are not fetched
    # second run: nothing downloaded again; only the waiting description is asked for
    seen2 = []
    code, report = run(tmp_path, world, 5, fake_sam(seen2))
    assert len(seen2) == 1 and "noticedesc" in seen2[0] and "h1" in seen2[0]
    assert "attachment downloads made: 0" in report


def test_429_stops_descriptions_not_attachments(tmp_path):
    world = make_world(tmp_path)
    seen = []
    code, report = run(tmp_path, world, 10, fake_sam(seen, desc_status=429))
    assert len([u for u in seen if "noticedesc" in u]) == 1
    assert len([u for u in seen if "noticedesc" not in u]) == 6
    assert "answered 429" in report and "description failed (429): 1" in report


def test_final_failure_not_asked_again_unless_retry(tmp_path):
    world = make_world(tmp_path, dev=("d1",), held=())
    code, report = run(tmp_path, world, 0, fake_sam([], fail_link=file_link("d1", 1)))
    assert "failed (404): 1" in report and "files saved: 1" in report
    seen = []
    code, report = run(tmp_path, world, 0, fake_sam(seen))
    assert seen == [] and "final failures, not asked again: 1" in report
    seen = []
    pool_dir, sets, env = world
    fd.main(["--max-requests", "0", "--retry-failed", "--out", str(tmp_path / "f.txt")], opener=fake_sam(seen),
            sleep=lambda s: None, env_path=env, docs_dir=str(tmp_path / "docs"), pool_dir=pool_dir, sets_path=sets)
    assert seen == [file_link("d1", 1)]                     # only the missing file is asked again


def test_passing_failure_is_retried(tmp_path):
    world = make_world(tmp_path, dev=("d1",), held=())
    def flaky(request, timeout):
        raise urllib.error.URLError("network down")
    code, report = run(tmp_path, world, 0, flaky)
    assert "failed (error: URLError): 2" in report
    seen = []
    run(tmp_path, world, 0, fake_sam(seen))
    assert len(seen) == 2


def test_report_only_makes_no_request(tmp_path, capsys):
    world = make_world(tmp_path, dev=("d1", "d2"), held=("h1",))
    run(tmp_path, world, 1, fake_sam([]))
    capsys.readouterr()
    seen = []
    pool_dir, sets, env = world
    out = tmp_path / "r.txt"
    fd.main(["--report-only", "--out", str(out)], opener=fake_sam(seen), sleep=lambda s: None, env_path=env,
            docs_dir=str(tmp_path / "docs"), pool_dir=pool_dir, sets_path=sets)
    printed = capsys.readouterr().out
    report = out.read_text(encoding="utf-8")
    assert seen == [] and "report only, no request" in report
    assert "descriptions saved: 1" in report and "descriptions waiting: 1" in report
    assert "  development 2 of 2: 2 files saved (0 downloaded now), 0 failed, description waiting" in printed
    assert "h1" not in printed and "h1" not in report


def test_no_pdf_and_disagreement(tmp_path):
    world = make_world(tmp_path, dev=("d1",), held=("h1",), links=1)
    def only_docx(request, timeout):
        if "noticedesc" in request.full_url:
            raise urllib.error.HTTPError(request.full_url, 429, "x", {}, io.BytesIO(b""))
        resp = FakeResponse(200, {"Content-Disposition": 'attachment; filename="Form.docx"'}, "")
        resp.read = lambda n=-1: b"\xd0\xcf\x11\xe0 old word file named docx"
        return resp
    code, report = run(tmp_path, world, 0, only_docx)
    assert "notices with no PDF among their saved files: 1" in report
    assert "extension and first bytes disagree: 1" in report
    assert "development positions with no readable document: 1 (d1)" in report
    assert "held_out positions with no readable document: 1" in report and "h1" not in report


def test_docx_counts_as_readable_and_replacements_are_fetched(tmp_path):
    world = make_world(tmp_path, dev=("d1",), held=(), links=1)
    pool_dir, sets, env = world
    data = json.loads(open(os.path.join(pool_dir, "search-o.json")).read())
    data["opportunitiesData"].append({"noticeId": "r1", "type": "Solicitation", "resourceLinks": [file_link("r1", 1)]})
    open(os.path.join(pool_dir, "search-o.json"), "w").write(json.dumps(data))
    with open(os.path.splitext(sets)[0] + "-replacements.json", "w") as f:
        json.dump([{"set": "development", "position": 1, "replaced": "d1", "by": "r1", "reserve": 1}], f)
    seen = []
    code, report = run(tmp_path, world, 0, fake_sam(seen))
    assert seen == [file_link("r1", 1)]                  # the reserve that replaced d1, not d1
    assert "notices with no readable document (PDF or .docx): 0" in report     # Pricing:Sheet.docx is a docx


def test_changed_file_is_fetched_again(tmp_path):
    world = make_world(tmp_path, dev=("d1",), held=(), links=1)
    run(tmp_path, world, 0, fake_sam([]))
    (tmp_path / "docs" / "d1" / "01_Statement of Work.pdf").write_bytes(b"edited")
    seen = []
    run(tmp_path, world, 0, fake_sam(seen))
    assert seen == [file_link("d1", 0)]


def test_missing_sets_file_is_a_message_not_a_traceback(tmp_path, capsys):
    pool_dir, sets, env = make_world(tmp_path)
    code = fd.main(["--max-requests", "0", "--out", str(tmp_path / "f.txt")], opener=fake_sam([]),
                   sleep=lambda s: None, env_path=env, docs_dir=str(tmp_path / "docs"), pool_dir=pool_dir,
                   sets_path=str(tmp_path / "sets3.json"))
    assert code == 2 and "make that pool first" in capsys.readouterr().out
