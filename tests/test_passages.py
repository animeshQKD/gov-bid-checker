"""passages.py and passages_report.py, offline, on invented text."""
import json

import extract
import passages
import passages_report
from test_extract import make_notice


def test_headings():
    h = passages.heading_of
    assert h("SECTION L - INSTRUCTIONS, CONDITIONS, AND NOTICES") == (1, "SECTION L - INSTRUCTIONS, CONDITIONS, AND NOTICES")
    assert h("Section C – Description/Specifications") == (1, "SECTION C - Description/Specifications")
    assert h("PART IV") == (1, "PART IV")
    assert h("52.212-1 INSTRUCTIONS TO OFFERORS—COMMERCIAL PRODUCTS (SEP 2023)")[0] == 2
    assert h("☒ 852.219-73 VA NOTICE OF TOTAL SET-ASIDE")[1] == "852.219-73 VA NOTICE OF TOTAL SET-ASIDE"
    assert h("252.204-7012 Safeguarding Covered Defense Information")[0] == 2
    assert h("C.1 SCOPE") == (3, "C.1 SCOPE")
    assert h("4.1.2 Provide two (2) licensed veterinarians")[0] == 4
    assert h("1 ENVIRONMENTAL, SAFETY, AND HEALTH") == (2, "1 ENVIRONMENTAL, SAFETY, AND HEALTH")
    for text in ("52.224-1 PRIVACY ACT NOTIFICATION                      APR 1984",     # a list of clauses
                 "52.222-35 Equal Opportunity for Veterans.      2026-02",
                 "52.209-12 Certification Regarding Tax Matters (Oct 2025)..........................",
                 "C.5 VAAR 852.228-71 INDEMNIFICATION AND INSURANCE (MAR 2018) ............ 35",  # contents
                 "24 Jan 2027", "1 Justin Example", "2 In these circumstances and where otherwise",
                 "1.2 The contractor shall provide all labor.", "Section c of the PWS applies", "",
                 "(ii) The solicitation number is 123"):                                  # no (i) before
        assert h(text) is None, text


def test_synopsis_paragraphs_only_in_order():
    ft = extract.FileText("syn.txt", "txt", blocks=[extract.Block("lines 1-6", "\n".join([
        "(i) This is a combined synopsis/solicitation for commercial services.",
        "(ii) The solicitation number is W912-27-Q-0001.",
        "(iv) out of order, not a heading",
        "(iii) The provisions are those in effect through FAC 2026-01.",
        "(i) a clause's own (i)"]))])
    ps = passages.file_passages(ft)
    assert [p.heading for p in ps] == ["(i)", "(ii)", "(iii)"]
    assert "(iv) out of order" in ps[1].text and "(i) a clause's own (i)" in ps[2].text


def test_passages_keep_text_heading_and_place():
    body = ["SECTION L - INSTRUCTIONS"] + ["L.1 QUOTE PREPARATION"] + [f"Line {i:03d} " + "x" * 90 for i in range(20)]
    ft = extract.FileText("sol.pdf", "pdf", blocks=[extract.Block("p. 3", "\n".join(body[:12])),
                                                     extract.Block("p. 4", "\n".join(body[12:]))])
    ps = passages.file_passages(ft, start=5)
    assert [p.id for p in ps] == ["P5", "P6", "P7"]
    assert ps[0].heading == "SECTION L - INSTRUCTIONS" and ps[0].text == "SECTION L - INSTRUCTIONS"
    assert ps[1].heading == ps[2].heading == "SECTION L - INSTRUCTIONS > L.1 QUOTE PREPARATION"
    assert ps[1].where == "pp. 3-4" and ps[2].where == "p. 4"
    assert all(len(p.text) <= passages.MAX_CHARS for p in ps)
    assert "\n".join(p.text for p in ps) == "\n".join(body)                 # nothing changed or lost


def test_notice_passages_and_report(tmp_path):
    docs = tmp_path / "documents"
    make_notice(str(docs / "devA"))
    ps = passages.notice_passages(str(docs / "devA"))
    assert [p.id for p in ps] == [f"P{i}" for i in range(1, len(ps) + 1)]
    assert ps[0].file == "description.json" and not any(p.file == "04_Old.doc" for p in ps)
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": ["heldB"], "reserves": []}), encoding="utf-8")
    out = tmp_path / "r.txt"
    assert passages_report.main(["--out", str(out)], docs_dir=str(docs), rounds={2: {"sets": str(sets)}}) == 0
    text = out.read_text(encoding="utf-8")
    assert f"1. devA: {len(ps)} passages" in text and "heldB" not in text


# ---------------------------------------------------------------- zip18 (2026-12-17)
def test_headings_added_in_zip18():
    h = passages.heading_of
    assert h("3. Scope of Services") == (2, "3 Scope of Services")
    assert h("8A. Semi-Annual Third-Party Inspections") == (2, "8A Semi-Annual Third-Party Inspections")
    assert h("3 Scope of Services") is None                                  # title case needs the point
    assert h("1. Conduct inspections in accordance with ASME A17.1.") is None
    assert h("E.5 52.240-90 SECURITY PROHIBITIONS AND EXCLUSIONS") == (3, "E.5 52.240-90 SECURITY PROHIBITIONS AND EXCLUSIONS")
    assert h("FAR 52.204-24 Representation Regarding Certain Telecommunications (Nov 2021)")[1].startswith("52.204-24 ")
    assert h("FAR 52.224-1     PRIVACY ACT NOTIFICATION (APR 1984)") is None         # a list line
    assert h("E.4 52.204-7 SYSTEM FOR AWARD MANAGEMENT      NOV 2025") is None
    assert h("11. THIS ITEM ONLY APPLIES TO AMENDMENTS OF SOLICITATIONS", form=True) is None
    assert h("11. THIS ITEM ONLY APPLIES TO AMENDMENTS OF SOLICITATIONS")[0] == 2      # not on a form page
    assert h("1 REQUISITION NO.                 PAGE 1 OF      35") is None              # form layout
    assert h("2 PROJECT MANAGER: |  | Example Name") is None                              # a table row
    long_first = "This is a combined synopsis/solicitation for commercial services " + "x" * 300
    assert h(long_first) == (2, "(i)")
    assert h("(iv) Set Aside : This is set aside for small businesses. " + "y" * 300, synopsis_next="iv") == (2, "(iv) Set Aside")


def test_form_pages_lists_contents_and_furniture():
    pages = {
        "p. 1": ["AMENDMENT OF SOLICITATION/MODIFICATION OF CONTRACT", "11. THIS ITEM ONLY APPLIES TO AMENDMENTS OF SOLICITATIONS",
                 "Offers must acknowledge receipt of this amendment.", "Notice Page", "STANDARD FORM 30 (REV. 11/2016)"],
        "p. 2": ["Notice Page", "3. Scope of Services", "The Contractor shall inspect five elevators.",
                 "C.6 52.240-91 SECURITY PROHIBITIONS AND EXCLUSIONS (NOV 2025)", "(DEVIATION) .......... 11",
                 "1. Justin Example", "2. Jane Example", "Page 2 of 3"],
        "p. 3": ["Notice Page", "8. Requirements and Tasks", "The Contractor shall not hold the maintenance contract.",
                 "Page 3 of 3"]}
    ft = extract.FileText("amd.pdf", "pdf", blocks=[extract.Block(w, "\n".join(ls)) for w, ls in pages.items()])
    ps = passages.file_passages(ft)
    assert [(p.where, p.heading) for p in ps] == [
        ("p. 1", "STANDARD FORM 30"), ("p. 2", ""), ("pp. 2-3", "3 Scope of Services"), ("p. 3", "8 Requirements and Tasks")]
    assert "1. Justin Example" in ps[2].text and "C.6 52.240-91" in ps[2].text          # a list, a contents entry
    assert "Notice Page" in ps[2].text and "Notice Page" not in ps[2].quotable            # on 3 pages: furniture
    assert "Page 3 of 3" not in ps[3].quotable and ps[2].quotable.endswith("2. Jane Example")
    assert "\n".join(p.text for p in ps) == "\n".join(l for ls in pages.values() for l in ls)   # nothing lost


def test_join_where():
    j = passages._join_where
    assert j("p. 3", "p. 4") == "pp. 3-4"
    assert j("paragraphs 130-141", "paragraphs 142-147") == "paragraphs 130-147"
    assert j("paragraph 1", "paragraphs 2-26") == "paragraphs 1-26"
    assert j("description", "p. 1") == "description to p. 1"


def test_headings_added_2026_12_18():
    h = passages.heading_of
    assert h("C.18 52.219-27 NOTICE OF SET-ASIDE FOR, OR SOLE-SOURCE AWARD TO,")[0] == 3
    assert h("1.4.10 Identification    Return within 14 days of      Original(s)") is None
    assert h("4.3 Contractor Security Clearance")[0] == 3


def test_numbered_sentences_and_lead_labels():
    h = passages.heading_of
    assert h("1.3 The on-site representative is responsible for ensuring that catered food items conform") is None
    assert h("5.6 Task 6, EXEVAL Ambulance Support Services: Provide 2 Level III Ambulances with") == (
        3, "5.6 Task 6, EXEVAL Ambulance Support Services")
    assert h("1.2.2.1 New Parts. When new parts are required to accomplish a repair, the Contractor")[1] == "1.2.2.1 New Parts"


def test_form_page_needs_printed_marks():
    prose = {"p. 33": ["(c) The prohibition does not contravene requirements applicable to STANDARD FORM 312, Classified",
                       "1. Information Nondisclosure Agreement", "text"]}
    ft = extract.FileText("sol.pdf", "pdf", blocks=[extract.Block(w, "\n".join(ls)) for w, ls in prose.items()])
    assert all(p.heading != "STANDARD FORM 312" for p in passages.file_passages(ft))


def test_clause_headings_end_and_dated_titles():
    pages = {"p. 4": ["52.222-52 Exemption from Application of the Service Contract Labor Standards",
                      "(a) The offeror shall certify.", "(End of provision)",
                      "Quoter confirmation: the price includes all labor.",
                      "52.225-2 Buy American Certificate                                  OCT 2022",
                      "(a)      (1) The Offeror certifies that each end product is domestic.",
                      "52.219-6        Notice of Total Small Business       2026-02",
                      "                 Set-Aside. (Deviation 2026-",
                      "52.204-7       System for Award Management     2026-02",
                      "(a) Definitions."]}
    ft = extract.FileText("sol.pdf", "pdf", blocks=[extract.Block(w, "\n".join(ls)) for w, ls in pages.items()])
    ps = passages.file_passages(ft)
    def under(start):
        return next(p.heading for p in ps if any(l.startswith(start) for l in p.text.split("\n")))
    assert under("52.222-52 Exemption") == "52.222-52 Exemption from Application of the Service Contract Labor Standards"
    assert under("Quoter confirmation") == ""                       # the clause ended with "(End of provision)"
    assert under("52.225-2 Buy America") == "52.225-2 Buy American Certificate"       # its text follows: a heading
    assert under("52.219-6        Noti") == "52.225-2 Buy American Certificate"       # another clause next: a list line
    assert under("52.204-7       Syste") == "52.204-7 System for Award Management"
    assert passages._dated_clause("52.204-7  System for Award Management   2026-02", ["(a) Definitions."]) == (
        2, "52.204-7 System for Award Management")
    assert passages._dated_clause("852.239-75   INFORMATION TECHNOLOGY    FEB 2023",
                                  ["E.2 52.209-7 INFORMATION REGARDING RESPONSIBILITY MATTERS", "(a) Definitions."]) is None


def test_a_clause_never_sits_inside_a_clause():
    lines = ["SECTION E - SOLICITATION PROVISIONS", "52.204-7 System for Award Management", "(a) text",
             "E.2 52.209-7 INFORMATION REGARDING RESPONSIBILITY MATTERS", "(a) more text"]
    ft = extract.FileText("sol.pdf", "pdf", blocks=[extract.Block("p. 1", "\n".join(lines))])
    last = passages.file_passages(ft)[-1]
    assert last.heading == "SECTION E - SOLICITATION PROVISIONS > E.2 52.209-7 INFORMATION REGARDING RESPONSIBILITY MATTERS"
