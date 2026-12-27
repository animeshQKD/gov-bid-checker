r"""
company_profile.py - a US small business's profile, the facts each criterion is checked against
(DECISIONS.md, D3): one schema in two forms, an Excel workbook for users and JSON for tests and the tool.

    python company_profile.py --template my_company.xlsx     a new, empty workbook (refuses to overwrite)
    python company_profile.py --check my_company.xlsx        is it complete and in the form? (.xlsx or .json)
    python company_profile.py --to-json my_company.xlsx my_company.json
    python company_profile.py --to-excel profiles\firm_a.json documents\firm_a.xlsx

Sheets: Company and Declarations (one value per field); NAICS, Statuses, Past performance, Certifications,
Staff and Authorisations (one row per item). These are the firm's own statements: the checker never decides
whether a firm qualifies for a program or is small under a size standard; it compares what the firm states
with what the solicitation says.
No identification numbers at all: no UEI, CAGE code, EIN or DUNS. No personal names: staff are roles, past
clients are organisations. A profile a user gives is handled like the user's documents: read in memory,
never stored, never logged; --check prints the sheet, row and field of a problem, never a value.
Amounts are US dollars (8500000 for $8.5 million); dates are YYYY-MM-DD.
"""
import datetime
import json
import os
import re
import sys

FILES_VERSION = "2026-12-19a"
YES_NO = ["Yes", "No"]
YES_NO_UNSURE = ["Yes", "No", "Not sure"]
ANSWER = ["Yes", "No", "Not answered"]
HOLDS = ["Yes", "No", "Applied"]
PROGRAMS = ["8(a)", "HUBZone", "WOSB", "EDWOSB", "VOSB", "SDVOSB", "Small disadvantaged business"]
CLIENT_KINDS = ["Federal", "State", "Local", "Commercial"]
ROLES = ["Prime", "Subcontractor"]
CLEARANCES = ["None", "Confidential", "Secret", "Top Secret"]
AUTHORISATIONS = ["Authorised reseller", "Authorised distributor", "OEM-authorised repair center",
                  "The manufacturer (OEM)"]
STATES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY",
    "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH",
    "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR", "GU", "VI",
    "AS", "MP"]

# (field, required, kind, hint); kind: text, date, a list of choices, whole, amount, states
COMPANY = [
    ("Name", True, "text", "the firm's name"),
    ("Date established", True, "date", "YYYY-MM-DD, when the firm was formed"),
    ("SAM.gov registration active", True, YES_NO, "Yes or No"),
    ("SAM.gov registration expires", False, "date", "YYYY-MM-DD, as SAM.gov shows it; needed when active"),
    ("Average annual receipts (USD)", False, "amount", "the firm's own figure, as it reports it for size"),
    ("Average number of employees", False, "whole", "the firm's own figure, as it reports it for size"),
    ("Bids as a joint venture", True, YES_NO, "Yes only if this profile is a joint venture's"),
    ("Facility clearance", True, CLEARANCES, "the facility clearance level only"),
    ("Office states", False, "states", "two-letter codes separated by commas (VA, MD)"),
]
# Declarations: the profile answers the common representations, so a row about one shows the firm's answer;
# the firm still signs the representation as the solicitation words it (matching.py gives Declare).
DECLARATIONS = [
    ("Debarred, suspended or proposed for debarment", True, ANSWER,
     "Yes if the firm or its principals are presently debarred, suspended, proposed for debarment or declared "
     "ineligible by a federal agency"),
    ("Inverted domestic corporation", True, ANSWER,
     "Yes if the firm is an inverted domestic corporation or a subsidiary of one"),
    ("Provides or uses covered telecommunications equipment or services", True, ANSWER,
     "Yes if the firm provides or uses covered telecommunications equipment or services"),
    ("Unpaid federal tax liability assessed", True, ANSWER,
     "Yes if the firm has an assessed, unpaid federal tax liability not being paid under an agreement"),
    ("Felony conviction in the last 24 months", True, ANSWER,
     "Yes if the firm was convicted of a felony criminal violation under a federal law in the last 24 months"),
]
DECLARED = [  # (field, the row's words for it)
    ("Debarred, suspended or proposed for debarment", r"debar|suspended|declared ineligible"),
    ("Inverted domestic corporation", r"inverted domestic corporation"),
    ("Provides or uses covered telecommunications equipment or services", r"covered (?:defense )?telecommunications"),
    ("Unpaid federal tax liability assessed", r"unpaid federal tax liability"),
    ("Felony conviction in the last 24 months", r"felony"),
]
KEY_VALUE = {"Company": ("company", COMPANY), "Declarations": ("declarations", DECLARATIONS)}
TABLES = {
    # sheet: [(column, required, kind, width, hint)]
    "NAICS": [
        ("Code", True, "naics", 10, "six digits"),
        ("Primary", True, YES_NO, 10, "Yes for the firm's primary NAICS code"),
        ("Small under this code", True, YES_NO_UNSURE, 22, "the firm's own representation in SAM.gov"),
    ],
    "Statuses": [
        ("Program", True, PROGRAMS, 26, "one of the list"),
        ("Holds", True, HOLDS, 10, "Yes, No or Applied"),
        ("Certified by", False, "text", 26, "e.g. SBA; empty for a self-representation"),
        ("Valid until", False, "date", 14, "YYYY-MM-DD; empty if no end date"),
    ],
    "Past performance": [
        ("Client", True, "text", 34, "the organisation, never a person's name"),
        ("Client kind", True, CLIENT_KINDS, 14, "Federal, State, Local or Commercial"),
        ("Description", True, "text", 50, "the services, in a few words"),
        ("NAICS", False, "naics", 10, "if known"),
        ("PSC", False, "text", 8, "if known"),
        ("Value (USD)", True, "amount", 16, "the contract's value"),
        ("Start date", True, "date", 14, "YYYY-MM-DD"),
        ("End date", False, "date", 14, "YYYY-MM-DD; empty if ongoing"),
        ("Role", True, ROLES, 14, "Prime or Subcontractor"),
        ("Rating", False, "text", 16, "e.g. a CPARS rating, if any"),
    ],
    "Certifications": [
        ("Name", True, "text", 40, "e.g. ISO 9001:2015, CMMC Level 2 (Self), FAA Part 145 repair station"),
        ("State", False, "state", 8, "for a licence valid in one state"),
        ("Valid until", False, "date", 14, "YYYY-MM-DD; empty if it does not expire"),
    ],
    "Staff": [
        ("Role", True, "text", 34, "e.g. Quality Control Manager; never a name"),
        ("Count", True, "whole", 8, "how many people in this role"),
        ("Years of experience", True, "whole", 12, "the least among them"),
        ("Licences or certifications", False, "text", 34, "e.g. PMP, a state licence"),
        ("Clearance", False, CLEARANCES, 12, "personal clearance level, if any"),
    ],
    "Authorisations": [
        ("Kind", True, AUTHORISATIONS, 28, "one of the list"),
        ("Manufacturer", True, "text", 30, "the manufacturer's name as the firm's letter gives it"),
        ("Valid until", False, "date", 14, "YYYY-MM-DD; empty if no end date"),
    ],
}
SHEETS = list(KEY_VALUE) + list(TABLES)
README = [
    "A US small business's profile for the Government Bid Checker (DECISIONS.md, D3).",
    "Company and Declarations: one value per field. The other sheets: one row per item, from row 3 (row 2 says",
    "what goes in each column). Fields and columns marked * must be filled; a choice takes one of the listed values.",
    "Amounts are US dollars (8500000 for $8.5 million). Dates are YYYY-MM-DD.",
    "Do not write any identification number (UEI, CAGE code, EIN, DUNS) or any person's name.",
    "These are your own statements: the checker compares them with what each solicitation says.",
    "The checker reads this file in memory and does not keep it.",
]


class ProfileError(ValueError):
    """A profile that cannot be read at all (a missing sheet, a file that is not a workbook)."""


def _blank():
    return {**{key: {f: "" for f, *_ in fields} for key, fields in KEY_VALUE.values()}, **{s: [] for s in TABLES}}


def _cell(v):
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "" if v is None else str(v).strip()


def _problem(kind, value, required):
    """Why a value does not fit its kind, or None. The message never repeats the value."""
    if value == "":
        return "is empty" if required else None
    if isinstance(kind, list):
        return None if value in kind else "is not one of the listed values"
    if kind == "date":
        try:
            datetime.date.fromisoformat(value)
        except ValueError:
            return "is not a date written YYYY-MM-DD"
        return None
    if kind in ("amount", "whole"):
        try:
            x = float(value.replace(",", ""))
        except ValueError:
            return "is not a number"
        if x < 0:
            return "is negative"
        if kind == "whole" and not x.is_integer():
            return "is not a whole number"
        return None
    if kind == "naics":
        return None if re.fullmatch(r"\d{6}", value) else "is not a six-digit NAICS code"
    if kind == "state":
        return None if value in STATES else "is not a two-letter state code of the list"
    if kind == "states":
        codes = [s.strip() for s in value.split(",") if s.strip()]
        return None if codes and all(s in STATES for s in codes) else "names a state code not in the list"
    return None


def check(profile) -> list:
    """The problems of a profile, each naming the sheet, the row and the field, never the value."""
    problems = []
    for sheet, (key, fields) in KEY_VALUE.items():
        for field, required, kind, _hint in fields:
            p = _problem(kind, _cell(profile.get(key, {}).get(field, "")), required)
            if p:
                problems.append(f"{sheet}, {field}: {p}")
    company = profile.get("company", {})
    if company.get("SAM.gov registration active") == "Yes" and not _cell(company.get("SAM.gov registration expires")):
        problems.append("Company, SAM.gov registration expires: is empty, but the registration is active")
    for sheet, columns in TABLES.items():
        for i, row in enumerate(profile.get(sheet, []), 3):
            for col, required, kind, _w, _hint in columns:
                p = _problem(kind, _cell(row.get(col, "")), required)
                if p:
                    problems.append(f"{sheet}, row {i}, {col}: {p}")
            if sheet == "Past performance":
                start, end = _cell(row.get("Start date", "")), _cell(row.get("End date", ""))
                if start and end and not _problem("date", start, True) and not _problem("date", end, True) \
                        and end < start:
                    problems.append(f"Past performance, row {i}, End date: is before the start date")
    codes = [r.get("Code") for r in profile.get("NAICS", [])]
    for c in sorted({c for c in codes if c and codes.count(c) > 1}):
        problems.append(f"NAICS: the code {c} is given more than once")
    programs = [r.get("Program") for r in profile.get("Statuses", [])]
    for p in sorted({p for p in programs if p and programs.count(p) > 1}):
        problems.append(f"Statuses: the program {p} is given more than once")
    if sum(1 for r in profile.get("NAICS", []) if r.get("Primary") == "Yes") > 1:
        problems.append("NAICS: more than one code is marked primary")
    return problems


def _normal(profile) -> dict:
    """Every value as text, the way the workbook and the JSON give it; amounts without commas."""
    out = _blank()
    for key, fields in KEY_VALUE.values():
        for field, _req, kind, _hint in fields:
            v = _cell(profile.get(key, {}).get(field, ""))
            out[key][field] = v.replace(",", "") if kind in ("amount", "whole") else v
    for sheet, columns in TABLES.items():
        for row in profile.get(sheet, []):
            r = {col: _cell(row.get(col, "")) for col, *_ in columns}
            for col, _req, kind, *_ in columns:
                if kind in ("amount", "whole") and r[col]:
                    r[col] = r[col].replace(",", "")
            out[sheet].append(r)
    return out


def from_json(source) -> dict:
    """A profile from a JSON file's path or from its already-loaded dict."""
    data = source if isinstance(source, dict) else json.load(open(source, encoding="utf-8"))
    return _normal(data)


def from_excel(source) -> dict:
    """A profile from a workbook's path or from a file-like object holding it."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(source, read_only=True, data_only=True)
    except Exception as e:                                 # openpyxl raises several kinds
        raise ProfileError("the file is not an Excel workbook (.xlsx)") from e
    missing = [s for s in SHEETS if s not in wb.sheetnames]
    if missing:
        raise ProfileError(f"the workbook has no sheet {', '.join(missing)}")
    data = _blank()
    for sheet, (key, fields) in KEY_VALUE.items():
        names = {f for f, *_ in fields}
        for row in wb[sheet].iter_rows(min_row=2, values_only=True):
            if row and row[0] is not None:
                field = str(row[0]).rstrip(" *").strip()
                if field in names:
                    data[key][field] = row[1] if len(row) > 1 else ""
    for sheet, columns in TABLES.items():
        for row in wb[sheet].iter_rows(min_row=3, values_only=True):
            values = list(row[:len(columns)]) + [None] * (len(columns) - len(row[:len(columns)]))
            if any(v not in (None, "") for v in values):
                data[sheet].append(dict(zip([c for c, *_ in columns], values)))
    wb.close()
    return _normal(data)


def load(path) -> dict:
    return from_json(path) if str(path).lower().endswith(".json") else from_excel(path)


AMOUNT_FORMAT = "#,##0"


def _put(cell, value, kind):
    """A value in its cell: a date as a date, an amount as a number with thousands separators, the rest as
    text (a NAICS code stays text, so a leading zero could never be lost)."""
    if not value:
        return
    if kind == "date" and not _problem("date", value, True):
        cell.value, cell.number_format = datetime.date.fromisoformat(value), "yyyy-mm-dd"
    elif kind in ("amount", "whole") and not _problem(kind, value, True):
        x = float(value)
        cell.value = int(x) if x.is_integer() else x
        if kind == "amount":
            cell.number_format = AMOUNT_FORMAT
    else:
        cell.value = value


def to_excel(profile, path, overwrite=False):
    """The workbook of a profile (an empty profile gives the empty template)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    if os.path.exists(path) and not overwrite:
        raise FileExistsError(f"{path} exists: not overwritten")
    profile = _normal(profile)
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    for i, line in enumerate(README, 1):
        ws.cell(i, 1, line)
    ws.column_dimensions["A"].width = 110
    lists = wb.create_sheet("Lists")
    choice_lists = {"Yes or No": YES_NO, "Yes, No or Not sure": YES_NO_UNSURE, "Answer": ANSWER, "Holds": HOLDS,
                    "Program": PROGRAMS, "Client kind": CLIENT_KINDS, "Role": ROLES, "Clearance": CLEARANCES,
                    "Authorisation": AUTHORISATIONS, "State": STATES}
    where = {}
    for j, (name, values) in enumerate(choice_lists.items(), 1):
        lists.cell(1, j, name).font = Font(bold=True)
        for i, v in enumerate(values, 2):
            lists.cell(i, j, v)
        col = get_column_letter(j)
        where[tuple(values)] = f"=Lists!${col}$2:${col}${len(values) + 1}"
    lists.sheet_state = "hidden"                       # the drop-downs show the choices

    def validate(sheet, kind, cells):
        if isinstance(kind, list) or kind == "state":
            values = tuple(STATES if kind == "state" else kind)
            dv = DataValidation(type="list", formula1=where[values], allow_blank=True)
            sheet.add_data_validation(dv)
            dv.add(cells)

    for k, (sheet, (key, fields)) in enumerate(KEY_VALUE.items(), 1):
        c = wb.create_sheet(sheet, k)
        for j, title in enumerate(["Field", "Value", "What to write"], 1):
            c.cell(1, j, title).font = Font(bold=True)
        for i, (field, required, kind, hint) in enumerate(fields, 2):
            c.cell(i, 1, field + (" *" if required else ""))
            _put(c.cell(i, 2), profile[key][field], kind)
            c.cell(i, 3, hint)
            validate(c, kind, f"B{i}")
        c.column_dimensions["A"].width, c.column_dimensions["B"].width, c.column_dimensions["C"].width = 52, 30, 90
    for k, (sheet, columns) in enumerate(TABLES.items(), len(KEY_VALUE) + 1):
        t = wb.create_sheet(sheet, k)
        for j, (col, required, kind, width, hint) in enumerate(columns, 1):
            t.cell(1, j, col + (" *" if required else "")).font = Font(bold=True)
            t.cell(2, j, hint).alignment = Alignment(wrap_text=True, vertical="top")
            t.column_dimensions[get_column_letter(j)].width = width
            letter = get_column_letter(j)
            validate(t, kind, f"{letter}3:{letter}500")
        t.freeze_panes = "A3"
        for i, row in enumerate(profile[sheet], 3):
            for j, (col, _req, kind, *_rest) in enumerate(columns, 1):
                _put(t.cell(i, j), row[col], kind)
    wb.save(path)


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "--template":
        try:
            to_excel(_blank(), args[1])
        except FileExistsError as e:
            print(e)
            return 1
        print(f"Wrote {args[1]}: fill it in, then run  python company_profile.py --check {args[1]}")
        return 0
    if len(args) == 2 and args[0] == "--check":
        try:
            p = load(args[1])
        except ProfileError as e:
            print(f"Not read: {e}.")
            return 1
        problems = check(p)
        counts = ", ".join(f"{len(p[s])} {s} rows" for s in TABLES)
        print(f"{counts}; {len(problems)} problem{'s' if len(problems) != 1 else ''}")
        for line in problems:
            print("  " + line)
        return 1 if problems else 0
    if len(args) == 3 and args[0] == "--to-json":
        if os.path.exists(args[2]):
            print(f"{args[2]} exists: not overwritten")
            return 1
        p = load(args[1])
        if check(p):
            print(f"{len(check(p))} problems: run --check first; nothing written")
            return 1
        with open(args[2], "w", encoding="utf-8", newline="\n") as f:
            json.dump(p, f, ensure_ascii=False, indent=1)
        print(f"Wrote {args[2]}")
        return 0
    if len(args) == 3 and args[0] == "--to-excel":
        try:
            to_excel(load(args[1]), args[2])
        except FileExistsError as e:
            print(e)
            return 1
        print(f"Wrote {args[2]}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
