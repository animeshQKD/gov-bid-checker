r"""
passages.py - Phase 1: a notice's text as passages that each know their file, page and heading.

    from passages import notice_passages
    for p in notice_passages(r"documents\afbb742bf8644ffb8343434124eb3965"):
        p.id, p.file, p.where, p.heading, p.text      # "P12", "10_36C25727Q0027.pdf", "pp. 3-4",
                                                     # "SECTION L > 52.212-1 INSTRUCTIONS TO OFFERORS"

A passage starts at each heading and is cut again when it passes MAX_CHARS characters (the heading is kept).
Its text is the files' own lines, unchanged, so a quote taken from it can be checked against the file.
Headings found (round 2's development solicitations, 2026-12-17):
  * a section of the uniform contract format: "SECTION L - INSTRUCTIONS", "Section C – Description",
    "PART IV" (level 1);
  * a clause or provision by number: FAR 52.xxx-x, DFARS 252.xxx-xxxx, and the agencies' supplements
    (VAAR 852, NASA 1852, and others: digits, a point, three digits, a hyphen), with its title
    ("52.212-1 INSTRUCTIONS TO OFFERORS—COMMERCIAL PRODUCTS..." or "52.219-6 Notice of Total Small
    Business Set-Aside (NOV 2020)") (level 2); a check box before it (☐/☒) is kept in the text;
  * a numbered paragraph heading: "C.1 SCOPE", "1.2 Background", "L.4. VOLUME III - PAST PERFORMANCE",
    "4.1.2 Provide two (2) licensed..." only when short and not ending as a sentence (level 2 and below,
    by the depth of its number);
  * the paragraphs of a combined synopsis/solicitation when it numbers them as FAR 12.603's format does:
    "(i) This is a combined synopsis/solicitation", then (ii), (iii)... only in that order, so that the
    (i), (ii) inside a clause are not taken for them (level 2). None of round 2's development synopses
    numbers its paragraphs; they are prose.
Not headings (round 2's development documents): a line of a list of clauses incorporated by reference
("52.224-1 PRIVACY ACT NOTIFICATION      APR 1984": a date after a wide gap, or dot leaders); a bare
number before anything but capitals ("24 Jan 2027", a name in a list of contacts, a wrapped sentence).
A table-of-contents line ("C.5 VAAR 852.228-71 INDEMNIFICATION ... 35", dots and a page number) is text,
not a heading, and so is a line whose NEXT line ends so (a contents entry wrapped onto two lines).
Added 2026-12-17 (zip18), from development notices 1 and 2 of round 2:
  * a page of a standard form (a page that names "STANDARD FORM 30", "STANDARD FORM 1449"...) is under the
    heading "STANDARD FORM 30" and its numbered block labels ("11. THIS ITEM ONLY APPLIES TO AMENDMENTS OF
    SOLICITATIONS", "1. REQUISITION NO.") are text, not headings; the next page that is not a form page
    starts with no heading;
  * a numbered paragraph heading in title case, with a point after the number: "3. Scope of Services",
    "8A. Semi-Annual Third-Party Inspections"; but not when the line before or after it is also such a
    line (a numbered list of names or attachments: "1. Justin Example", "2. Jane Example"), nor a label with "|" (a table row) or a gap of 3 spaces
    or more (form layout, also for a heading in capitals);
  * a clause after a paragraph number or after FAR/DFARS/VAAR/HSAR: "E.5 52.240-90 SECURITY PROHIBITIONS
    AND EXCLUSIONS ...", "FAR 52.204-24 Representation Regarding Certain Telecommunications ..."; but a
    clause line next to another clause line is a line of a list of clauses ("FAR 52.224-1     PRIVACY ACT
    NOTIFICATION (APR 1984)" in round 2's development notice 14), not a heading, nor is a clause line with
    a gap of 3 spaces or more after its number;
  * a combined synopsis whose first paragraph is not numbered ("This is a combined synopsis/solicitation
    ...", then "(ii) Solicitation Title ..."): that first paragraph counts as (i).
Added 2026-12-18: a gap of 3 spaces or more, or a "|", inside any numbered heading's label makes it text (a
table row: "1.4.10 Identification    Return within 14 days ..."); a numbered clause heading may end with a
comma, its title wrapped onto the next line ("C.18 52.219-27 NOTICE OF SET-ASIDE FOR, OR SOLE-SOURCE AWARD
TO,"); a numbered label of more than 10 words, neither in capitals nor in title case, is a sentence wrapped at
the line end, not a heading ("1.3 The on-site representative is responsible for ensuring that catered food
items conform"), unless it starts with a short label ended by ":" or "." ("5.6 Task 6, EXEVAL Ambulance
Support Services: Provide 2 ..."), which is then the heading.
Changed 2026-12-18 (zip24): a page counts as a form page only if it also bears a form's printed marks ("(REV.",
"AUTHORIZED FOR LOCAL REPRODUCTION", "PREVIOUS EDITION", "COMPUTER GENERATED", "Prescribed by GSA"): round 2's
development notice 20 names "Standard Form 312" in the text of a provision, which made its page a form page.
Each passage also has a "quotable" text: its lines without the page furniture of its file (a "Page 2 of 3"
line, or a line found on 3 or more pages of the file, such as a running header; since 2026-12-18 the digits of
a line do not count, so "2 Dec 2026  PWS 5999015994736FD  2/10" on page 2 and "... 3/10" on page 3 are one
footer). criteria.py checks a quote
against it when the quote is not in the passage's own lines, because the model leaves furniture out.
"""
import re
from dataclasses import dataclass

import extract

MAX_CHARS = 1500
_TOC = re.compile(r"(\.\s?){4,}\s*\d{1,3}\s*$")
_SECTION = re.compile(r"^\s*(?:SECTION|Section)\s+([A-M])\b\s*(?:[-–—:.]\s*)?(.{0,90})$")
_PART = re.compile(r"^\s*PART\s+([IVX]{1,4})\b\s*(?:[-–—:.]\s*)?(.{0,90})$")
_CLAUSE = re.compile(r"^\s*[☐☒]?\s*(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?((?:52|\d{3,4})\.\d{3}-\d{1,4})\s*(?:[-–—:]\s*)?"
                     r"([A-Z(][^\n]{3,160})$")
_NUMBERED = re.compile(r"^\s*((?:[A-M]\.)?\d{1,2}[A-Za-z]?(?:\.\d{1,2}){0,3})(\.?)\s+"
                       r"([A-Z][^\n]{1,90}|(?:52|\d{3,4})\.\d{3}-\d{1,4}\s[^\n]{1,90})$")
_FORM = re.compile(r"STANDARD FORM\s*(\d{2,4})[A-Z]?\b", re.I)
_FORM_MARK = re.compile(r"\(REV\.|AUTHORIZED FOR LOCAL REPRODUCTION|PREVIOUS EDITION|COMPUTER GENERATED|"
                        r"Prescribed by GSA", re.I)    # the printed marks of a form, not a mention of one in prose
_SYNOPSIS_START = re.compile(r"^\s*This is a combined synopsis/solicitation", re.I)
_PAGE_LINE = re.compile(r"^\s*(?:Page\s+\d+\s+of\s+\d+|-\s*\d{1,3}\s*-)\s*$", re.I)
_SYNOPSIS = re.compile(r"^\s*\(((?:i|ii|iii|iv|v|vi|vii|viii|ix|x|xi|xii|xiii|xiv|xv|xvi|xvii))\)\s+(\S.*)$")
_SENTENCE_END = re.compile(r"[.;,]\s*$")
_REFERENCE = re.compile(r"\s{2,}(?:\(?[A-Z][A-Za-z]{2}\.?\s+\d{4}\)?|\d{4}-\d{2})\s*(?:\(FAR.*)?$|\.{4,}")
_END = re.compile(r"^\s*\(end of (?:the )?(?:provision|clause|addendum)s?\)\s*$", re.I)   # "(End of provision)"
_CLAUSE_LABEL = re.compile(r"^(?:[A-M]\.\d{1,2}\s+)?(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?(?:52|\d{3,4})\.\d{3}-\d")
_DATED = re.compile(r"\s{2,}(?:\(?[A-Z][A-Za-z]{2}\.?\s+\d{4}\)?|\d{4}-\d{2})\s*(?:\(FAR.*)?$")   # "   OCT 2022"
_MONTH = re.compile(r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b", re.I)
_ROMANS = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii"]


@dataclass
class Passage:
    id: str
    file: str
    where: str
    heading: str
    text: str
    quotable: str = ""          # the text without its file's page furniture (see above); "" = same as text


def _title_case(label):
    """'Scope of Services', 'Government-Furnished Information/Support': every word of 4 letters or more
    starts with a capital, at most 8 words."""
    words = re.findall(r"[A-Za-z][A-Za-z'’/&-]*", label)
    long_words = [w for w in words if len(w) >= 4]
    return bool(long_words) and len(words) <= 8 and all(w[0].isupper() for w in long_words)


def _title_numbered(line):
    """A bare-number line that would be a heading only by the title-case rule ("3. Scope of Services")."""
    m = _NUMBERED.match(line.strip())
    if not m or not re.fullmatch(r"\d{1,2}[A-Za-z]?", m.group(1)):
        return False
    letters = re.sub(r"[^A-Za-z]", "", m.group(3))
    return bool(m.group(2)) and not letters.isupper() and _title_case(m.group(3))


def _sentence(label):
    """A wrapped sentence that starts with a section reference ("Section L. If the quote schedule is not
    completed, the quote will be determined non-responsive,"), not a heading's name: it ends with a comma or
    semicolon, or runs past 12 words. Added 2026-12-25 (the app check of the Townshend Lake notice)."""
    label = (label or "").strip()
    return label.endswith((",", ";")) or len(label.split()) > 12


def heading_of(line, synopsis_next=None, form=False):
    """(level, label) when the line is a heading, else None. synopsis_next: the roman number that would be
    the next paragraph of a combined synopsis in this file (None until "(i) ... combined synopsis").
    form: the line is on a page of a standard form, whose numbered block labels are not headings."""
    s = line.strip()
    if not s:
        return None
    if _SYNOPSIS_START.match(s):            # a synopsis paragraph is one long line: before the length test
        return 2, "(i)"
    m = _SYNOPSIS.match(s)
    if m:
        if m.group(1) == "i" and re.search(r"combined synopsis", m.group(2), re.I):
            return 2, "(i)"
        if synopsis_next and m.group(1) == synopsis_next:
            name = re.match(r"([^:.;]{2,60}?)\s*:", m.group(2))      # "(iv) Set Aside : This is ..."
            return 2, f"({m.group(1)})" + (f" {name.group(1).strip()}" if name else "")
        return None
    if len(s) > 200 or _TOC.search(s):
        return None
    m = _SECTION.match(s)
    if m and (not m.group(2) or m.group(2)[:1].isupper()) and not _sentence(m.group(2)):
        return 1, f"SECTION {m.group(1)}" + (f" - {m.group(2).strip()}" if m.group(2) else "")
    m = _PART.match(s)
    if m and (not m.group(2) or m.group(2)[:1].isupper()) and not _sentence(m.group(2)):
        return 1, f"PART {m.group(1)}" + (f" - {m.group(2).strip()}" if m.group(2) else "")
    m = _CLAUSE.match(s)
    if m:
        if _REFERENCE.search(s) or re.search(r"\d\s{3,}[A-Z(]", s[:m.end(1) + 8]):
            return None                     # a line of a list of clauses incorporated by reference: text
        return 2, f"{m.group(1)} {m.group(2).strip()}"[:160]
    m = _NUMBERED.match(s)
    clause_title = bool(m) and bool(re.match(r"(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?(?:52|\d{3,4})\.\d{3}-\d", m.group(3)))
    if m and len(s) <= 100 and (not _SENTENCE_END.search(s) or (clause_title and s.endswith(","))):
        number, point, label = m.group(1), m.group(2), m.group(3).strip()
        if re.search(r"\S\s{3,}\S", label) or "|" in label:
            return None                     # form layout or a table row ("1.4.10 Identification    Return ...")
        if re.match(r"(?:52|\d{3,4})\.\d{3}-", label) and _REFERENCE.search(s):
            return None                     # "E.5 52.204-7 SYSTEM FOR AWARD ...   NOV 2025": a list line
        if re.fullmatch(r"\d{1,2}[A-Za-z]?", number):
            # a bare number heads a passage only in capitals ("1 ENVIRONMENTAL, SAFETY ...") or, with a point
            # after it, in title case ("3. Scope of Services"): in the development documents bare numbers
            # also started dates ("24 Jan 2027"), names in lists and wrapped sentences. On a form page the
            # numbered blocks ("11. THIS ITEM ONLY APPLIES TO AMENDMENTS") are never headings.
            if form:
                return None
            letters = re.sub(r"[^A-Za-z]", "", label)
            if int(re.match(r"\d+", number).group(0)) > 60 or _MONTH.match(label) or len(letters) < 3:
                return None
            if not (letters.isupper() or (point and _title_case(label))):
                return None
        words = label.split()
        if len(words) > 10 and not re.sub(r"[^A-Za-z]", "", label).isupper() and not _title_case(label):
            lead = re.match(r"(.{3,80}?)[:.]\s", label)     # "5.6 Task 6, EXEVAL Ambulance Support Services: ..."
            if not lead or len(lead.group(1).split()) > 10:
                return None                 # a numbered sentence wrapped at the line end, not a heading
            label = lead.group(1).strip()
        depth = number.count(".")
        return 2 + depth, f"{number} {label}"
    return None


def _furniture_key(line):
    """A line with its digits blanked: "2 Dec 2026  PWS 5999015994736FD  2/10" and "... 3/10" are one."""
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line).strip())


def _furniture(ft):
    """Lines that are page furniture in this file: "Page 2 of 3", or a line found on 3 or more pages, its
    digits aside (a running footer with the page number in it)."""
    pages = {}
    for block in ft.blocks:
        for line in block.text.split("\n"):
            t = re.sub(r"\s+", " ", line).strip()
            if 3 <= len(t) <= 120 and re.search(r"[A-Za-z]", t):
                pages.setdefault(_furniture_key(t), set()).add(block.where)
    return {t for t, where in pages.items() if len(where) >= 3}


def _quotable(lines, furniture):
    return "\n".join(l for l in lines if not _PAGE_LINE.match(l) and _furniture_key(l) not in furniture)


def file_passages(ft, start=1):
    """Passages of one read file (extract.FileText); ids P<start>, P<start+1>, ..."""
    out, path, synopsis_next = [], {}, None
    buf, first_where, last_where, size = [], None, None, 0
    furniture = _furniture(ft)
    page_text = {}
    for block in ft.blocks:
        page_text[block.where] = page_text.get(block.where, "") + "\n" + block.text
    form_label = {w: f"STANDARD FORM {m.group(1)}" for w, t in page_text.items() for m in [_FORM.search(t)]
                  if m and _FORM_MARK.search(t)}
    lines = [(block.where, line) for block in ft.blocks for line in block.text.split("\n")]

    def flush():
        nonlocal buf, first_where, last_where, size
        if buf and "".join(buf).strip():
            where = first_where if first_where == last_where else _join_where(first_where, last_where)
            heading = " > ".join(path[k] for k in sorted(path))
            q = _quotable(buf, furniture)
            out.append(Passage(f"P{start + len(out)}", ft.name, where, heading, "\n".join(buf),
                               "" if q == "\n".join(buf) else q))
        buf, first_where, last_where, size = [], None, None, 0

    prev_where = None
    for i, (where, line) in enumerate(lines):
        if where != prev_where:                      # a new page (or block): a standard form's heading
            label, old = form_label.get(where), form_label.get(prev_where)
            if label and path.get(1) != label and not (old == label and path.get(1) != old):
                flush()
                path.clear()
                path[1] = label
            elif not label and old and path.get(1) == old:
                flush()
                path.clear()
            prev_where = where
        h = heading_of(line, synopsis_next, form=where in form_label)
        if h:
            nxt = next((l for _, l in lines[i + 1:i + 4] if l.strip()), "")
            prv = next((l for _, l in reversed(lines[max(0, i - 3):i]) if l.strip()), "")
            if _TOC.search(nxt.strip()) and not heading_of(nxt, synopsis_next):
                h = None                             # a contents entry wrapped onto two lines
            elif _title_numbered(line) and (_title_numbered(nxt) or _title_numbered(prv)):
                h = None                             # a numbered list ("1. Justin Example", "2. ..."), not headings
            elif _CLAUSE.match(line.strip()) and (_CLAUSE.match(nxt.strip()) or _CLAUSE.match(prv.strip())):
                h = None                             # a list of clauses, one a line, not their full text
        if not h and where not in form_label:
            h = _dated_clause(line, [l for _, l in lines[i + 1:i + 9] if l.strip()][:4])
        if h:
            flush()
            level, label = h
            r = re.match(r"\(([ivx]+)\)", label)
            if level == 2 and r and r.group(1) in _ROMANS:
                k = _ROMANS.index(r.group(1))
                synopsis_next = _ROMANS[k + 1] if k + 1 < len(_ROMANS) else None
            for k in [k for k in path if k >= level]:
                del path[k]
            if _CLAUSE_LABEL.match(label):              # a clause never sits inside another clause
                inner = [k for k in sorted(path) if k >= 2 and _CLAUSE_LABEL.match(path[k])]
                for k in [k for k in path if inner and k >= inner[0]]:
                    del path[k]
            path[level] = label
        elif size + len(line) > MAX_CHARS and buf:
            flush()
        if first_where is None:
            first_where = where
        last_where = where
        buf.append(line)
        size += len(line) + 1
        if _END.match(line):
            # "(End of provision)": the clause's heading stops here; what follows is under the section
            # again (round 2's notice 11: "5652.204-9006 ..." carried over 24 passages, notice 18's
            # "52.222-52 ..." over the next provisions, notice 20's "52.204-7 ..." over Section L's pricing).
            flush()
            ends = [k for k in sorted(path) if k >= 2 and _CLAUSE_LABEL.match(path[k])]
            if ends:
                for k in [k for k in path if k >= ends[-1]]:
                    del path[k]
    flush()
    return out


def _dated_clause(line, following):
    """(2, label) for a clause's title line that ends with its date ("52.225-2 Buy American Certificate
    OCT 2022") when its text follows: a line starting "(a)" comes within the next 4 non-blank lines, before
    any other clause line. Such a line in a list of clauses (the next line another clause) stays text."""
    s = line.strip()
    m, d = _CLAUSE.match(s), _DATED.search(s)
    if not m or not d or _TOC.search(s):
        return None
    for nxt in following:
        if _CLAUSE.match(nxt.strip()) or heading_of(nxt):
            return None                     # another clause or a heading comes first: a list's last line
        if re.match(r"\s*\(a\)", nxt):
            title = re.match(r"\s*[☐☒]?\s*(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?\S+\s*(?:[-–—:]\s*)?(.*)", s[:d.start()])
            title = re.split(r"\s{3,}", title.group(1).strip())[0]       # a table's other columns left out
            return (2, f"{m.group(1)} {title}"[:160]) if len(title) > 3 else None
    return None


def _join_where(a, b):
    """'p. 3' + 'p. 4' -> 'pp. 3-4'; 'paragraphs 130-141' + 'paragraphs 142-147' -> 'paragraphs 130-147'."""
    ma = re.match(r"(p\.|pp\.|paragraphs?|lines?) (\d+)", a or "")
    mb = re.match(r"(p\.|pp\.|paragraphs?|lines?) (?:\d+-)?(\d+)", b or "")
    if ma and mb:
        word = "pp." if ma.group(1).startswith("p") and not ma.group(1).startswith("para") else (
            "paragraphs" if ma.group(1).startswith("para") else "lines")
        if word != "pp." and not mb.group(1).startswith(word[:4]):
            return f"{a} to {b}"
        return f"{word} {ma.group(2)}-{mb.group(2)}"
    return f"{a} to {b}"


def notice_passages(folder, use_ocr=False):
    """Every passage of a notice, ids P1, P2, ... across its files (the description first)."""
    out = []
    for ft in extract.read_notice(folder, use_ocr):
        if ft.status == "read":
            out += file_passages(ft, start=len(out) + 1)
    return out
