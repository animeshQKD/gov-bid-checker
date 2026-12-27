r"""
verdicts.py - the right verdicts for the held-out notices, one per frozen criterion answer and invented firm
(DECISIONS.md, D7). Like the criterion answers, the file lives only in documents\, is drafted by a fresh agent,
reviewed by a second, spot-checked blind by a third, checked by Animesh, then frozen; the Claude that builds the
checker never sees it. Adapted from project 5's verdicts.py (2026-12-11).

    python verdicts.py --form documents\verdicts_held_out.xlsx     the form: one row per frozen answer and firm
    python verdicts.py --check documents\verdicts_held_out.xlsx    every row filled, and the copied columns unchanged?
    python verdicts.py --freeze documents\verdicts_held_out.xlsx   record its date and SHA-256 for good

The form copies each frozen answer's notice ID, No., kind, requirement, file, place and Mandatory, for each of the
three invented firms (profiles\firm_a.json, firm_b.json, firm_c.json). A notice's summary is not written: it follows
from the rows by the checker's rule (summary()). --form needs documents\answers_held_out.xlsx to be the frozen file
(answers_frozen.json). Every command prints counts and problems by sheet row only, never a notice ID or a row's text.
"""
import datetime
import json
import os
import sys

import answers

FILES_VERSION = "2026-12-26a"
SHEET = "Verdicts"
FIRMS = {"A": "firm_a.json", "B": "firm_b.json", "C": "firm_c.json"}
VERDICTS = ["Met", "Not met", "Unclear", "Declare", "To submit", "Not applicable"]
COUNTED = ("Met", "Not met", "Unclear", "Declare")
COPIED = ["Notice ID", "No.", "Kind", "Requirement as written", "File", "Place", "Mandatory"]
COLUMNS = [
    # (title, width, help)
    ("Notice ID", 34, "copied from the frozen answers: do not change"),
    ("No.", 5, "copied: do not change"),
    ("Kind", 22, "copied: do not change"),
    ("Requirement as written", 60, "copied: do not change"),
    ("File", 24, "copied: do not change"),
    ("Place", 10, "copied: do not change"),
    ("Mandatory", 9, "copied: do not change"),
    ("Firm", 6, "A, B or C: do not change"),
    ("Verdict *", 13, "Met, Not met, Unclear, Declare, To submit or Not applicable"),
    ("Why *", 60, "one or two sentences: the solicitation's deciding words and the profile's fact"),
]
README = [
    "The right verdicts for the held-out notices (DECISIONS.md, D7). One row per criterion of the frozen answers and",
    "per invented firm. Fill 'Verdict' and 'Why' only; the other columns are copied and must not change (--check",
    "compares them with the frozen answers).",
    "",
    "Judge each row from two things only: the solicitation (every file in the notice's folder documents\\<Notice ID>\\,",
    "amendments included, the latest change prevailing; notice.json is the notice's own SAM.gov record) and the firm's",
    "profile (profiles\\firm_a.json, firm_b.json, firm_c.json, as given to you; profiles\\README.md describes them).",
    "The profile is all that is known about the firm. Dates: count a period from the date the solicitation names for",
    "it; when it names none, from the response deadline (notice.json, responseDeadLine).",
    "",
    "Met: the profile shows the condition is satisfied, by its words. For size, the firm's own representation in the",
    "  profile (small under the notice's NAICS code) is what the profile shows; SBA's rules are not judged here.",
    "Not met: the profile shows the condition is not satisfied (too few contracts in the period asked, a status the",
    "  set-aside needs and the profile does not show the firm holds, a registration or licence that lapses before",
    "  the date the solicitation sets, a representation the profile answers in a way that excludes the firm).",
    "Unclear: the solicitation or the profile leaves real doubt that a careful reader cannot resolve: the words allow",
    "  two readings that give different verdicts; the profile does not record the fact; whether a past contract is",
    "  similar to the work asked is doubtful from its description.",
    "Declare: a representation or certification for the firm to complete and sign whose subject the profile does not",
    "  answer; the firm signs it if true.",
    "To submit: a step of the offer that any firm can do (a form to sign or send, an item the offer must contain,",
    "  amendments to acknowledge); it does not count in the summary.",
    "Not applicable: the row applies only in a case the profile shows is not the firm's (a disclosure required only",
    "  if the offeror provides covered telecommunications equipment, when the profile says it does not).",
    "",
    "Why: name the solicitation's deciding words and the profile's fact, e.g. 'three references within 3 years of",
    "2027-01-15 asked; the profile has 4 contracts in that window, 1 of them janitorial'. Do not judge the checker's",
    "output; you do not see it.",
]


def _frozen_rows(answers_path):
    """The frozen answers' rows, in order; ValueError when the file is not the frozen one."""
    rec = os.path.join(os.path.dirname(answers_path) or ".", "answers_frozen.json")
    if not os.path.isfile(rec):
        raise ValueError("no answers_frozen.json: the criterion answers are not frozen")
    with open(rec, encoding="utf-8") as f:
        if answers.sha256(answers_path) != json.load(f)["sha256"]:
            raise ValueError("the answers file is not the frozen one (its SHA-256 differs)")
    return [r for _n, r in answers._rows(answers_path)]


def make_form(path, answers_path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    if os.path.exists(path):
        raise FileExistsError(f"{path} exists: not overwritten")
    rows = _frozen_rows(answers_path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    for i, line in enumerate(README, 1):
        ws.cell(i, 1, line)
    ws.column_dimensions["A"].width = 118
    v = wb.create_sheet(SHEET)
    for j, (title, width, hint) in enumerate(COLUMNS, 1):
        v.cell(1, j, title).font = Font(bold=True)
        v.cell(2, j, hint).alignment = Alignment(wrap_text=True, vertical="top")
        v.column_dimensions[get_column_letter(j)].width = width
    v.freeze_panes = "A3"
    n = 2
    for firm in FIRMS:
        for r in rows:
            n += 1
            for j, title in enumerate(COPIED, 1):
                v.cell(n, j, r[title])
            v.cell(n, len(COPIED) + 1, firm)
            v.cell(n, 4).alignment = Alignment(wrap_text=True, vertical="top")
    lists = wb.create_sheet("Lists")
    for i, x in enumerate(VERDICTS, 1):
        lists.cell(i, 1, x)
    dv = DataValidation(type="list", formula1=f"=Lists!$A$1:$A${len(VERDICTS)}", allow_blank=True)
    v.add_data_validation(dv)
    col = get_column_letter(len(COPIED) + 2)
    dv.add(f"{col}3:{col}{n}")
    wb.save(path)
    return len(rows), n - 2


def _filled(path):
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True, data_only=True)[SHEET]
    out = []
    for n, row in enumerate(ws.iter_rows(min_row=3, values_only=True), 3):
        values = [("" if x is None else str(x).strip()) for x in row[:len(COLUMNS)]]
        values += [""] * (len(COLUMNS) - len(values))
        if any(values):
            out.append((n, dict(zip(COPIED + ["Firm", "Verdict", "Why"], values))))
    return out


def check(path, answers_path) -> tuple:
    """(problems, counts by firm and verdict). A problem names the sheet row and column, never the row's text."""
    want = [(f, r) for f in FIRMS for r in _frozen_rows(answers_path)]
    got = _filled(path)
    problems = []
    if len(got) != len(want):
        problems.append(f"{len(got)} rows, but {len(want)} expected ({len(want) // len(FIRMS)} answers x 3 firms)")
    counts = {f: {v: 0 for v in VERDICTS} for f in FIRMS}
    for (n, r), (firm, a) in zip(got, want):
        for title in COPIED:
            if r[title] != a[title]:
                problems.append(f"row {n}: '{title}' differs from the frozen answers")
        if r["Firm"] != firm:
            problems.append(f"row {n}: 'Firm' should be {firm}")
        if r["Verdict"] not in VERDICTS:
            problems.append(f"row {n}: 'Verdict' is " + ("empty" if not r["Verdict"] else "not one of the list"))
        else:
            counts[firm][r["Verdict"]] += 1
        if not r["Why"]:
            problems.append(f"row {n}: 'Why' is empty")
    return problems, counts


def summary(rows) -> str:
    """A notice's summary from its right verdicts, by the checker's rule (matching.summary, D4 and D14): only
    Mandatory rows with one of the four counted verdicts count. rows: [(verdict, mandatory)]."""
    vs = [v for v, m in rows if v in COUNTED and m != "No"]
    if "Not met" in vs:
        return "No-bid"
    if "Unclear" in vs:
        return "Bid only after checking"
    if "Declare" in vs:
        return "Bid after signing declarations"
    return "Bid"


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in ("--form", "--check", "--freeze"):
        print(__doc__)
        return 2
    what, path = args
    root = os.path.dirname(path) or "."
    answers_path = os.path.join(root, "answers_held_out.xlsx")
    try:
        if what == "--form":
            n_answers, n_rows = make_form(path, answers_path)
            print(f"Wrote {path}: {n_rows} rows to fill ({n_answers} frozen answers x {len(FIRMS)} firms).")
            return 0
        problems, counts = check(path, answers_path)
    except (FileExistsError, ValueError) as e:
        print(f"Not done: {e}.")
        return 1
    for f, k in counts.items():
        print(f"Firm {f}: " + ", ".join(f"{v} {n}" for v, n in k.items()))
    for p in problems[:50]:
        print("  " + p)
    if len(problems) > 50:
        print(f"  ... and {len(problems) - 50} more")
    if what == "--check":
        print("No problem found." if not problems else f"{len(problems)} problem(s).")
        return 0 if not problems else 1
    frozen = os.path.join(root, "verdicts_frozen.json")
    if os.path.exists(frozen):
        print(f"{frozen} exists: the verdicts were frozen already; not changed")
        return 1
    if problems:
        print("Not frozen: put the problems right first.")
        return 1
    record = {"file": os.path.basename(path), "sha256": answers.sha256(path),
              "answers_sha256": answers.sha256(answers_path), "frozen_on": datetime.date.today().isoformat(),
              "counts": counts, "files_version": FILES_VERSION}
    with open(frozen, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    print(f"Frozen: SHA-256 {record['sha256']}, {record['frozen_on']}; written to {frozen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
