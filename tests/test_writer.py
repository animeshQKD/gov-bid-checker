"""writer.py: the memo written by code, and the questions and checks a model writes and code keeps or drops (a
stub stands in for the model)."""
import json

from openpyxl import load_workbook

import matching
import matrix
import run_matching
import writer
from tests.test_matrix import A, ROWS, row


class Stub:
    def __init__(self, reply=None, error=None, raw=None):
        self.reply, self.error, self.raw, self.calls, self.seen = reply, error, raw, 0, ""

    def invoke(self, messages):
        self.calls += 1
        self.seen = messages[-1].content
        if self.error:
            raise self.error
        return self.raw if self.raw is not None else json.dumps(self.reply)


def mtx():
    rows = [row(1, "set-aside or socio-economic status", "typeOfSetAside: SDVOSBC", File="notice.json",
                Place="typeOfSetAside"),
            row(2, "past performance", "Provide three (3) references within the past three years.", Threshold="3",
                Unit="number"),
            row(3, "registration", "Active registration in SAM before award."),
            row(4, "other", "An entity performing core GFEBS data entry MAY NOT HOLD BOTH CONTRACTS."),
            row(5, "representation or certificate to sign", "The Offeror represents that it is, is not ...")]
    verdicts = [matching.verdict("Not met", "SDVOSB: not in the profile", "the row asks for SDVOSB; the profile does "
                                 "not show the firm holds it"),
                matching.verdict("Unclear", "4 of 5 contracts ended after 2023-12-29: janitorial (2023-10-01 to "
                                 "2026-09-30): not similar", "3 contracts asked; 0 of 4 judged of the kind asked"),
                matching.verdict("Met", "SAM.gov registration active: Yes, expires 2027-09-30", "active"),
                matching.verdict("Unclear", "-", "a condition code does not check: read it before bidding"),
                matching.verdict("Declare", "-", "a representation for the firm to complete and sign")]
    return matrix.build(rows, verdicts)


def test_memo_by_code():
    m = mtx()
    memo = writer.memo_by_code(m, "No-bid")
    assert memo == [
        ("Row 1 (set-aside or socio-economic status) is not met: the row asks for SDVOSB; the profile does not show "
         "the firm holds it.", [1]),
        ("A row that is not met makes the summary No-bid, whatever the other rows say (row 1).", [1]),
        ("2 rows to check before bidding: past performance (row 2); other (row 4). Each has a question for the "
         "contracting officer or a check for the firm (sheet Questions and checks).", [2, 4]),
        ("1 declaration to sign (row 5): read it as the solicitation words it before signing.", [5])]
    met = matrix.build([row(1, "registration", "SAM")], [matching.verdict("Met", "-", "active")])
    assert writer.memo_by_code(met, "Bid") == [("Every row that counts is met, by what the profile states.", [1])]
    one = matrix.build([row(1, "past performance", "three references")],
                       [matching.verdict("Unclear", "-", "3 contracts asked")])
    assert writer.memo_by_code(one, "Bid only after checking") == [
        ("1 row to check before bidding: past performance (row 1). It has a question for the contracting officer or a "
         "check for the firm (sheet Questions and checks).", [1])]


def test_items_kept_or_replaced_by_code():
    m = mtx()
    items = writer.check_items([
        {"row": 4, "for": "contracting officer", "text": "Does the bar on holding both contracts apply to a firm "
                                                          "that performs no GFEBS data entry?"},
        {"row": 2, "for": "firm", "text": "Check the 9 contracts."},
        {"row": 3, "for": "firm", "text": "Not an Unclear row."},
        {"row": 4, "for": "firm", "text": "A second item for the same row."}], m)
    assert [(i[0], i[1], i[3]) for i in items] == [(2, "firm", "code"), (4, "contracting officer", "model")]
    assert items[0][2] == "Check: 3 contracts asked; 0 of 4 judged of the kind asked"
    assert items[0][4].startswith('the model\'s text was dropped (check: "9" is not in the row')
    def note(text, n=4):
        out = writer.check_items([{"row": n, "for": "contracting officer", "text": text}], m)
        return [i for i in out if i[0] == n][0]
    assert "names a row" in note("What does R4 mean?")[4]
    assert "names a row" in note("Those paragraphs are not included in the provided text; please send them.")[4]
    assert "names a row" in note("What amounts apply, as they are not stated in the quoted requirement?")[4]
    assert "calls a contract similar" in note("Check which of the 4 recent contracts is similar to the work.", 2)[4]
    assert note("Check the recent contracts; none is similar to the work.", 2)[3] == "model"
    assert note("Check whether a firm without similar contracts may still offer.", 2)[3] == "model"
    assert writer.check_items([{"row": 2, "for": "the buyer", "text": "x"}], m)[0][4] == \
        "the model gave no usable item for this row"
    assert writer._small_numbers("set aside 100 percent", [("R5", "SET ASIDE: 100.00 % FOR")]) == []


def test_write_calls_errors_and_no_unclear_rows():
    m = mtx()
    stub = Stub({"items": [{"row": 2, "for": "firm", "text": "Check which recent contracts were janitorial."}]})
    out = writer.write(m, "No-bid", matrix.why(m), "Janitorial", stub)
    assert stub.calls == 1 and out["error"] == "" and out["memo_by"] == "code" and out["dropped"] == []
    assert out["memo"] == writer.memo_by_code(m, "No-bid")
    assert [i[3] for i in out["items"]] == ["model", "code"]
    assert "R2 [past performance]" in stub.seen and "R1 " not in stub.seen          # only the Unclear rows
    down = writer.write(m, "No-bid", "", "x", Stub(error=TimeoutError()))
    assert down["error"] == "the model could not be reached (TimeoutError)" and [i[3] for i in down["items"]] == \
        ["code", "code"]
    cut = writer.write(m, "No-bid", "", "x", Stub(raw='{"items": [{"row": 2, "for"'))
    assert cut["error"].startswith("the model's reply could not be read: cut off or not JSON (")
    idle = Stub({})
    sure = [r for r in m if r["Verdict"] != "Unclear"]
    assert writer.write(sure, "No-bid", "", "x", idle)["items"] == [] and idle.calls == 0
    long = matrix.build([row(1, "other", "x " * 400 + "END OF LIST")], [matching.verdict("Unclear", "-", "w")])
    assert "END OF LIST" in writer.prompt(long, "t")
    assert "jo.doe" not in writer.prompt(matrix.build(ROWS, [matching.verdict("Unclear", "-", "w")] * 6), "t")


def test_excel_and_run_matching_write(tmp_path):
    m = mtx()
    stub = Stub({"items": [{"row": 4, "for": "contracting officer", "text": "Does the bar apply to a firm doing no "
                                                                           "GFEBS data entry?"}]})
    written = writer.write(m, "No-bid", matrix.why(m), "t", stub)
    path = tmp_path / "w.xlsx"
    matrix.write_excel(str(path), m, "No-bid", A, {"as_of": "2027-01-15"}, written=written)
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "Matrix", "Documents checklist", "Key dates", "Memo", "Questions and checks",
                             "Sources"]
    summary = {r[0]: r[1] for r in wb["Summary"].iter_rows(values_only=True)}
    assert summary["Memo"] == ("written by code from the verdicts (sheet Memo); 2 questions or checks, 1 written by a "
                               "model and kept by code's check, 1 by code (sheet Questions and checks)")
    memo = [r[0] for r in wb["Memo"].iter_rows(values_only=True) if r[0]]
    assert memo[1].startswith("Summary, set by code: No-bid.") and memo[2].startswith("Row 1 (set-aside")
    assert any(x.startswith("Written by code from the verdicts") for x in memo)
    q = list(wb["Questions and checks"].iter_rows(values_only=True))
    assert q[1][:4] == (2, "the firm", "Check: 3 contracts asked; 0 of 4 judged of the kind asked", "code")
    assert q[2][:2] == (4, "contracting officer")
    assert q[4][0] == "Note" and q[4][2].startswith("Drafts. A model wrote these from the quoted rows only")
    down = tmp_path / "down.xlsx"
    matrix.write_excel(str(down), m, "No-bid", A, {"as_of": "2027-01-15"},
                       written=writer.write(m, "No-bid", "", "t", Stub(error=TimeoutError())))
    memo = [r[0] for r in load_workbook(down)["Memo"].iter_rows(values_only=True) if r[0]]
    assert "Questions and checks: the model could not be reached (TimeoutError); every item is code's." in memo

    (tmp_path / "documents" / "devA").mkdir(parents=True)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "criteria-r2-dev01.json").write_text(json.dumps({"rows": ROWS[:4]}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": [], "reserves": []}), encoding="utf-8")
    stub = Stub({"items": []})
    assert run_matching.main(["--positions", "1", "--write"], docs_dir=str(tmp_path / "documents"),
                             results_dir=str(tmp_path / "results"), rounds={2: {"sets": str(sets)}}, here=".",
                             model=stub) == 0
    assert stub.calls == 3                                    # one per firm; no judge without --judge
    assert (tmp_path / "results" / "matrices" / "r2-dev01-firm_c.xlsx").exists()     # --write implies --excel
    text = (tmp_path / "results" / "writer-r2-dev01.txt").read_text(encoding="utf-8")
    assert "R4 for firm (code): Check:" in text and "memo: " in text and "jo.doe" not in text
    replies = json.loads((tmp_path / "results" / "writer-r2-dev01-replies.json").read_text(encoding="utf-8"))
    assert sorted(replies) == ["a", "b", "c"] and json.loads(replies["a"]) == {"items": []}
    summary = (tmp_path / "results" / "matching-r2-summary.txt").read_text(encoding="utf-8").splitlines()
    assert summary[1].startswith("Writer: memo sentences by code ") and summary[1].endswith(
        "; items by the model 0; items by code 6; no answer 0")
