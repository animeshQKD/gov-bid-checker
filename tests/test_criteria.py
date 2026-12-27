"""criteria.py and run_criteria.py, offline, with a fake model and invented passages."""
import json
import os

from langchain_core.messages import AIMessage

import answers
import criteria
import run_criteria
from passages import Passage

P1 = Passage("P1", "sol.pdf", "p. 2", "SECTION L - INSTRUCTIONS",
             "This acquisition is 100% set aside for small business concerns. The NAICS code is 561720 with a "
             "size standard of $22.0 million. Offerors shall provide three (3) past performance references "
             "within the past five years. Contact jane.officer@agency.invalid or 555-123-4567.")
P2 = Passage("P2", "sol.pdf", "p. 9", "52.212-4 CONTRACT TERMS",
             "52.219-6 Notice of Total Small Business Set-Aside (NOV 2020)\nThe contractor shall submit invoices.")
P3 = Passage("P3", "WD 2015-4561.pdf", "p. 1", "", "Janitor 17.25 fringe benefits experience")
FACTS = {"set_aside_code": "SBA", "set_aside_text": "Small Business Set Aside - Total", "naics": ["561720"]}


class FakeModel:
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []

    def invoke(self, messages):
        self.seen.append(messages[1].content)
        return AIMessage(self.replies.pop(0) if self.replies else '{"criteria": []}')


def reply(*items):
    return json.dumps({"criteria": list(items)})


def test_quote_and_threshold_checks():
    assert criteria.quoted_in("set aside for small business ... size standard of $22.0 million", P1.text)
    assert not criteria.quoted_in("size standard of $22.0 million ... set aside", P1.text)        # order
    assert criteria.quoted_in("set  aside FOR small business", P1.text)                         # spaces, case
    assert criteria.threshold_in("3", "three (3) past performance references")
    assert criteria.threshold_in("3", "three past performance references")                    # a number word
    assert criteria.threshold_in("22.0", "size standard of $22.0 million")
    assert not criteria.threshold_in("22", "size standard of $25.0 million")


def test_mask():
    assert criteria.mask("Contact jane.officer@agency.invalid or 555-123-4567.") == "Contact [e-mail] or [phone]."
    assert criteria.mask("52.219-6 (NOV 2020) $22.0 million 561720") == "52.219-6 (NOV 2020) $22.0 million 561720"


def test_candidates_leave_out_wage_determinations():
    assert [p.id for p in criteria.candidates([P1, P2, P3])] == ["P1", "P2"]


def test_extract_keeps_checked_rows_and_merges():
    model = FakeModel([reply(
        {"passage": "P1", "kind": "size standard", "requirement": "NAICS code is 561720 with a size standard of $22.0 million",
         "threshold": "22.0", "unit": "dollars", "scale": "million", "mandatory": "Yes"},
        {"passage": "P1", "kind": "past performance", "requirement": "three (3) past performance references within the past five years",
         "threshold": "3", "unit": "number", "period": "within the past five years"},
        {"passage": "P1", "kind": "past performance", "requirement": "five past performance references",   # not in the text
         "threshold": "5"},
        {"passage": "P2", "kind": "set-aside or socio-economic status",
         "requirement": "52.219-6 Notice of Total Small Business Set-Aside (NOV 2020)"},
        {"passage": "P9", "kind": "other", "requirement": "The contractor shall submit invoices."},       # wrong id
        {"passage": "P1", "kind": "size standard", "requirement": "size standard of $22.0 million",      # wrong number
         "threshold": "25", "unit": "dollars", "scale": "billion"})])
    rows, report = criteria.extract([P1, P2, P3], FACTS, model)
    assert report["candidates"] == 2 and report["calls"] == 1 and report["proposed"] == 6
    assert report["dropped"] == {"quoted words not in the passage": 1}
    assert report["kept"] == 5
    kinds = [r["Kind"] for r in rows]
    assert kinds[:2] == ["set-aside or socio-economic status", "size standard"]           # code rows first
    assert rows[0]["Requirement as written"] == "typeOfSetAside: SBA (Small Business Set Aside - Total)"
    assert rows[0]["How decided"] == criteria.HOW_CODE and rows[0]["File"] == "notice.json"
    size = [r for r in rows if r["Kind"] == "size standard" and r["How decided"] == criteria.HOW_MODEL]
    assert len(size) == 1 and size[0]["Threshold"] == "22.0" and size[0]["Scale"] == "million"
    assert "also in sol.pdf, p. 2" in size[0]["Notes"] or size[0]["Notes"] == ""
    pp = [r for r in rows if r["Kind"] == "past performance"]
    assert len(pp) == 1 and pp[0]["Threshold"] == "3" and pp[0]["Unit"] == "number"
    invoices = [r for r in rows if "invoices" in r["Requirement as written"]]
    assert invoices and invoices[0]["Source passage"] == "P2"                                # found by its words
    assert [r["No."] for r in rows] == [str(i) for i in range(1, len(rows) + 1)]
    assert "Janitor" not in model.seen[0]                                                     # no wage determination


def test_wrong_threshold_is_kept_out_with_a_note():
    model = FakeModel([reply({"passage": "P1", "kind": "size standard", "requirement": "size standard of $22.0 million",
                              "threshold": "25", "unit": "dollars", "scale": "million"})])
    rows, _ = criteria.extract([P1], {}, model)
    assert rows[0]["Threshold"] == "" and "'25' is not in the quoted words" in rows[0]["Notes"]


def test_bad_reply_is_split_and_asked_again():
    model = FakeModel(["sorry, no JSON", '{"criteria": []}', '{"criteria": []}'])
    rows, report = criteria.extract([P1, P2], {}, model)
    assert report["not JSON"] == 1 and report["split"] == 1 and report["calls"] == 3 and rows == []


def test_form_lists():
    assert "past performance" in answers.KINDS and answers.COLUMNS[0][0] == "Notice ID"


def test_run_criteria_development_only(tmp_path, capsys):
    folder = tmp_path / "documents" / "devA"
    folder.mkdir(parents=True)
    (folder / "01_sol.txt").write_text(P1.text, encoding="utf-8")
    (folder / "notice.json").write_text(json.dumps({"noticeId": "devA", "typeOfSetAside": "SBA",
                                                    "typeOfSetAsideDescription": "Total", "naicsCode": "561720"}),
                                        encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": ["heldB"], "reserves": []}), encoding="utf-8")
    rounds = {2: {"sets": str(sets)}}
    model = FakeModel([reply({"passage": "P1", "kind": "past performance",
                              "requirement": "three (3) past performance references", "threshold": "3", "unit": "number"})])
    args = ["--positions", "1"]
    assert run_criteria.main(args, docs_dir=str(tmp_path / "documents"), rounds=rounds, model=model,
                             results_dir=str(tmp_path / "results")) == 0
    txt = (tmp_path / "results" / "criteria-r2-dev01.txt").read_text(encoding="utf-8")
    assert "3 criteria" in txt and "[past performance] three (3) past performance references" in txt
    assert "jane" not in txt
    assert run_criteria.main(["--positions", "2"], docs_dir=str(tmp_path / "documents"), rounds=rounds,
                             model=model) == 2                                              # no held-out by number


# ---------------------------------------------------------------- zip18 (2026-12-17b)
def _row(kind, req, heading="", how=criteria.HOW_MODEL, place="p. 1", file="sol.pdf", threshold=""):
    return {"Kind": kind, "Requirement as written": req, "File": file, "Place": place, "Heading": heading,
            "Threshold": threshold, "Unit": "", "Scale": "", "Period": "", "Mandatory": "Yes",
            "Documents asked": "", "Notes": "", "How decided": how, "Source passage": "P1"}


def test_quote_found_without_page_furniture_and_across_a_cut():
    text = ("6. Offeror shall submit a Capability Statement that demonstrates their aptitude to include:\n"
            "Combined Synopsis/Solicitation Notice\nPage 2 of 3\nCombined Synopsis/Solicitation Notice\n"
            "- Written procedures for semi-annual inspections.\nIt is the responsibility of the quoter. Failure"
            " to provide sufficient")
    a = Passage("P7", "syn.pdf", "pp. 2-3", "", text,
                text.replace("Combined Synopsis/Solicitation Notice\nPage 2 of 3\nCombined Synopsis/Solicitation "
                             "Notice\n", ""))
    b = Passage("P8", "syn.pdf", "p. 3", "", "information will result in the quote being considered not "
                                             "technically acceptable.")
    other = Passage("P9", "other.pdf", "p. 1", "", "Capability Statement")
    model = FakeModel([reply(
        {"passage": "P7", "kind": "submission requirement",
         "requirement": "Offeror shall submit a Capability Statement that demonstrates their aptitude to include: "
                        "- Written procedures for semi-annual inspections."},
        {"passage": "P7", "kind": "submission requirement",
         "requirement": "It is the responsibility of the quoter. Failure to provide sufficient information will result "
                        "in the quote being considered not technically acceptable."},
        {"passage": "P7", "kind": "other", "requirement": "words that are nowhere"})])
    rows, report = criteria.extract([a, b, other], {}, model)
    assert report["kept"] == 2 and report["dropped"] == {"quoted words not in the passage": 1}
    assert rows[0]["Place"] == "pp. 2-3" and rows[1]["Place"] == "pp. 2-3"      # P7 joined to P8 (p. 3)
    assert report["dropped rows"] == [{"passage": "P7", "kind": "other", "why": "quoted words not in the passage",
                                       "requirement": "words that are nowhere"}]


def test_merge_statements_of_one_provision_and_title_lines():
    h = "SECTION E > E.5 52.240-90 SECURITY PROHIBITIONS AND EXCLUSIONS"
    rows = criteria.merge([
        _row("set-aside or socio-economic status", "typeOfSetAside: SBA (Total)", how=criteria.HOW_CODE,
             file="notice.json", place="typeOfSetAside"),
        _row("representation or certificate to sign", "E.5 52.240-90 SECURITY PROHIBITIONS AND EXCLUSIONS "
             "REPRESENTATIONS AND CERTIFICATIONS (NOV 2025)", heading="A.1 CONTENTS", place="p. 2"),
        _row("representation or certificate to sign", "the Offeror represents that it will not provide covered "
             "telecommunications equipment", heading=h, place="p. 33"),
        _row("representation or certificate to sign", "the offeror certifies that it does not conduct any "
             "restricted business operations in Sudan", heading=h, place="p. 33"),
        _row("representation or certificate to sign", "the offeror represents that it does not export any "
             "sensitive technology to the government of Iran", heading=h, place="p. 33"),
        _row("registration", "52.204-7 SYSTEM FOR AWARD MANAGEMENT—REGISTRATION NOV 2025", place="p. 29"),
        _row("registration", "All respondents must have an active registration in the System for Award "
             "Management (SAM)", place="p. 1", file="syn.pdf"),
        _row("set-aside or socio-economic status", "52.219-6 Notice of Total Small Business Set-Aside", place="p. 9"),
        _row("representation or certificate to sign", "the offeror represents that it is a certified SDVOSB",
             heading="SECTION E > E.2 ADDENDUM to FAR 52.212-1 INSTRUCTIONS", place="p. 30"),
        _row("representation or certificate to sign", "the offeror represents that it is not an inverted domestic "
             "corporation", heading="SECTION E > E.2 ADDENDUM to FAR 52.212-1 INSTRUCTIONS", place="p. 31")])
    reqs = [r["Requirement as written"] for r in rows]
    assert len(rows) == 5
    assert rows[0]["Notes"] == "also in sol.pdf, p. 9"                        # 52.219-6 line joins the code row
    assert reqs[1].startswith("the Offeror represents that it will not provide")   # words kept, not the title
    assert "also in sol.pdf, p. 2: E.5 52.240-90" in rows[1]["Notes"]
    assert rows[1]["Notes"].endswith("2 more parts of 52.240-90")
    assert reqs[2].startswith("All respondents must have") and "also in sol.pdf, p. 29" in rows[2]["Notes"]
    assert reqs[3].endswith("certified SDVOSB") and reqs[4].endswith("inverted domestic corporation")  # an addendum
    assert [r["No."] for r in rows] == ["1", "2", "3", "4", "5"]


def test_merge_quotes_with_the_same_start():
    a = _row("submission requirement", "Offers must acknowledge receipt of this amendment prior to the hour and "
             "date specified in the solicitation or as amended, by one of the following methods: ... FAILURE OF "
             "YOUR ACKNOWLEDGMENT ... MAY RESULT IN REJECTION OF YOUR OFFER.", place="p. 1", file="a3.pdf")
    b = _row("submission requirement", "Offers must acknowledge receipt of this amendment prior to the hour and "
             "date specified in the solicitation or as amended, by one of the following methods: (a) By "
             "completing Items 8 and 15", place="p. 1", file="a7.pdf")
    rows = criteria.merge([a, b])
    assert len(rows) == 1 and rows[0]["Notes"] == "also in a7.pdf, p. 1"


def test_title_only():
    assert criteria.title_only(_row("registration", "52.204-7 SYSTEM FOR AWARD MANAGEMENT—REGISTRATION NOV 2025"))
    assert criteria.title_only(_row("registration", "SYSTEM FOR AWARD MANAGEMENT—MAINTENANCE"))
    assert not criteria.title_only(_row("registration", "Offerors must be registered in SAM"))
    assert not criteria.title_only(_row("size standard", "SIZE STANDARD: ... $22 Million", threshold="22"))
    assert not criteria.title_only(_row("size standard", "naicsCode: 238290", how=criteria.HOW_CODE))


def test_prompt_rules():
    assert "table of contents" in criteria.SYSTEM and "from your own knowledge" in criteria.SYSTEM


def test_run_criteria_writes_dropped_rows(tmp_path):
    folder = tmp_path / "documents" / "devA"
    folder.mkdir(parents=True)
    (folder / "01_sol.txt").write_text(P1.text, encoding="utf-8")
    (folder / "notice.json").write_text(json.dumps({"noticeId": "devA"}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": [], "reserves": []}), encoding="utf-8")
    model = FakeModel([reply({"passage": "P1", "kind": "other", "requirement": "call 555-123-4567 for nothing"})])
    assert run_criteria.main(["--positions", "1"], docs_dir=str(tmp_path / "documents"), rounds={2: {"sets": str(sets)}},
                             model=model, results_dir=str(tmp_path / "results")) == 0
    txt = (tmp_path / "results" / "criteria-r2-dev01.txt").read_text(encoding="utf-8")
    assert "Dropped by code (1)" in txt and "P1 [other] quoted words not in the passage: call [phone] for nothing" in txt
    data = json.loads((tmp_path / "results" / "criteria-r2-dev01.json").read_text(encoding="utf-8"))
    assert data["report"]["dropped rows"][0]["why"] == "quoted words not in the passage"


# ---------------------------------------------------------------- zip19 (2026-12-17c)
def test_fallback_calls():
    before = {"HF DeepSeek-V4-Flash-0731:deepinfra": 19}
    after = {"HF DeepSeek-V4-Flash-0731:deepinfra": 20, "HF backup gpt-oss-120b:deepinfra": 5, "Groq x": 0}
    assert run_criteria.fallback_calls(before, after) == {"HF backup gpt-oss-120b:deepinfra": 5}
    assert run_criteria.fallback_calls(after, after) == {}


def test_non_breaking_hyphen_and_a_quote_in_another_passage():
    assert criteria.quoted_in("third\u2011party independence", "(third-party\nindependence).")
    assert criteria.quoted_in("serviceable", "service\u00adable")                                 # a soft hyphen
    a = Passage("P1", "sol.pdf", "p. 1", "", "Offerors must be registered in SAM. certified small business")
    b = Passage("P2", "amd.pdf", "p. 2", "", "A joint venture may be considered eligible as an SDVOSB if it is certified.")
    model = FakeModel([reply({"passage": "P1", "kind": "set-aside or socio-economic status",
                              "requirement": "A joint venture may be considered eligible as an SDVOSB"})])
    rows, report = criteria.extract([a, b], {}, model)
    assert report["moved"] == 1 and rows[0]["Source passage"] == "P2" and rows[0]["Place"] == "p. 2"


def test_merge_across_kinds_and_disclosures():
    h = "52.204-24 Representation Regarding Certain Telecommunications"
    rows = criteria.merge([
        _row("key personnel or staff qualification", "Offeror identifies the QEI-certified inspector(s) and provides "
             "current QEI certificates", place="p. 2"),
        _row("licence or certification", "Offeror identifies the QEI-certified inspector(s) and provides current QEI "
             "certificates", place="p. 30"),
        _row("representation or certificate to sign", "The Offeror represents that it will not provide covered "
             "telecommunications equipment", heading=h, place="paragraphs 142-154"),
        _row("submission requirement", "A description of all covered telecommunications equipment offered",
             heading=h, place="paragraphs 177-189"),
        _row("set-aside or socio-economic status", "only certified SDVOSBs listed in the SBA certification database "
             "are considered eligible", heading="C.8 VAAR 852.219-73 VA NOTICE", place="p. 23"),
        _row("set-aside or socio-economic status", "Any award resulting from this solicitation shall be made to a "
             "certified SDVOSB", heading="C.8 VAAR 852.219-73 VA NOTICE", place="p. 24"),
        _row("submission requirement", "Offeror shall submit a Capability Statement",
             heading="E.2 ADDENDUM to FAR 52.212-1 INSTRUCTIONS", place="p. 30")])
    assert len(rows) == 4
    assert rows[0]["Kind"] == "key personnel or staff qualification" and rows[0]["Notes"] == "also in sol.pdf, p. 30"
    assert rows[1]["Notes"].endswith("1 more part of 52.204-24")
    assert rows[2]["Notes"] == "also in sol.pdf, p. 24" and rows[3]["Requirement as written"].endswith("Statement")


# ---------------------------------------------------------------- zip20 (2026-12-17d)
def test_check_boxes_are_left_out_of_the_quote_check():
    text = "The Offeror represents that-\n(1)\u00a0It\u00a0☐☐\u00a0is,\u00a0☐☐\u00a0is not an inverted domestic corporation"
    assert criteria.quoted_in("The Offeror represents that- (1) It is, is not an inverted domestic corporation", text)
    assert criteria.quoted_in("(1) It □ will, □ will not provide", "(1) It will, will not provide")
    assert criteria.quoted_in("www.treasury.gov/resource-center/sanctions", "www.treasury.gov/resource-\ncenter/sanctions")
    assert not criteria.quoted_in("Contractor -next", "Contractor -\nNext")


def test_run_criteria_lists_moved_rows(tmp_path):
    folder = tmp_path / "documents" / "devA"
    folder.mkdir(parents=True)
    (folder / "01_sol.txt").write_text("Offerors must be registered in SAM and certified.", encoding="utf-8")
    (folder / "02_amd.txt").write_text("A joint venture may be considered eligible as an SDVOSB if it is certified.",
                                       encoding="utf-8")
    (folder / "notice.json").write_text(json.dumps({"noticeId": "devA"}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": [], "reserves": []}), encoding="utf-8")
    model = FakeModel([reply({"passage": "P1", "kind": "set-aside or socio-economic status",
                              "requirement": "A joint venture may be considered eligible as an SDVOSB"})])
    assert run_criteria.main(["--positions", "1"], docs_dir=str(tmp_path / "documents"), rounds={2: {"sets": str(sets)}},
                             model=model, results_dir=str(tmp_path / "results")) == 0
    txt = (tmp_path / "results" / "criteria-r2-dev01.txt").read_text(encoding="utf-8")
    assert "Moved by code (1)" in txt and "  - P1 -> P2: A joint venture" in txt


# ---------------------------------------------------------------- zip21 (2026-12-18a)
def test_mask_keeps_dfars_numbers():
    assert criteria.mask("252.204-7016 Covered Defense Telecommunications") == "252.204-7016 Covered Defense Telecommunications"
    assert criteria.mask("call 555.123.4567 or 555-123-4567 or (555) 123-4567") == "call [phone] or [phone] or [phone]"


def test_title_lines_dropped_but_set_aside_title_kept():
    model = FakeModel([reply(
        {"passage": "P1", "kind": "representation or certificate to sign",
         "requirement": "52.203-11 Certification and Disclosure Regarding Payments"},
        {"passage": "P1", "kind": "representation or certificate to sign",
         "requirement": "52.203-18 Prohibition on Contracting with Entities that Require Certain Agreements"},
        {"passage": "P1", "kind": "set-aside or socio-economic status",
         "requirement": "52.219-6 Notice of Total Small Business Set-Aside"},
        {"passage": "P1", "kind": "manufacturer authorisation",
         "requirement": "Authorized Distributor Letter from Original Equipment Manufacturer"})])
    p = Passage("P1", "sol.pdf", "p. 1", "", "52.203-11 Certification and Disclosure Regarding Payments\n"
                "52.203-18 Prohibition on Contracting with Entities that Require Certain Agreements\n"
                "52.219-6 Notice of Total Small Business Set-Aside\nAuthorized Distributor Letter from Original "
                "Equipment Manufacturer")
    rows, report = criteria.extract([p], {}, model)
    assert [r["Kind"] for r in rows] == ["set-aside or socio-economic status", "manufacturer authorisation"]
    assert report["dropped"] == {"only names a clause": 2}


def test_offer_list_items_are_one_row_and_provisions_keep_the_representation():
    h = "52.204-24 Representation Regarding Certain Telecommunications"
    rows = criteria.merge([
        _row("submission requirement", "Submit signed and dated offers", place="p. 72"),
        _row("submission requirement", "The solicitation number", place="p. 72"),
        _row("submission requirement", "The Offeror's Unique Entity Identifier (UEI)", place="p. 72"),
        _row("submission requirement", "The proposal shall include a signed copy of the SF 1449", place="p. 74"),
        _row("submission requirement", "This full clause should be returned with the offeror's bid", heading=h),
        _row("representation or certificate to sign", "the certification in paragraph (d) must be completed", heading=h)])
    assert len(rows) == 3
    assert rows[0]["Notes"].endswith("2 more items of the same list of what an offer must show")
    assert rows[2]["Kind"] == "representation or certificate to sign" and rows[2]["Notes"].endswith("1 more part of 52.204-24")


def test_form_label_value_and_unit_evidence():
    text = ("SIZE STANDARD:  Charleston SC 29403                X  SERVICE-DISABLED VETERAN-OWNED\n"
            "     SMALL BUSINESS           8(A)                      $19 Million\n11. DELIVERY FOR FOB")
    p = Passage("P3", "sf1449.pdf", "p. 1", "STANDARD FORM 1449", text)
    row, why = criteria.to_row({"kind": "size standard", "requirement": "SIZE STANDARD: $19 Million",
                                "threshold": "19", "unit": "dollars", "scale": "million"}, p)
    assert why is None and row["Requirement as written"] == "SIZE STANDARD: ... $19 Million" and row["Unit"] == "dollars"
    assert criteria.form_label_value("SIZE STANDARD: $19 Million", "SIZE STANDARD: " + "x" * 600 + " $19 Million") is False
    q = Passage("P4", "d.txt", "description", "", "The NAICS CODE is 336611 and the Small Business Size Standard is 1250.")
    row, _ = criteria.to_row({"kind": "size standard", "requirement": "the Small Business Size Standard is 1250",
                              "threshold": "1250", "unit": "employees"}, q)
    assert row["Threshold"] == "1250" and row["Unit"] == "" and "unit 'employees' is not in the quoted words" in row["Notes"]


# ---------------------------------------------------------------- zip22 (2026-12-18b)
def test_zip22_quote_checks_and_provisions():
    assert criteria.quoted_in("PRIMES SHALL SUBMIT THEIR PROPOSED SUB-CONTRACTORS UEI",
                              "PRIMES SHALL SUBMIT THEIR PROPOSED SUB-\nCONTRACTORS UEI TO VERIFY")
    form = ("NAICS: 238220     X SERVICE-DISABLED\nSIZE STANDARD:  San Antonio, TX 78240        8(A)    $19 Million\n")
    assert criteria.quoted_in_form("NAICS: 238220 ... SIZE STANDARD: $19 Million", form)
    assert not criteria.quoted_in_form("NAICS: 238220 ... SIZE STANDARD: $20 Million", form)
    p = Passage("P4", "sf1449.pdf", "p. 1", "STANDARD FORM 1449", form)
    row, why = criteria.to_row({"kind": "size standard", "requirement": "NAICS: 238220 ... SIZE STANDARD: $19 Million",
                                "threshold": "19", "unit": "dollars", "scale": "million"}, p)
    assert why is None and row["Threshold"] == "19"
    assert criteria._heading_clause("SECTION E > E.3 52.212-1 INSTRUCTIONS TO OFFERORS—COMMERCIAL") is None
    assert criteria._heading_clause("SECTION E > E.7 52.240-90 SECURITY PROHIBITIONS AND EXCLUSIONS") == "52.240-90"


# ---------------------------------------------------------------- zip23 (2026-12-18c)
def test_zip23_ligatures_maximum_scale_warning_and_repeated_merging():
    assert criteria.quoted_in("A current affirmation of continuous compliance", "A current afﬁrmation of continuous\ncompliance")
    p = Passage("P1", "sol.pdf", "p. 57", "", "Offerors shall submit up to three (3) recent past performance references.")
    row, _ = criteria.to_row({"kind": "past performance", "requirement": "Offerors shall submit up to three (3) recent "
                              "past performance references.", "threshold": "3", "unit": "number"}, p)
    assert row["Threshold"] == "" and "3 is a maximum in the quoted words" in row["Notes"]
    a = _row("size standard", "SIZE STANDARD: ... USD 16,500,000.00", threshold="16500000")
    a["Unit"] = "dollars"
    b = _row("size standard", "The small business size standard is $16.5 million.", threshold="16.5", place="p. 14")
    b["Unit"], b["Scale"] = "dollars", "million"
    assert criteria.same(a, b) == "threshold"
    assert criteria._WARNING.match(criteria._norm("Failure of the Offeror to furnish a certification may render the "
                                                  "Offeror nonresponsible."))
    assert not criteria._WARNING.match(criteria._norm("Offerors that do not attend will not be eligible"))
    rows = criteria.merge([
        _row("representation or certificate to sign", "PROC-FRM-011, Conflict of Interest Certificate and Assessment (K-3)"),
        _row("submission requirement", "Exhibit 7020 A (J-5) is required with the proposal form set"),
        _row("submission requirement", "The Offeror shall complete the following forms: PROC-FRM-011, Conflict of Interest "
             "Certificate and Assessment (K-3) and Exhibit 7020 A (J-5) is required with the proposal form set", place="p. 3")])
    assert len(rows) == 1 and rows[0]["Requirement as written"].startswith("The Offeror shall complete the following")


def test_provision_parts_must_be_near():
    h = "5652.204-9006 Additional Protection of covered Defense information"
    a = _row("representation or certificate to sign", "The Offeror represents that it will not provide covered defense "
             "telecommunications equipment", heading=h)
    b = _row("representation or certificate to sign", "The offeror represents that it is not a women-owned business",
             heading=h)
    a["Source passage"], b["Source passage"] = "P40", "P52"
    assert criteria.same(a, b) is None
    b["Source passage"] = "P42"
    assert criteria.same(a, b) == "provision"


def test_form_label_split_over_lines():
    form = ("SMALL      NORTH AMERICAN\nFA8571 OFFICE                BUSINESS (WOSB)   INDUSTRY\n375 STREET     CLASSIFICATION\n"
            "CITY, GA 31098          STANDARD (NAICS):\nUNITED STATES          811310\nHUBZONE SMALL   SIZE STANDARD:\n"
            "X  SERVICE-DISABLED     USD 12,500,000.00\n")
    assert criteria.quoted_in_form("NORTH AMERICAN INDUSTRY CLASSIFICATION STANDARD (NAICS): 811310 ... SIZE STANDARD: "
                                   "USD 12,500,000.00", form)
    assert not criteria.quoted_in_form("NORTH AMERICAN INDUSTRY CLASSIFICATION STANDARD (NAICS): 811311 ... SIZE STANDARD: "
                                       "USD 12,500,000.00", form)


# ---------------------------------------------------------------- zip24 (2026-12-18d)
def test_zip24_columns_language_and_period():
    table = ("2. May a small business         HR/OE will need companies that     The solicitation and requirement\n"
             "quote a commercial               own the tool and can perform any   documents remain unchanged.\n"
             "compensation tool?               needed customizations.\n")
    p = Passage("P1", "qa.pdf", "p. 1", "", table)
    row, why = criteria.to_row({"kind": "other", "requirement": "HR/OE will need companies that own the tool and can "
                                "perform any needed customizations."}, p)
    assert why is None
    q = Passage("P2", "sol.pdf", "p. 54", "", "past performance for contracts completed within the last five (5) years "
                "that are similar in size")
    row, _ = criteria.to_row({"kind": "past performance", "requirement": "past performance for contracts completed within "
                              "the last five (5) years", "threshold": "5", "unit": "years",
                              "notes": "\u4ec5\u5f53\u63d0\u8bae\u5206\u5305\u5546\u65f6\u9002\u7528"}, q)
    assert row["Threshold"] == "" and row["Unit"] == ""
    assert row["Notes"].startswith("the model's note was not in English") and "is the period" in row["Notes"]
    r = Passage("P3", "sol.pdf", "p. 3", "", "Staff who have a minimum of 5 years of experience with the tool")
    row, _ = criteria.to_row({"kind": "key personnel or staff qualification", "requirement": "Staff who have a minimum of "
                              "5 years of experience with the tool", "threshold": "5", "unit": "years"}, r)
    assert row["Threshold"] == "5" and row["Unit"] == "years"


def test_zip25_clause_lists_previous_passage_and_box_28():
    clause_list = ("Number           Title                                   Date\n"
                   " 52.204-7       System for Award Management—    2026-02\n"
                   "                    Registration. (Deviation 2026-\n"
                   "               O0038)\n")
    p = Passage("P1", "sol.pdf", "p. 21", "SECTION L", clause_list, quotable=clause_list.replace("O0038)", ""))
    for quote in ("52.204-7 System for Award Management—Registration. (Deviation 2026-O0038)",
                  "52.204-7 System for Award Management- Registration."):
        row, why = criteria.to_row({"kind": "registration", "requirement": quote}, p)
        assert why is None, quote
    prv = Passage("P7", "rfp.pdf", "p. 30", "", "The EMR must be less than one (1.0), and the Subcontractor must have a three-")
    cur = Passage("P8", "rfp.pdf", "p. 30", "", "year OSHA safety record equal to or less than 85% of the BLS rate.")
    row, why = criteria.to_row({"kind": "other", "requirement": "the Subcontractor must have a three-year OSHA safety "
                                "record equal to or less than 85%"}, cur, None, prv)
    assert why is None and row["Place"] == "p. 30"
    sign = {"kind": "submission requirement", "requirement": "CONTRACTOR IS REQUIRED TO SIGN THIS DOCUMENT AND RETURN "
            "COPIES TO ISSUING OFFICE."}
    blank = Passage("P2", "sol.pdf", "p. 1", "STANDARD FORM 1449", "    28. CONTRACTOR IS REQUIRED TO SIGN THIS DOCUMENT "
                    "AND RETURN               29. AWARD\n      COPIES TO ISSUING OFFICE.")
    assert criteria.to_row(sign, blank) == (None, "SF 1449 block 28 is not marked")
    marked = Passage("P3", "sol.pdf", "p. 1", "STANDARD FORM 1449", " X   28. CONTRACTOR IS REQUIRED TO SIGN THIS DOCUMENT "
                     "AND RETURN COPIES TO ISSUING OFFICE.")
    assert criteria.to_row({**sign, "requirement": "CONTRACTOR IS REQUIRED TO SIGN THIS DOCUMENT AND RETURN COPIES"},
                           marked)[1] is None


def test_zip25_representation_numbers_programs_size_and_notes():
    p = Passage("P1", "sol.pdf", "p. 35", "52.209-12 Certification", "If the Offeror is proposing a total contract price "
                "that will exceed $7 million (including options), the Offeror shall certify that")
    row, _ = criteria.to_row({"kind": "representation or certificate to sign", "requirement": "If the Offeror is proposing "
                              "a total contract price that will exceed $7 million", "threshold": "7", "unit": "dollars",
                              "scale": "million"}, p)
    assert row["Threshold"] == "" and "7 million says when the representation applies" in row["Notes"]
    code = criteria.code_rows({"set_aside_code": "SDVOSBC", "set_aside_text": "Service-Disabled Veteran-Owned Small "
                               "Business (SDVOSB) Set-Aside (FAR 19.14)", "naics": ["238290"]})
    def model(kind, req, file="sol.pdf", place="p. 2", heading="", thr="", pid="P5"):
        return {"Kind": kind, "Requirement as written": req, "File": file, "Place": place, "Heading": heading,
                "Threshold": thr, "Unit": "dollars" if thr else "", "Scale": "million" if thr else "", "Period": "",
                "Mandatory": "Yes", "Documents asked": "", "Notes": "", "How decided": criteria.HOW_MODEL,
                "Source passage": pid}
    rows = criteria.merge(code + [
        model("set-aside or socio-economic status", "This RFQ is set aside for Service-Disabled Veteran Owned Small "
              "Business (SDVOSB)."),
        model("set-aside or socio-economic status", "52.219-6 Notice of Total Small Business Set-Aside", pid="P9"),
        model("size standard", "must qualify as a small business concern under the size standard corresponding to "
              "the NAICS code", pid="P20"),
        model("size standard", "SIZE STANDARD: ... $22 Million", place="p. 1", thr="22", pid="P1"),
        model("representation or certificate to sign", "Offeror must complete, sign, and return VAAR Clause 852.219-75 "
              "VA NOTICE OF LIMITATIONS ON SUBCONTRACTING", file="instr.pdf", pid="P3"),
        model("representation or certificate to sign", "The formal certification must be completed, signed and returned",
              heading="SECTION C > C.9 VAAR 852.219-75 VA NOTICE OF LIMITATIONS ON", pid="P60")])
    texts = [r["Requirement as written"] for r in rows]
    assert texts[0].startswith("typeOfSetAside: SDVOSBC") and "also in sol.pdf, p. 2" in rows[0]["Notes"]
    assert "52.219-6 Notice of Total Small Business Set-Aside" in texts          # a different set-aside: kept apart
    assert "SIZE STANDARD: ... $22 Million" in texts and not any(t.startswith("must qualify") for t in texts)
    assert sum("852.219-75" in t for t in texts) == 1 and "The formal certification" not in " ".join(texts)
    assert criteria._join_notes("a; b", "b; c") == "a; b; c"
    assert criteria._short("52.204-7 SYSTEM FOR AWARD MANAGEMENT—REGISTRATION   NOV 2025\n            ", 60) == \
        "52.204-7 SYSTEM FOR AWARD MANAGEMENT—REGISTRATION NOV 2025"
    assert criteria._short("Small Business Subcontracting Plan, in accordance with FAR Clause 52.219-9, Small", 70) == \
        "Small Business Subcontracting Plan, in accordance with FAR Clause ..."
    assert criteria.program({"Requirement as written": "SET ASIDE: 100% FOR: X SMALL BUSINESS WOMEN-OWNED SMALL"}) is None


def test_zip25_passage_ids_in_notes_become_places():
    a = Passage("P1", "sol.pdf", "p. 30", "", "The Offeror shall provide, in the proposal, the CMMC unique identifiers.")
    b = Passage("P2", "sol.pdf", "p. 31", "", "The required level is CMMC Level 2 (Self).")
    model = FakeModel([reply({"passage": "P1", "kind": "submission requirement", "requirement": "The Offeror shall "
                              "provide, in the proposal, the CMMC unique identifiers.", "notes": "the level is in P2"})])
    rows, _ = criteria.extract([a, b], {}, model)
    assert rows[-1]["Notes"] == "the level is in p. 31"


def test_zip26_moved_quote_in_a_clause_list_and_provision_notes():
    named = Passage("P38", "sol.pdf", "p. 19", "", "252.204-7017 Prohibition on the Acquisition of Covered Defense. Registration is required.")
    clause_list = Passage("P39", "sol.pdf", "p. 20", "", " 52.204-7       System for Award Management—    2026-02\n"
                          "                    Registration. (Deviation 2026-\n               O0038)\n")
    model = FakeModel([reply({"passage": "P38", "kind": "registration",
                              "requirement": "52.204-7 System for Award Management- Registration."})])
    between = Passage("P39b", "sol.pdf", "p. 19", "", "252.225-7055 Representation Regarding Business Operations")
    rows, report = criteria.extract([named, between, clause_list], {}, model)
    assert rows[-1]["Source passage"] == "P39" and report["moved"] == 1
    def rep(kind, req, notes, pid):
        return {"Kind": kind, "Requirement as written": req, "File": "sol.pdf", "Place": "p. 39",
                "Heading": "SECTION K > 52.212-3 Offeror Representations and Certifications", "Threshold": "",
                "Unit": "", "Scale": "", "Period": "", "Mandatory": "Yes", "Documents asked": "", "Notes": notes,
                "How decided": criteria.HOW_MODEL, "Source passage": pid}
    rows = criteria.merge([rep("submission requirement", "the offeror shall complete and submit, with its offer, OMB "
                               "Standard Form LLL", "Applies only if there were lobbying contacts.", "P40"),
                           rep("representation or certificate to sign", "The Offeror certifies that each end product "
                               "is a domestic end product.", "Applies only if 52.225-1 is included.", "P41")])
    assert len(rows) == 1 and "lobbying" not in rows[0]["Notes"] and "52.225-1" in rows[0]["Notes"]
