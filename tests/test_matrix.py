"""matrix.py: the matrix of one notice for one firm, and its Excel file."""
import json

import pytest
from openpyxl import load_workbook

import company_profile
import criteria
import matching
import matrix
import run_matching

A = company_profile.load("profiles/firm_a.json")


def row(no, kind, req, **kw):
    r = {"No.": str(no), "Kind": kind, "Requirement as written": req, "File": "sol.pdf", "Place": "p. 2",
         "Heading": "", "Threshold": "", "Unit": "", "Scale": "", "Period": "", "Mandatory": "Yes",
         "Documents asked": "", "Notes": "", "How decided": criteria.HOW_MODEL}
    r.update(kw)
    return r


def verdict(v, **kw):
    out = matching.verdict(v, "-", "working")
    out.update(kw)
    return out


ROWS = [row(1, "set-aside or socio-economic status", "typeOfSetAside: SBA", File="notice.json",
            Place="typeOfSetAside", **{"How decided": criteria.HOW_CODE}),
        row(2, "submission requirement", "Return the signed SF 1449.", **{"Documents asked": "signed SF 1449"}),
        row(3, "representation or certificate to sign", "The Offeror represents that it is, is not ...",
            **{"Documents asked": "None - made by submission of offer"}),
        row(4, "past performance", "Three references; questions to jo.doe@agency.gov or 555-123-4567",
            **{"Documents asked": "a list of references"}),
        row(5, "other", "=HYPERLINK(\"http://x\")\x07 binds a joint venture", File="description.json",
            Place="description"),
        row(6, "size standard", "Size standard 500 employees", Mandatory="No")]
VERDICTS = [verdict("Met"), verdict("To submit", **{"Documents to submit": "signed SF 1449"}), verdict("Declare"),
            verdict("Unclear"), verdict("Not applicable"), verdict("Met")]


def test_build_masks_dedupes_documents_and_says_what_counts():
    m = matrix.build(ROWS, VERDICTS)
    assert [r["No."] for r in m] == [1, 2, 3, 4, 5, 6]
    assert m[0]["Where"] == "the notice's record on SAM.gov (typeOfSetAside)"
    assert m[4]["Where"] == "the notice's description on SAM.gov"
    assert m[1]["Documents asked"] == "signed SF 1449"                       # the row's and the verdict's: once
    assert m[2]["Documents asked"] == ""                                     # "None - ..." is no document
    assert "[e-mail]" in m[3]["Requirement as written"] and "[phone]" in m[3]["Requirement as written"]
    assert "jo.doe" not in json.dumps(m)
    assert [r["Counts in summary"] for r in m] == ["Yes", "No", "Yes", "Yes", "No", "No (Mandatory No)"]
    three = matrix.build([row(1, "past performance", "three (3) references", Threshold="3", Unit="number",
                              Period="within the past three years")], [verdict("Unclear")])
    assert three[0]["Threshold"] == "3; within the past three years"                 # not "3 number"


def test_why_and_the_checklist():
    m = matrix.build(ROWS, VERDICTS)
    assert matrix.why(m) == ("1 row to check (row 4); 1 declaration to sign (row 3). Not in the summary: 1 "
                             "submission step (row 2), in the documents checklist; 1 row not applicable (row 5); "
                             "1 row marked Mandatory No (row 6)")
    items = matrix.checklist(m)
    assert [(i[1], i[3]) for i in items] == [("Submission step", [2]), ("Representation to sign", [3]),
                                             ("Document a row asks for", [4])]
    assert items[0][2] == "signed SF 1449" and items[2][0] == "a list of references"
    same = matrix.checklist(matrix.build([row(1, "submission requirement", "Technical Proposal",
                                              **{"Documents asked": "Technical Proposal."})], [verdict("To submit")]))
    assert same[0][2] == ""                                                  # the step names its document itself


def test_excel_sheets_text_not_formulas_and_no_overwrite(tmp_path):
    m = matrix.build(ROWS, VERDICTS)
    record = {"noticeId": "devA", "title": "Janitorial services", "solicitationNumber": "W1", "naicsCode": "561720",
              "typeOfSetAside": "SBA", "typeOfSetAsideDescription": "Total Small Business Set-Aside",
              "responseDeadLine": "2027-01-15T14:00:00-05:00", "fullParentPathName": "DEPT.AGENCY.OFFICE",
              "uiLink": "https://sam.gov/opp/devA/view"}
    manifest = {"files": [{"file": "sol.pdf", "sha256": "ab" * 32, "bytes": 10}, {"index": 2, "status": 404}],
                "description": {"status": 200, "date": "2026-12-17"}}
    facts = {"naics": ["561720"], "as_of": "2027-01-15", "as_of_is": "the response deadline",
             "similar": {0: ("similar", "cleaning"), 2: ("not similar", "HR"), "work": "janitorial"}}
    path = tmp_path / "m.xlsx"
    matrix.write_excel(str(path), m, "Bid only after checking", A, facts, record, manifest, {"matrix": "x"})
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "Matrix", "Documents checklist", "Key dates", "Similar work", "Sources"]
    summary = {r[0]: r[1] for r in wb["Summary"].iter_rows(values_only=True)}
    assert summary["Summary"] == "Bid only after checking" and summary["Buyer"] == "DEPT / AGENCY"
    assert summary["Set-aside"] == "Total Small Business Set-Aside (SBA)"
    assert summary["Notice ID (SAM.gov API)"] == "devA"
    assert summary["Solicitation number"] == "W1 (SAM.gov's page shows it as the Notice ID)"
    cell = wb["Matrix"]["C6"]
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK") and "\x07" not in cell.value
    sim = list(wb["Similar work"].iter_rows(values_only=True))
    assert sim[2][:3] == (1, "janitorial services, two office buildings", "similar") and sim[3][0] == 3
    src = list(wb["Sources"].iter_rows(values_only=True))
    assert src[1][:2] == ("sol.pdf", "ab" * 32) and ("Description", "read from the SAM.gov API on 2026-12-17", None) in src
    same = tmp_path / "same.xlsx"
    matrix.write_excel(str(same), m, "Bid", A, facts, dict(record, fullParentPathName="VA, DEPT OF.VA, DEPT OF.X"))
    assert {r[0]: r[1] for r in load_workbook(same)["Summary"].iter_rows(values_only=True)}["Buyer"] == "VA, DEPT OF"
    with pytest.raises(FileExistsError):
        matrix.write_excel(str(path), m, "Bid", A, facts, record, manifest)
    nojudge = tmp_path / "n.xlsx"
    matrix.write_excel(str(nojudge), m, "Bid", A, dict(facts, similar={}), description_saved=True)
    wb = load_workbook(nojudge)
    assert "Similar work" not in wb.sheetnames
    src = list(wb["Sources"].iter_rows(values_only=True))
    assert ("Description", "read from the SAM.gov API (the manifest records no date)", None) in src


def test_run_matching_writes_a_matrix_per_firm(tmp_path):
    (tmp_path / "documents" / "devA").mkdir(parents=True)
    (tmp_path / "documents" / "devA" / "notice.json").write_text(json.dumps(
        {"noticeId": "devA", "title": "Janitorial services", "naicsCode": "561720",
         "responseDeadLine": "2027-01-15T14:00:00-05:00"}), encoding="utf-8")
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "criteria-r2-dev01.json").write_text(json.dumps({"rows": ROWS[:4]}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": [], "reserves": []}), encoding="utf-8")
    kw = dict(docs_dir=str(tmp_path / "documents"), results_dir=str(tmp_path / "results"),
              rounds={2: {"sets": str(sets)}}, here=".")
    assert run_matching.main(["--positions", "1"], **kw) == 0
    assert not (tmp_path / "results" / "matrices").exists()                  # only with --excel
    for _ in range(2):                                                       # the second run writes over the first
        assert run_matching.main(["--positions", "1", "--excel"], **kw) == 0
    for n in "abc":
        wb = load_workbook(tmp_path / "results" / "matrices" / f"r2-dev01-firm_{n}.xlsx")
        assert wb["Matrix"].max_row == 5 and "Similar work" not in wb.sheetnames
