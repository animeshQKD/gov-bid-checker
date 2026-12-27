"""answers.py (held-out form), verdicts.py, score.py and measure.py, offline: two invented held-out notices, invented
answers and verdicts, and a stub in place of the model. Nothing here is a real held-out notice."""
import json
import os

import pytest
from openpyxl import load_workbook

import answers
import measure
import pool
import score
import verdicts
from tests.test_pipeline import Stub, record

ID1, ID2 = "a" * 32, "b" * 32


@pytest.fixture
def root(tmp_path, monkeypatch):
    docs = tmp_path / "documents"
    for name, nid in (("sets2.json", ID1), ("sets3.json", ID2)):
        docs.mkdir(exist_ok=True)
        (docs / name).write_text(json.dumps({"development": [], "held_out": [nid], "reserves": []}), encoding="utf-8")
        folder = docs / nid
        folder.mkdir()
        (folder / "notice.json").write_text(json.dumps(dict(record(), noticeId=nid)), encoding="utf-8")
        (folder / "01_sow.txt").write_text("Offerors shall submit three (3) past performance references.\n",
                                           encoding="utf-8")
    monkeypatch.setattr(pool, "ROUNDS", {2: {"sets": str(docs / "sets2.json")}, 3: {"sets": str(docs / "sets3.json")}})
    return docs


def fill_answers(path, rows):
    wb = load_workbook(path)
    ws = wb[answers.SHEET]
    titles = [t for t, *_ in answers.COLUMNS]
    for i, r in enumerate(rows, 3):
        for j, t in enumerate(titles, 1):
            ws.cell(i, j, r.get(t, ""))
    wb.save(path)


ANSWERS = [
    {"Notice ID": ID1, "No.": "1", "Kind": "size standard", "Requirement as written": "naicsCode: 561720",
     "File": "notice.json", "Place": "naicsCode", "Mandatory": "Yes"},
    {"Notice ID": ID1, "No.": "2", "Kind": "past performance", "File": "01_sow.txt", "Place": "line 1",
     "Requirement as written": "Offerors shall submit three (3) past performance references.", "Threshold": "3",
     "Unit": "number", "Mandatory": "Yes"},
    {"Notice ID": ID2, "No.": "1", "Kind": "set-aside or socio-economic status", "File": "notice.json",
     "Requirement as written": "typeOfSetAside: SBA (Total Small Business Set-Aside (FAR 19.5))",
     "Place": "typeOfSetAside", "Mandatory": "Yes"},
]


def test_the_answer_form_is_checked_by_row_and_position_and_frozen_once(root, capsys):
    path = str(root / "answers_held_out.xlsx")
    assert answers.held_out_ids() == [ID1, ID2]
    assert answers.main(["--template", path], docs=str(root)) == 0
    assert answers.main(["--template", path], docs=str(root)) == 1                     # never overwritten
    notices = list(load_workbook(path)["Notices"].iter_rows(min_row=2, values_only=True))
    assert [(n[0], n[1]) for n in notices] == [("H01", ID1), ("H02", ID2)]
    capsys.readouterr()
    bad = [dict(ANSWERS[0], File="02_missing.pdf"), dict(ANSWERS[1], Threshold="three"), dict(ANSWERS[2], Kind="x")]
    fill_answers(path, bad)
    problems, per = answers.check(path, [ID1, ID2], str(root))
    assert per == {"H01": 2, "H02": 1}
    assert problems == ["row 3: 'File' is not a file in the notice's folder", "row 4: 'Threshold' is not a number",
                        "row 5: 'Kind' is not one of the listed values"]
    fill_answers(path, ANSWERS)
    assert answers.main(["--check", path], docs=str(root)) == 0
    assert answers.main(["--freeze", path], docs=str(root)) == 0
    assert answers.main(["--freeze", path], docs=str(root)) == 1                       # frozen once
    out = capsys.readouterr().out
    assert "3 rows: H01 2, H02 1" in out and ID1 not in out and ID2 not in out and "references" not in out


def freeze_all(root):
    a = str(root / "answers_held_out.xlsx")
    answers.make_template(a, [ID1, ID2], str(root))
    fill_answers(a, ANSWERS)
    assert answers.main(["--freeze", a], docs=str(root)) == 0
    v = str(root / "verdicts_held_out.xlsx")
    assert verdicts.main(["--form", v]) == 0
    wb = load_workbook(v)
    ws = wb[verdicts.SHEET]
    truth = {"A": ["Met", "Not met", "Met"], "B": ["Met", "Unclear", "Met"], "C": ["Met", "Unclear", "Unclear"]}
    n = 3
    for firm in verdicts.FIRMS:
        for k in truth[firm]:
            ws.cell(n, len(verdicts.COPIED) + 2, k)
            ws.cell(n, len(verdicts.COPIED) + 3, "invented for the test")
            n += 1
    wb.save(v)
    assert verdicts.main(["--freeze", v]) == 0
    return a, v


def test_the_verdict_form_copies_the_frozen_answers_and_checks_them(root, capsys):
    a = str(root / "answers_held_out.xlsx")
    v = str(root / "verdicts_held_out.xlsx")
    answers.make_template(a, [ID1, ID2], str(root))
    fill_answers(a, ANSWERS)
    assert verdicts.main(["--form", v]) == 1                                          # answers not frozen
    assert "not frozen" in capsys.readouterr().out
    answers.main(["--freeze", a], docs=str(root))
    assert verdicts.main(["--form", v]) == 0
    problems, counts = verdicts.check(v, a)
    assert len([p for p in problems if "'Verdict' is empty" in p]) == 9
    wb = load_workbook(v)
    wb[verdicts.SHEET].cell(3, 4, "changed")
    wb.save(v)
    assert "row 3: 'Requirement as written' differs from the frozen answers" in verdicts.check(v, a)[0]
    assert verdicts.summary([("Met", "Yes"), ("Not met", "No")]) == "Bid"            # Mandatory No does not count
    assert verdicts.summary([("To submit", "Yes"), ("Declare", "Yes")]) == "Bid after signing declarations"
    assert verdicts.summary([("Unclear", "Yes"), ("Not met", "Yes")]) == "No-bid"


def test_score_finds_answers_by_words_and_the_size_standard_by_kind():
    ans = [ANSWERS[0], ANSWERS[1]]
    rows = [{"Kind": "size standard", "Requirement as written": "naicsCode: 561720 (the notice's record)"},
            {"Kind": "past performance", "Requirement as written": "three (3) past performance references",
             "Threshold": "3", "Unit": "number"},
            {"Kind": "past performance", "Requirement as written": "past performance references, three"},
            {"Kind": "other", "Requirement as written": "Offerors shall submit three (3) past performance references."}]
    s = score.score_notice(ans, rows)
    assert (s["found"], s["rows that find"], s["repeats"], s["wrong kind"]) == (2, 3, 1, 0)
    assert s["agree"] == {"threshold": [1, 1], "unit": [1, 1]}
    s2 = score.score_notice(ans, rows[3:])
    assert (s2["found"], s2["wrong kind"]) == (0, 1)


def test_measure_refuses_unfrozen_runs_once_per_notice_and_reports_positions_only(root, capsys, monkeypatch):
    assert measure.main(["--run"], root=str(root), model=Stub(), usage={}) == 1
    assert "not frozen" in capsys.readouterr().out
    a, v = freeze_all(root)
    import ocr
    monkeypatch.setattr(ocr, "available", lambda *x: False)
    stub = Stub()
    assert measure.main(["--run"], root=str(root), model=stub, usage={}) == 0
    calls = stub.calls
    assert calls >= 2                                                    # the criteria step for each notice
    assert measure.main(["--run"], root=str(root), model=stub, usage={}) == 0
    assert stub.calls == calls                                           # no notice is run twice
    capsys.readouterr()
    assert measure.main(["--score"], root=str(root)) == 0
    report = capsys.readouterr().out
    assert "Measured: 2 of 2 held-out notices run; refused by the app's limits: 0" in report
    assert "H01: recall 1/2 (50 %)" in report and "H02: recall 1/1 (100 %)" in report
    assert "Firm A: right" in report and "false Met" in report and "Summaries (notice x firm; refused notices apart)" in report
    for secret in (ID1, ID2, "references", "invented for the test", "typeOfSetAside"):
        assert secret not in report
    assert os.path.isfile(root / measure.REPORT)
    with open(a, "ab") as f:                                             # a changed answers file is refused
        f.write(b" ")
    assert measure.main(["--score"], root=str(root)) == 1


def test_a_notice_answered_by_a_backup_is_not_saved(root, monkeypatch, capsys):
    freeze_all(root)
    import ocr
    monkeypatch.setattr(ocr, "available", lambda *x: False)

    class Backup(Stub):
        def __init__(self, usage):
            super().__init__()
            self.usage = usage

        def invoke(self, messages):
            self.usage["by_provider"]["Groq openai/gpt-oss-120b"] = \
                self.usage["by_provider"].get("Groq openai/gpt-oss-120b", 0) + 1
            return super().invoke(messages)

    usage = {"by_provider": {}}
    assert measure.main(["--run"], root=str(root), model=Backup(usage), usage=usage) == 3
    assert "not saved; stopped" in capsys.readouterr().out
    assert not os.path.isfile(root / measure.CHECKER_JSON)


def test_measure_keeps_the_apps_limits(root, monkeypatch, capsys):
    import pymupdf

    import app
    freeze_all(root)
    import ocr
    monkeypatch.setattr(ocr, "available", lambda *x: False)
    big = pymupdf.open()
    for _ in range(app.MAX_PAGES + 1):
        big.new_page()
    big.save(str(root / ID1 / "02_drawings.pdf"))                      # H01: over the page limit
    for i in range(2, app.MAX_FILES + 3):                               # H02: 22 attachments, 2 beyond the app's 20
        (root / ID2 / f"{i:02d}_extra.txt").write_text("Nothing here.\n", encoding="utf-8")
    left, why = measure.as_the_app(str(root / ID2), str(root))
    assert (left, why) == (2, "")
    stub = Stub()
    assert measure.main(["--run"], root=str(root), model=stub, usage={}) == 0
    out = capsys.readouterr().out
    assert f"H01: refused by the app's limits (PDFs of {app.MAX_PAGES + 1} pages together, over {app.MAX_PAGES});" \
           " no model call" in out
    assert "H02: " in out and "2 attachment(s) beyond the app's 20 left out" in out
    assert measure.main(["--score"], root=str(root)) == 0
    report = capsys.readouterr().out
    assert "refused by the app's limits: 1 (H01)" in report and "H01: recall 0/2 (0 %)" in report
    assert "on the notices checked (not refused): recall 1/1 (100 %)" in report and "refused 3" in report
    assert "02_drawings" not in report and "extra" not in report
