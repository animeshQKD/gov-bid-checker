"""pipeline.py and run_check.py, offline: a fake SAM.gov, and a stub in place of the model."""
import json

from openpyxl import load_workbook

import company_profile
import pipeline
import run_check
from tests.test_probe_sam import FakeResponse as _Fake


class FakeResponse(_Fake):
    def read(self, n=-1):
        return super().read()

KEY = "SAM-TEST0000-aaaa-bbbb-cccc-1234567890ab"      # invented, not a real key
NID = "cd23ec57f77e42bba298ac508417e1ab"
A = company_profile.load("profiles/firm_a.json")


def record():
    return {"noticeId": NID, "title": "Recreation Area Janitorial Services", "solicitationNumber": "W912WJ27QA012",
            "type": "Combined Synopsis/Solicitation", "classificationCode": "S201", "naicsCode": "561720",
            "typeOfSetAside": "SBA", "typeOfSetAsideDescription": "Total Small Business Set-Aside (FAR 19.5)",
            "responseDeadLine": "2026-12-28T14:00:00-05:00", "postedDate": "2026-12-14", "active": "Yes",
            "fullParentPathName": "DEPT OF DEFENSE.DEPT OF THE ARMY.W2SD ENDIST NEW ENGLAND",
            "resourceLinks": ["https://example.invalid/a1", "https://example.invalid/a2"]}


class Opener:
    def __init__(self):
        self.urls = []

    def __call__(self, request, timeout=None):
        url = request.full_url
        self.urls.append(url)
        if "noticedesc" in url:
            return FakeResponse(200, {}, json.dumps({"description": "<p>Offerors shall submit three (3) past "
                                                                    "performance references.</p>"}))
        r = FakeResponse(200, {"Content-Type": "text/plain",
                               "Content-Disposition": f'attachment; filename="sow{url[-1]}.txt"'},
                         "Contractor shall clean the restrooms daily.\nOffers are due 28 December 2026.")
        return r


class Stub:
    def __init__(self):
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        return json.dumps({"criteria": [], "items": []})


def test_fetch_writes_the_folder_and_never_the_key(tmp_path):
    folder = tmp_path / "n"
    op = Opener()
    rec = dict(record(), pointOfContact=[{"email": "jane@agency.invalid"}])
    m = pipeline.fetch(rec, KEY, str(folder), op, max_files=1)
    assert len(op.urls) == 2 and "noticedesc" in op.urls[0]            # the description, then one attachment
    assert m["description"]["status"] == 200 and m["skipped"] == 1
    assert [e["file"] for e in m["files"]] == ["01_sow1.txt"]
    saved = {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir()}
    assert sorted(saved) == ["01_sow1.txt", "description.json", "manifest.json", "notice.json"]
    assert all(KEY not in t for t in saved.values()) and "jane" not in saved["notice.json"]
    nokey = pipeline.fetch(record(), "", str(tmp_path / "m"), Opener())
    assert nokey["description"] == {} and len(nokey["files"]) == 2


def test_check_with_a_stub_model(tmp_path):
    folder = tmp_path / "n"
    m = pipeline.fetch(record(), KEY, str(folder), Opener())
    stub = Stub()
    out = pipeline.check(str(folder), record(), A, stub, excel_path=str(tmp_path / "x.xlsx"), manifest=m)
    kinds = [r["Kind"] for r in out["rows"]]
    assert "set-aside or socio-economic status" in kinds and "size standard" in kinds     # the record's code rows
    assert out["summary"] in ("Bid", "Bid only after checking", "No-bid") or out["summary"].startswith("Bid after")
    assert out["written"]["memo_by"] == "code" and stub.calls >= 1
    wb = load_workbook(tmp_path / "x.xlsx")
    assert "Memo" in wb.sheetnames and "Questions and checks" in wb.sheetnames
    src = [r for r in wb["Sources"].iter_rows(values_only=True)]
    assert any(r[0] == "01_sow1.txt" for r in src)


def test_run_check_fetches_once_then_reuses_the_folder(tmp_path, capsys):
    results = tmp_path / "results"
    results.mkdir()
    (results / "scout-20261221-1117.json").write_text(json.dumps({NID: record()}), encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text(f"SAM_API_KEY={KEY}\n", encoding="utf-8")
    op = Opener()
    kw = dict(docs_dir=str(tmp_path / "documents"), results_dir=str(results), env_path=str(env), model=Stub(),
              opener=op)
    assert run_check.main(["--notice", NID], **kw) == 0
    first = capsys.readouterr().out
    assert "fetched: description HTTP 200 (1 request); attachments 2 of 2" in first and KEY not in first
    assert len(op.urls) == 3
    assert run_check.main(["--notice", NID], **kw) == 0
    assert "no request" in capsys.readouterr().out and len(op.urls) == 3
    text = (results / f"check-{NID[:8]}-firm_a.txt").read_text(encoding="utf-8")
    assert text.startswith(f"run_check.py {pipeline.FILES_VERSION}: notice {NID}; profile firm_a; summary ")
    assert (results / f"check-{NID[:8]}-firm_a.xlsx").exists()
    assert run_check.main(["--notice", "nope"], **kw) == 2
    saved = json.loads((results / f"check-{NID[:8]}-rows.json").read_text(encoding="utf-8"))
    assert saved["notice"] == NID and saved["rows"]
    stub = Stub()
    assert run_check.main(["--notice", NID, "--reuse-rows"], **dict(kw, model=stub)) == 0
    assert "rows of an earlier run (no criteria call)" in capsys.readouterr().out
    assert stub.calls <= 2                                                 # the judge and the Writer at most
