r"""
matrix.py - the compliance matrix of one notice for one firm, and its Excel file (DECISIONS.md, D4): sheets
Summary, Matrix, Documents checklist, Key dates, Similar work (when the similarity judge ran), Memo and
Questions and checks (when the Writer ran, writer.py) and Sources.

Written by run_matching.py --excel for the development notices; the app will call write_excel the same way.
No model call and no SAM.gov request: the matrix is the rows (criteria.py), the verdicts (matching.py) and the
notice's own record, put side by side. E-mail addresses and phone numbers in the notice's words are hidden
(criteria.mask). A cell that would start with "=", "+", "-" or "@" is written as text, never as a formula.
The Writer's memo and questions (writer.py) are written from this matrix and checked by code before they go in.
"""
import math
import os
import re

import criteria
import matching
import notice

FILES_VERSION = "2026-12-21f"
COLUMNS = ["No.", "Kind", "Requirement as written", "Where", "Threshold", "Verdict", "Counts in summary",
           "Company evidence", "Working", "How decided", "Documents asked", "Notes"]
WIDTHS = [6, 18, 60, 34, 20, 13, 12, 40, 60, 28, 30, 40]
COLOUR = {"Met": "C6EFCE", "Not met": "FFC7CE", "Unclear": "FFEB9C", "Declare": "DDEBF7",
          "To submit": "EDEDED", "Not applicable": "F2F2F2"}
NOTE = ("The checker puts the solicitation's own words beside the firm's profile and says, row by row, whether "
        "the profile meets them. It states what the solicitation says, not the law: SBA's rules, not the "
        "checker, decide size and program eligibility. It is not legal advice. Read every row against the "
        "solicitation, and its amendments, before bidding.")
MAX_CELL = 32000                          # Excel holds 32,767 characters a cell
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _text(v):
    return criteria.mask(str(v)) if isinstance(v, str) else v


def _where(row):
    if row.get("File") == "description.json":            # the notice's description, read from the API
        where = "the notice's description on SAM.gov"
    elif row.get("File") == "notice.json":                # a code row from the notice's own record
        where = f"the notice's record on SAM.gov ({row.get('Place', '')})"
    else:
        where = ", ".join(p for p in (row.get("File", ""), row.get("Place", "")) if p)
    return where + (f"; under {row['Heading']}" if row.get("Heading") else "")


def _threshold(row, v):
    unit = "" if row.get("Unit") == "number" else row.get("Unit", "")       # "3", not "3 number"
    t = " ".join(x for x in (row.get("Threshold", ""), unit, row.get("Scale", "")) if x)
    out = "; ".join(x for x in (t, row.get("Period", "")) if x)
    return v.get("Threshold (computed)") or out


def build(rows, verdicts):
    """The matrix: one dict per row, with the columns of COLUMNS."""
    out = []
    for i, (row, v) in enumerate(zip(rows, verdicts), 1):
        how = "; ".join(x for x in (row.get("How decided", ""), v.get("How decided", "")) if x)
        docs = _documents(row.get("Documents asked", ""), v.get("Documents to submit", ""))
        if v["Verdict"] in matching.COUNTED and row.get("Mandatory", "Yes") == "No":
            counts = "No (Mandatory No)"
        else:
            counts = "Yes" if matching.counted(row, v) else "No"
        out.append({"No.": _number(row.get("No."), i), "Kind": row.get("Kind", ""),
                    "Requirement as written": _text(row.get("Requirement as written", "")),
                    "Where": _text(_where(row)), "Threshold": _text(_threshold(row, v)), "Verdict": v["Verdict"],
                    "Counts in summary": counts, "Company evidence": _text(v.get("Company evidence", "-")),
                    "Working": _text(v.get("Working", "")), "How decided": how, "Documents asked": _text(docs),
                    "Notes": _text(row.get("Notes", ""))})
    return out


_NONE = re.compile(r"^\s*(?:none|n/?a|-|not applicable)\b", re.I)


def _documents(*texts):
    """The documents asked, each once: the row's and the verdict's often say the same; "None - made by
    submission of offer" is no document."""
    out, seen = [], set()
    for t in texts:
        for part in (t or "").split("; "):
            key = re.sub(r"\s+", " ", part).strip().lower()
            if key and key not in seen and not _NONE.match(part):
                seen.add(key)
                out.append(part.strip())
    return "; ".join(out)


def _number(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def why(matrix):
    """The summary's reasons from the rows that count, then what was left out of it."""
    counted = [r for r in matrix if r["Counts in summary"] == "Yes"]
    by = {k: [r["No."] for r in counted if r["Verdict"] == k] for k in matching.COUNTED}
    def rows(ns):
        return f"row{'s' if len(ns) != 1 else ''} {', '.join(map(str, ns))}"
    def n(ns, one, many):
        return f"{len(ns)} {one if len(ns) == 1 else many}"
    parts = []
    if by["Not met"]:
        parts.append(f"{n(by['Not met'], 'row', 'rows')} not met ({rows(by['Not met'])})")
    if by["Unclear"]:
        parts.append(f"{n(by['Unclear'], 'row', 'rows')} to check ({rows(by['Unclear'])})")
    if by["Declare"]:
        parts.append(f"{n(by['Declare'], 'declaration', 'declarations')} to sign ({rows(by['Declare'])})")
    if by["Met"] and not parts:
        parts.append("every row that counts is met")
    left = []
    for one, many, test in (("submission step", "submission steps", lambda r: r["Verdict"] == "To submit"),
                            ("row not applicable", "rows not applicable", lambda r: r["Verdict"] == "Not applicable"),
                            ("row marked Mandatory No", "rows marked Mandatory No",
                             lambda r: r["Counts in summary"] == "No (Mandatory No)")):
        ns = [r["No."] for r in matrix if test(r)]
        if ns:
            left.append(f"{n(ns, one, many)} ({rows(ns)})" + (", in the documents checklist" if one ==
                                                              "submission step" else ""))
    text = "; ".join(parts) or "no row counts"
    return text + (". Not in the summary: " + "; ".join(left) if left else "")


def checklist(matrix):
    """(item, what it is, documents, rows, where) for the documents checklist: every submission step and every
    representation to sign, with the documents its row names, then every other document a row asks for, once
    each."""
    items, seen = [], {}
    def add(text, what, docs, row):
        key = (re.sub(r"\s+", " ", text).strip().lower(), what)
        if key in seen:
            seen[key][3].append(row["No."])
            return
        if re.sub(r"\W+", " ", docs).strip().lower() == re.sub(r"\W+", " ", text).strip().lower():
            docs = ""                                     # the step names its document itself
        seen[key] = [text, what, docs, [row["No."]], row["Where"]]
        items.append(seen[key])
    for r in matrix:
        if r["Verdict"] == "To submit":
            add(r["Requirement as written"], "Submission step", r["Documents asked"], r)
        elif r["Verdict"] == "Declare":
            add(r["Requirement as written"], "Representation to sign", r["Documents asked"], r)
    for r in matrix:
        if r["Documents asked"] and r["Verdict"] not in ("To submit", "Declare", "Not applicable"):
            add(r["Documents asked"], "Document a row asks for", "", r)
    return [tuple(i) for i in items]


def _memo_line(written):
    if not written:
        return "not written"
    items = written.get("items", [])
    by_model = sum(1 for i in items if i[3] == "model")
    pl = "s" if len(items) != 1 else ""
    line = (f"written by code from the verdicts (sheet Memo); {len(items)} question{pl} or check{pl}, {by_model} written by a model and kept by code's check, {len(items) - by_model} by code "
            f"(sheet Questions and checks)")
    return line + (f"; {written['error']}" if written.get("error") else "")


def _put(ws, r, c, value):
    """A cell's value, as text when text: control characters dropped, cut at Excel's limit, and never a formula
    (the notice's words are a third party's)."""
    if isinstance(value, str):
        value = _CONTROL.sub("", value)
        if len(value) > MAX_CELL:
            value = value[:MAX_CELL] + " [cut]"
    cell = ws.cell(r, c, value)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        cell.data_type = "s"
    return cell


def row_height(values, widths) -> float:
    """Points for a wrapped row (openpyxl leaves heights to Excel, which does not grow them: project 5)."""
    lines = 1
    for v, w in zip(values, widths):
        per = max(1, int(w * 0.8))
        lines = max(lines, sum(max(1, math.ceil(len(p) / per)) for p in str(v if v is not None else "").split("\n")))
    return min(409, 15 * lines + 3)


def write_excel(path, matrix, summ, profile, facts, record=None, manifest=None, versions=None, overwrite=False,
                description_saved=False, written=None):
    """profile: company_profile's; facts: matching.facts_from's (as_of, naics, and this firm's judgements under
    "similar"); record: the notice's notice.json (contacts already stripped); manifest: its manifest.json (the
    files read and their SHA-256); description_saved: description.json is in the notice's folder; written:
    writer.write's memo and items (sheets Memo and Questions and checks), or None."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    if os.path.exists(path) and not overwrite:
        raise FileExistsError(f"{path} exists: not overwritten")
    record, manifest = record or {}, manifest or {}
    nf = notice.facts(record) if record else {}
    firm = profile["company"]["Name"]
    bold, wrap = Font(bold=True), Alignment(wrap_text=True, vertical="top")
    def header(ws, names, widths):
        for j, (name, w) in enumerate(zip(names, widths), 1):
            _put(ws, 1, j, name).font = bold
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.freeze_panes = "A2"

    wb = Workbook()
    s = wb.active
    s.title = "Summary"
    counts = {k: sum(1 for r in matrix if r["Verdict"] == k) for k in COLOUR}
    lines = [("Firm", firm), ("Notice", _text(nf.get("title") or "-")),
             ("Notice ID (SAM.gov API)", nf.get("notice_id") or "-"),
             ("Solicitation number", (f"{nf['solicitation_number']} (SAM.gov's page shows it as the Notice ID)"
                                      if nf.get("solicitation_number") else "-")),
             ("Buyer", " / ".join(dict.fromkeys(x for x in (nf.get("department"), nf.get("agency")) if x)) or "-"),
             ("NAICS", ", ".join(facts.get("naics") or []) or "-"),
             ("Set-aside", (f"{nf['set_aside_text']} ({nf['set_aside_code']})" if nf.get("set_aside_code")
                            else "none in the notice's record")),
             ("Response deadline", record.get("responseDeadLine") or "-"),
             ("Checked as of", f"{facts.get('as_of')} ({facts.get('as_of_is', '')})"),
             ("Summary", summ), ("Why", why(matrix)),
             ("Rows", "; ".join(f"{k} {v}" for k, v in counts.items())),
             ("Similar work", "judged by a model (sheet Similar work)" if facts.get("similar")
              else "not judged: past-performance rows stay Unclear until judged"),
             ("Memo", _memo_line(written)),
             ("Note", NOTE)]
    for i, (k, v) in enumerate(lines, 1):
        _put(s, i, 1, k).font = bold
        c = _put(s, i, 2, v)
        c.alignment = wrap
        if k == "Summary":
            c.font = bold
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 20, 110
    for i, (k, v) in enumerate(lines, 1):
        s.row_dimensions[i].height = row_height([v], [110])

    m = wb.create_sheet("Matrix")
    header(m, COLUMNS, WIDTHS)
    for i, r in enumerate(matrix, 2):
        for j, c in enumerate(COLUMNS, 1):
            cell = _put(m, i, j, r[c])
            cell.alignment = wrap
            if c == "Verdict" and r[c] in COLOUR:
                cell.fill = PatternFill("solid", fgColor=COLOUR[r[c]])
        m.row_dimensions[i].height = row_height([r[c] for c in COLUMNS], WIDTHS)
    m.freeze_panes = "D2"
    m.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(matrix) + 1}"

    d = wb.create_sheet("Documents checklist")
    names, widths = ["Item", "What it is", "Documents", "For rows", "Where", "Done"], [70, 22, 40, 12, 40, 8]
    header(d, names, widths)
    for i, (item, what, docs, ns, where) in enumerate(checklist(matrix), 2):
        vals = [item, what, docs, ns[0] if len(ns) == 1 else ", ".join(map(str, ns)), where, ""]
        for j, v in enumerate(vals, 1):
            _put(d, i, j, v).alignment = wrap
        d.row_dimensions[i].height = row_height(vals, widths)

    k = wb.create_sheet("Key dates")
    header(k, ["Date", "Value", "Where read"], [24, 40, 60])
    dates = [("Response deadline", record.get("responseDeadLine"), "the notice's record on SAM.gov (responseDeadLine), "
              "with its offset from UTC"),
             ("Posted", record.get("postedDate"), "the notice's record on SAM.gov (postedDate)"),
             ("Checked as of", str(facts.get("as_of") or ""), facts.get("as_of_is", "")),
             ("Questions deadline, site visit", "not read by the checker yet", "the solicitation's own words")]
    for i, vals in enumerate(dates, 2):
        for j, v in enumerate(vals, 1):
            _put(k, i, j, v or "-").alignment = wrap

    judged = facts.get("similar") or {}
    if judged:
        j = wb.create_sheet("Similar work")
        header(j, ["Contract", "Description", "Judgement", "Reason"], [10, 60, 14, 70])
        _put(j, 2, 1, "Work read").font = bold
        _put(j, 2, 2, _text(judged.get("work") or "-"))
        projects = profile["Past performance"]
        for n, (i, (verdict, reason)) in enumerate(sorted((x, y) for x, y in judged.items() if isinstance(x, int)), 3):
            desc = projects[i]["Description"] if i < len(projects) else "-"
            for c, v in enumerate((i + 1, desc, verdict, _text(reason or "")), 1):
                _put(j, n, c, v).alignment = wrap
        last = len([x for x in judged if isinstance(x, int)]) + 4
        _put(j, last, 1, "Note").font = bold
        _put(j, last, 2, "A model's reading of each contract's description against the notice's title and its "
                         "past-performance rows; it never makes a row Not met on its own (D15).").alignment = wrap

    if written:
        w = wb.create_sheet("Memo")
        header(w, ["Memo", "Rows"], [110, 16])
        _put(w, 2, 1, f"Summary, set by code: {summ}. Why: {why(matrix)}").alignment = wrap
        w.row_dimensions[2].height = row_height([f"{summ}. {why(matrix)}"], [110])
        n = 3
        for sentence, nos in written.get("memo", []):
            _put(w, n, 1, sentence).alignment = wrap
            _put(w, n, 2, ", ".join(map(str, nos)))
            w.row_dimensions[n].height = row_height([sentence], [110])
            n += 1
        n += 1
        _put(w, n, 1, "Written by code from the verdicts and workings of the sheet Matrix; no model wrote it. The "
                      "questions and checks are a model's, each kept only if code's check passed (sheet Questions and "
                      "checks).").alignment = wrap
        w.row_dimensions[n].height = row_height(["x" * 200], [110])
        if written.get("dropped"):
            n += 2
            _put(w, n, 1, f"Dropped by the check ({len(written['dropped'])})").font = bold
            for sentence, reason in written["dropped"]:
                n += 1
                c = _put(w, n, 1, f"{sentence}  [dropped: {reason}]")
                c.alignment = wrap
                c.font = Font(color="808080")
                w.row_dimensions[n].height = row_height([c.value], [110])
        if written.get("error"):
            n += 1
            _put(w, n, 1, f"Questions and checks: {written['error']}; every item is code's.").alignment = wrap
        q = wb.create_sheet("Questions and checks")
        names, widths = ["Row", "For", "Question or check", "Written by", "Requirement", "Note"], [6, 18, 70, 10, 60, 40]
        header(q, names, widths)
        req = {r["No."]: r["Requirement as written"] for r in matrix}
        for i, (no, who, text, by, note) in enumerate(written.get("items", []), 2):
            vals = [no, "contracting officer" if who == "contracting officer" else "the firm", text, by,
                    req.get(no, ""), note]
            for j, v in enumerate(vals, 1):
                _put(q, i, j, v).alignment = wrap
            q.row_dimensions[i].height = row_height(vals, widths)
        last = len(written.get("items", [])) + 3
        _put(q, last, 1, "Note").font = bold
        _put(q, last, 3, "Drafts. A model wrote these from the quoted rows only, not the whole solicitation: read the "
                         "solicitation and its attachments before sending a question to the contracting "
                         "officer.").alignment = wrap
        q.row_dimensions[last].height = row_height(["x" * 160], [70])

    src = wb.create_sheet("Sources")
    header(src, ["File", "SHA-256", "Bytes"], [70, 68, 12])
    n = 2
    for e in manifest.get("files") or []:
        if e.get("file"):
            for c, v in enumerate((e["file"], e.get("sha256", ""), e.get("bytes", "")), 1):
                _put(src, n, c, v)
            n += 1
    desc = manifest.get("description") or {}
    if desc.get("status") == 200 and desc.get("date"):
        read = f"read from the SAM.gov API on {desc['date']}"
    else:
        read = "read from the SAM.gov API (the manifest records no date)" if description_saved else "not read"
    info = [("Description", read),
            ("Notice on SAM.gov", record.get("uiLink") or "-"),
            ("Amendments", "the files attached to the notice when it was read (listed above), amendments among them "
                           "when SAM.gov attaches them; later changes are not followed: see the notice's history on "
                           "SAM.gov"),
            ("Checker version", "; ".join(f"{a} {b}" for a, b in (versions or {}).items()) or "-")]
    for label, v in info:
        n += 1
        _put(src, n, 1, label).font = bold
        _put(src, n, 2, v)
    for ws in wb.worksheets:                              # printed: landscape, as wide as one page
        ws.page_setup.orientation = "landscape"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    wb.save(path)
