"""
answers.py - the criterion form (DECISIONS.md, D13): the columns of one eligibility criterion, used by the
model's proposals (criteria.py), by code's own rows, and later by the held-out answers (D7).

The form (2026-12-17), and since 2026-12-26 (Phase 6) the held-out answers' template, check and freezing, adapted
from project 5's answers.py:

    python answers.py --template documents\answers_held_out.xlsx   a new, empty form (refuses to overwrite)
    python answers.py --check documents\answers_held_out.xlsx      every row complete and in the form?
    python answers.py --freeze documents\answers_held_out.xlsx     record its date and SHA-256 for good

Counts are printed by held-out position (H01 ... H20) and problems by sheet row only: never a notice ID or a row's
text (working rule 12).
"""
KINDS = [
    "set-aside or socio-economic status",      # the notice's set-aside; SDVOSB verification; 8(a), HUBZone, WOSB
    "size standard",                           # NAICS code and size standard (receipts or employees)
    "registration",                            # SAM.gov, a state business registration
    "licence or certification",                # state or professional licence, FAA Part 145, ISO, CMMC
    "manufacturer authorisation",              # authorised dealer, reseller, distributor or repair centre
    "past performance",                        # references: how many, how recent, how similar, how large
    "experience of the firm",                  # years in business or doing this work
    "key personnel or staff qualification",    # named roles with years of experience, licences, clearances
    "security clearance",                      # facility or personnel clearance; background checks before work
    "location or facility",                    # an office, facility or equipment in a place
    "insurance or bonding",                    # only when proof is asked for with the quote
    "representation or certificate to sign",   # 52.212-3, 52.209-5, VAAR 852.219-75 and the like
    "submission requirement",                  # a form that makes a quote non-responsive if missing
    "other",
]
UNITS = ["dollars", "employees", "years", "months", "number", "percent", "miles"]
COLUMNS = [
    # (title, required, width, help)
    ("Notice ID", True, 34, "the SAM.gov notice ID (32 hex characters)"),
    ("No.", True, 5, "1, 2, 3 ... within the notice"),
    ("Kind", True, 30, "one of the list"),
    ("Requirement as written", True, 70, "the words of the solicitation, copied exactly (shortened with ...)"),
    ("File", True, 30, "the file it is in, by its saved name, or notice.json for the notice's own record"),
    ("Place", True, 12, "page ('p. 3'), paragraphs, sheet and rows, or the record's field"),
    ("Heading", False, 40, "the section, clause or paragraph it is under"),
    ("Threshold", False, 12, "the number only (22.0 for '$22.0 million', 3 for 'three (3) references')"),
    ("Unit", False, 10, "dollars, employees, years, months, number, percent, miles"),
    ("Scale", False, 10, "million or thousand when the number is written so ('$22.0 million'), else empty"),
    ("Period", False, 22, "e.g. 'within the past 5 years', 'at the time of quote submission'"),
    ("Mandatory", True, 10, "Yes or No"),
    ("Documents asked", False, 40, "what must be submitted to show it"),
    ("Notes", False, 40, "anything else: a conflict between documents, an unclear point"),
]
CHOICES = {"Kind": KINDS, "Unit": UNITS, "Scale": ["million", "thousand", "billion"], "Mandatory": ["Yes", "No"]}


# ------------------------------------------------------------------------------------------------------------------
# The held-out answers (Phase 6; D7): a form for the drafting agent, its check, and its freezing. Adapted from
# project 5's answers.py (2026-12-07). The file lives only in documents\ (never committed, never published), and is
# drafted by a fresh agent, reviewed by a second, spot-checked blind by a third, checked by Animesh, then frozen.
# Every command prints counts by held-out POSITION (H01 ... H20) and problems by sheet row, never a notice ID or the
# text of a row (working rule 12).

import datetime  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402

FILES_VERSION = "2026-12-26a"
SHEET = "Criteria"
HELD_OUT_ROUNDS = (2, 3)            # round 2's 10 and round 3's 10 (D7); round 1's held out are never used
NOTICE_ID = re.compile(r"^[0-9a-f]{32}$")
README = [
    "The right answers for the 20 held-out notices (DECISIONS.md, D7 and D13). One row per eligibility criterion.",
    "",
    "Read every file in the notice's folder documents\\<Notice ID>\\: description.json (the notice's description, when",
    "saved), the attachments 01_..., 02_..., and notice.json (the notice's own SAM.gov record). The sheet Notices lists",
    "the 20 notices with their positions.",
    "",
    "A criterion is a condition a firm must meet, or a representation it must make, to be eligible for award, or a",
    "form whose absence makes a quote non-responsive. Kinds (the list on the sheet Lists):",
    "  set-aside or socio-economic status: the set-aside and any status it needs (SDVOSB verification, 8(a), HUBZone,",
    "    WOSB). From notice.json: one row 'typeOfSetAside: <code> (<typeOfSetAsideDescription>)', File notice.json,",
    "    Place typeOfSetAside, only when the code is not empty and not NONE (no row is made from an absence);",
    "  size standard: from notice.json, one row 'naicsCode: <code>', File notice.json, Place naicsCode; and any size",
    "    standard the documents state (receipts or employees) as its own row;",
    "  registration (SAM.gov, a state registration); licence or certification (a state or professional licence, ISO,",
    "  CMMC, FAA Part 145); manufacturer authorisation; past performance (references: how many, how recent, how",
    "  similar, how large); experience of the firm (years in business or doing this work); key personnel or staff",
    "  qualification (named roles with years of experience, licences, clearances: these ARE criteria here); security",
    "  clearance; location or facility; insurance or bonding (only when proof is asked for with the quote);",
    "  representation or certificate to sign (52.212-3, 52.209-5, VAAR 852.219-75 and the like: one row per",
    "  provision; its statements and the disclosures it asks for are that one row); submission requirement (a form or",
    "  item whose absence makes a quote non-responsive: the SF 1449 signed, amendments acknowledged, the price",
    "  schedule); other.",
    "Not criteria: duties after the award (performance, reports, invoices, wage rates, insurance kept during the",
    "contract), payment, the delivery schedule, the scope of work, how quotes are ranked (except a minimum to be",
    "acceptable), formatting and submission logistics, conditions on the Government.",
    "",
    "Requirement as written: the solicitation's words, copied exactly (shortened with ... if long). File: the saved",
    "name of the file it is in (as in the folder), or notice.json. Place: the page ('p. 3'), paragraphs, sheet and",
    "rows, or the record's field. A condition stated in two places is one row, with the other place in Notes; two",
    "places that disagree are one row, with the disagreement in Notes; an amendment's change prevails and is noted.",
    "Threshold: the number only (3 for 'three (3) references', 22.0 for '$22.0 million'), with Unit (and Scale when",
    "written 'million' or 'thousand'). Period: as written ('within the past 3 years'). Mandatory: No only when the",
    "solicitation says the condition is optional or only rated (it does not make a quote ineligible).",
    "Columns marked * must be filled. A notice with no criterion at all gets one row of Kind 'other' saying so.",
    "Once reviewed, spot-checked and checked by Animesh, the file is frozen (python answers.py --freeze ...) and must",
    "not change again.",
]


def held_out_ids(rounds=None):
    """The held-out notice IDs in their fixed order (round 2's, then round 3's), with recorded replacements."""
    import pool
    rounds = rounds or pool.ROUNDS
    out = []
    for n in HELD_OUT_ROUNDS:
        sets = rounds[n]["sets"]
        if not os.path.isfile(sets):
            raise FileNotFoundError(f"no {sets}: run this in the project folder")
        out += pool.effective_sets(sets)["held_out"]
    return out


def position(ids, nid):
    """'H01' ... 'H20' for a held-out notice ID (never printed itself)."""
    return f"H{ids.index(nid) + 1:02d}"


def make_template(path, ids, docs="documents"):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    if os.path.exists(path):
        raise FileExistsError(f"{path} exists: not overwritten")
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    for i, line in enumerate(README, 1):
        ws.cell(i, 1, line)
    ws.column_dimensions["A"].width = 118
    c = wb.create_sheet(SHEET)
    for j, (title, required, width, hint) in enumerate(COLUMNS, 1):
        c.cell(1, j, title + (" *" if required else "")).font = Font(bold=True)
        c.cell(2, j, hint).alignment = Alignment(wrap_text=True, vertical="top")
        c.column_dimensions[get_column_letter(j)].width = width
    c.freeze_panes = "A3"
    lists = wb.create_sheet("Lists")
    for j, (name, values) in enumerate(CHOICES.items(), 1):
        lists.cell(1, j, name).font = Font(bold=True)
        for i, v in enumerate(values, 2):
            lists.cell(i, j, v)
    for j, (title, *_r) in enumerate(COLUMNS, 1):
        if title in CHOICES:
            col = get_column_letter(list(CHOICES).index(title) + 1)
            dv = DataValidation(type="list", formula1=f"=Lists!${col}$2:${col}${len(CHOICES[title]) + 1}",
                                allow_blank=True)
            c.add_data_validation(dv)
            dv.add(f"{get_column_letter(j)}3:{get_column_letter(j)}3000")
    n = wb.create_sheet("Notices", 2)
    n.append(["Position", "Notice ID", "Folder", "Files in the folder"])
    for i, nid in enumerate(ids, 1):
        folder = os.path.join(docs, nid)
        files = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        n.append([f"H{i:02d}", nid, folder, len([f for f in files if f != "manifest.json"])])
    wb.save(path)


def _rows(path):
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True, data_only=True)[SHEET]
    out = []
    for n, row in enumerate(ws.iter_rows(min_row=3, values_only=True), 3):
        values = [("" if v is None else str(v).strip()) for v in row[:len(COLUMNS)]]
        values += [""] * (len(COLUMNS) - len(values))
        if any(values):
            out.append((n, dict(zip([t for t, *_ in COLUMNS], values))))
    return out


def _number(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return None


def check(path, ids, docs="documents") -> tuple:
    """(problems, rows per position). A problem names the sheet row and the column, never the row's text."""
    problems, per, seen = [], {}, set()
    for n, r in _rows(path):
        for title, required, _w, _h in COLUMNS:
            if required and not r[title]:
                problems.append(f"row {n}: '{title}' is empty")
            if r[title] and title in CHOICES and r[title] not in CHOICES[title]:
                problems.append(f"row {n}: '{title}' is not one of the listed values")
        nid = r["Notice ID"]
        if nid and not NOTICE_ID.match(nid):
            problems.append(f"row {n}: 'Notice ID' is not 32 hexadecimal characters")
            continue
        if nid and nid not in ids:
            problems.append(f"row {n}: the notice is not a held-out notice")
            continue
        if not nid:
            continue
        if r["File"] and not os.path.isfile(os.path.join(docs, nid, r["File"])):
            problems.append(f"row {n}: 'File' is not a file in the notice's folder")
        if r["No."] and not r["No."].isdigit():
            problems.append(f"row {n}: 'No.' is not a whole number")
        if r["Threshold"]:
            if _number(r["Threshold"]) is None:
                problems.append(f"row {n}: 'Threshold' is not a number")
            if not r["Unit"]:
                problems.append(f"row {n}: a threshold without a unit")
        if (nid, r["No."]) in seen:
            problems.append(f"row {n}: the number {r['No.']} is used twice in its notice")
        seen.add((nid, r["No."]))
        p = position(ids, nid)
        per[p] = per.get(p, 0) + 1
    for i in range(len(ids)):
        if f"H{i + 1:02d}" not in per:
            problems.append(f"H{i + 1:02d}: no row")
    return problems, dict(sorted(per.items()))


def sha256(path) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(argv=None, docs="documents") -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in ("--template", "--check", "--freeze"):
        print(__doc__)
        return 2
    what, path = args
    try:
        ids = held_out_ids()
    except FileNotFoundError as e:
        print(e)
        return 2
    if what == "--template":
        try:
            make_template(path, ids, docs)
        except FileExistsError as e:
            print(e)
            return 1
        print(f"Wrote {path}: an empty form for the {len(ids)} held-out notices (their IDs are on its sheet Notices).")
        return 0
    problems, per = check(path, ids, docs)
    print(f"{sum(per.values())} rows: " + ", ".join(f"{p} {k}" for p, k in per.items()))
    for p in problems[:50]:
        print("  " + p)
    if len(problems) > 50:
        print(f"  ... and {len(problems) - 50} more")
    if what == "--check":
        print("No problem found." if not problems else f"{len(problems)} problem(s).")
        return 0 if not problems else 1
    frozen = os.path.join(os.path.dirname(path) or ".", "answers_frozen.json")
    if os.path.exists(frozen):
        print(f"{frozen} exists: the answers were frozen already; not changed")
        return 1
    if problems:
        print("Not frozen: put the problems right first.")
        return 1
    record = {"file": os.path.basename(path), "sha256": sha256(path), "frozen_on": datetime.date.today().isoformat(),
              "rows_per_position": per, "files_version": FILES_VERSION}
    with open(frozen, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    print(f"Frozen: SHA-256 {record['sha256']}, {record['frozen_on']}; written to {frozen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
