"""
criteria.py - Phase 2: the eligibility criteria of a US solicitation, proposed by the model and checked by
code before they are kept (DECISIONS.md, D4, D6, D13). Adapted from project 5's llm_criteria.py
(2026-12-08f): its quote check, batching, reply parsing and merging are kept; its GeM rules are replaced.

  1. code rows: what the notice's own record says (notice.py): the set-aside code with the API's own
     description, and the NAICS codes; code never interprets them;
  2. candidates: the passages (passages.py) that may hold a criterion (CANDIDATE words), leaving out wage
     determinations (pay rates, never eligibility);
  3. the model fills the criterion form (answers.COLUMNS) for each condition it finds, copying the words;
  4. code keeps a row only if its quoted words are in the passage it names (a "..." may join parts, in
     order), a threshold only if its number is in the quoted words, a kind, unit or scale only if listed;
     the quote is also looked for in the passage without its page furniture ("Page 2 of 3", running
     headers), and in the passage joined to the next passage of the same file (a sentence cut where the
     passage was cut); every row dropped is kept in the report, with why, for development;
  5. rows that state one condition twice are one row, the other place in Notes: alike words (or the same
     first 60 characters), the same clause number, the same threshold; the statements of one
     representation provision (the same clause in the quote or in the heading: 52.240-90 (c), (d), (e)...)
     are one row; a line that only names a clause ("52.204-7 System for Award Management") joins a row of
     the same kind (registration, set-aside, size standard) that states the condition in words. Added
     2026-12-17c: alike words merge whatever their kinds; a disclosure that a representation asks for (a
     submission requirement under the same provision) joins it; two set-aside sentences of one clause merge;
     a quote not in the passage named but in exactly one other passage of the batch is kept there ("moved");
     non-breaking hyphens, figure dashes and minus signs count as hyphens, soft hyphens as nothing.
     Added 2026-12-17d: check boxes (☐ ☒ □ ...) count as spaces, because the model leaves them out of quotes;
     a hyphen at the end of a line before a small letter joins the two lines ("resource-\ncenter");
     the rows moved to another passage are listed in the report, as the dropped ones are.
     Added 2026-12-18a: a line that only names a clause, of a kind other than set-aside, size standard or
     registration, is dropped ("only names a clause"); the items of FAR 52.212-1(b)'s standard list of what an
     offer must show are one row; a representation and its disclosure merge in either order, the
     representation kept; a form's "LABEL: value" quote is kept as "LABEL: ... value" when the value is within
     500 characters after the label (a PDF of a form puts boxes between them); a unit the quote does not
     show ("employees" for "Size Standard is 1250") is left out, with a note; DFARS numbers such as
     252.204-7016 are no longer hidden as phone numbers.
     Added 2026-12-18b: a hyphen at a line end joins the lines before a capital too ("SUB-\nCONTRACTORS");
     a part of a quote with "..." may be a form's "LABEL: value" with boxes between ("NAICS: 238220 ...
     SIZE STANDARD: $19 Million"); a heading naming instructions, evaluation, an addendum or terms and
     conditions (52.212-1, 52.212-2, 52.212-4) is not a provision whose parts are grouped.
     Added 2026-12-18c: text is NFKC-normalised before quotes are compared (ligatures such as "ﬁ" in
     "afﬁrmation"); a form's label may be 70 characters long ("NORTH AMERICAN INDUSTRY CLASSIFICATION
     STANDARD (NAICS):"); a threshold the quote calls a maximum ("up to three (3)") is left out, with a note;
     thresholds compare with their scale ("$16.5 million" = "USD 16,500,000.00"); the parts of a provision
     group only when their passages are at most 4 apart in one file, or their quotes name the same clause;
     merging repeats until nothing more merges; a general warning ("Failure of the Offeror to furnish a
     certification ... may render the Offeror nonresponsible") is dropped ("a general warning"); a form's
     label may be split over lines with other boxes between, its words in order, each within 200 characters
     of the one before.
     Added 2026-12-18d: a quote may also be found in the text read column by column (a table whose columns
     a PDF reader joined line by line, such as a two-column Q&A); a note or documents line not written in
     English (one note of notice 20 was in Chinese) is left out, with a note; a number of years or months that
     is the period in the quote ("within the last five (5) years") is not a threshold.
Notes and Documents asked are the model's words, not checked by code (D13): development output only.

    extract(passages, facts, model) -> (rows, report)
"""
import json
import os
import re

import answers
from passages import _join_where

FILES_VERSION = "2026-12-19b"
HOW_MODEL = "model: quote checked by code"
HOW_CODE = "code: the notice's own record"
BATCH_CHARS = 8_000
MAX_TOKENS = 12_000          # project 5: DeepSeek's reasoning counts against the reply; 4,096 cut replies off
CANDIDATE = re.compile(
    r"eligib|qualif|set[- ]?aside|small business|service[- ]disabled|\bSDVOSB|\bVOSB|HUBZone|\b8\(a\)|"
    r"women[- ]owned|\bWOSB|\bEDWOSB|size standard|\bNAICS|registered|registration|System for Award Management|"
    r"\bSAM\b|licen[cs]|certif|accredit|\bISO\s?\d|\bCMMC|authori[sz]ed\s+(?:dealer|reseller|distributor|"
    r"repair|service)|\bOEM\b|Part 145|past performance|experience|reference|key personnel|resume|clearance|"
    r"background (?:check|investigation)|insurance|\bbond|located within|within \d+ (?:miles|minutes)|"
    r"limitation[s]? on subcontracting|52\.219-|52\.204-7|52\.209-|852\.219-|non-?responsive|"
    r"responsib(?:le|ility) (?:prospective|contractor)|representation|technically\s+(?:un)?acceptable|"
    r"capability statement", re.I)
WAGE = re.compile(r"wage determination|WD\s?\d{4}-\d{4}|wage rate", re.I)

SYSTEM = f"""You read US federal solicitations for services (SAM.gov notices, their attachments and
amendments) and list the ELIGIBILITY CRITERIA: the conditions an offeror must meet to be allowed to submit a
quote or proposal, to be found technically acceptable, or to receive the award. Examples: a set-aside (total
small business, SDVOSB, 8(a), HUBZone, WOSB) and verification of that status; a NAICS code with its size
standard; active registration in SAM.gov; a state or professional licence; a certification (FAA Part 145,
ISO, CMMC); being an authorised dealer, reseller, distributor or repair centre of a named manufacturer;
past performance (how many references, how recent, how similar, how large); years of experience of the firm;
qualifications of key personnel (a role with years of experience, a licence, a clearance); a facility or
security clearance; an office or facility within a distance; insurance or bonding when proof is required with
the quote; a representation or certificate the offeror must sign (FAR 52.212-3, 52.209-5, the VA's
limitation-on-subcontracting certificate); a form whose absence makes a quote non-responsive.
NOT criteria:
- duties after the award (performance, reporting, invoicing, wage rates, keeping insurance during the
  contract, safety plans to deliver later), payment terms, the delivery schedule, the scope of work;
- what the contractor's staff must do or show during the work (escorts, site access, badges, training
  certificates, certificates "upon request", insurance certificates sent after the award), and rules for
  the contractor's subcontractors;
- the details a representation asks the offeror to disclose only if it answers "does" or "will": they
  belong to that representation, which is the criterion;
- how quotes are evaluated or ranked (price, best value, lowest price technically acceptable), except a
  minimum the quote must meet to be acceptable;
- instructions on formatting, page limits, file types, how long the quote stays valid, where and when to
  send the quote;
- a general warning that an incomplete offer, or one that fails a requirement, will be rejected: it is not
  a criterion by itself (the requirement it refers to is);
- conditions on the Government.
The standard list of what every offer must show (FAR 52.212-1(b): "Submit signed and dated offers", the
solicitation number, the offeror's name, address and telephone number, its UEI, ...) is ONE criterion: quote
its first item only.
A place where the work, venue or office must be ("within 20 miles of ...") IS a criterion (location).
A line that only names a clause (a clause list, "52.204-7 System for Award Management") is a criterion
only when its title states a set-aside, a size standard or SAM registration (for example "52.219-6 Notice of
Total Small Business Set-Aside"): quote that line. A line naming any other clause or a representation is not
a criterion; the representation's own text, when the documents give it, is.
A line of a table of contents (a title followed by dots and a page number) is never a criterion.
A requirement on a standard form (for example the acknowledgment of an amendment in block 11 of an SF 30)
is one criterion however many amendments repeat it.
"notes" and "documents" hold only what the passage itself says. Never explain what a clause or a law
requires from your own knowledge: if the passage only names a clause, leave "notes" empty.

Answer with JSON only: {{"criteria": [ ... ]}}, one object per criterion, with these keys:
  "passage": the id of the passage it is in (as given in square brackets)
  "kind": one of {json.dumps(answers.KINDS)}
  "requirement": the words of the passage that state it, COPIED EXACTLY (same spelling, same numbers, same
                 hyphens; never add a word such as "FAR"); you may leave out words in the middle only with
                 "..."
  "threshold": the number only ("22.0" for "$22.0 million", "3" for "three (3) references"), or ""
  "unit": one of {json.dumps(answers.UNITS)} or ""
  "scale": "million", "thousand", "billion" when the number is written so, or ""
  "period": e.g. "within the past 5 years", "at the time of quote submission", or ""
  "mandatory": "Yes" or "No"
  "documents": what the passage says the offeror must submit to show it, or ""
  "notes": what else the passage says that is needed to read it right, or "" (in English)
List nothing that is not in the passages. If there is no criterion, answer {{"criteria": []}}."""


# ---------------------------------------------------------------- the quote and number checks (project 5)
def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKC", s)          # ligatures: "afﬁrmation" -> "affirmation", "Ofﬁcer"
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("…", "...").replace("\u00a0", " ")
    for dash in ("\u2010", "\u2011", "\u2012", "\u2212"):       # hyphen, non-breaking hyphen, figure dash, minus
        s = s.replace(dash, "-")
    s = s.replace("\u00ad", "")                                   # soft hyphen
    s = re.sub("[☐☑☒□■▢]", " ", s)                                 # check boxes: the model leaves them out
    s = re.sub(r"(?<=[A-Za-z0-9])-\n\s*(?=[A-Za-z0-9])", "-", s)    # "resource-\ncenter", "(Deviation 2026-\nO0038)"
    s = re.sub(r"\s+", " ", s).strip().lower()
    return re.sub(r"(?<=[a-z])- (?=[a-z])", "-", s)                # "Management- Registration" (a wrapped title)


def quoted_in(requirement: str, text: str) -> bool:
    """Are the quoted words in the text, the parts around each "..." in order?"""
    hay = _norm(text)
    pos = 0
    parts = [p.strip(" .;,") for p in _norm(requirement).split("...")]
    parts = [p for p in parts if p]
    if not parts:
        return False
    for p in parts:
        i = hay.find(p, pos)
        if i < 0:
            return False
        pos = i + len(p)
    return True


def _numbers(text: str) -> set:
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)
            if re.fullmatch(r"[\d,]+(?:\.\d+)?", n)}


_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20}


def threshold_in(threshold: str, requirement: str) -> bool:
    """Is the threshold one of the numbers in the quoted words (digits, or a number word: "three")?"""
    t = re.sub(r"[,\s$]", "", threshold or "")
    if not t:
        return True
    try:
        value = float(t)
    except ValueError:
        return False
    words = {_WORDS[w] for w in re.findall(r"[a-z]+", requirement.lower()) if w in _WORDS}
    return value in _numbers(requirement) or value in words


# ---------------------------------------------------------------- sources and batches
def mask(text: str) -> str:
    """E-mail addresses and phone numbers hidden, for anything printed or logged (working rule 14)."""
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[e-mail]", text)
    def phone(m):            # "252.204-7016" is a DFARS clause, not a phone number: a point, then a hyphen
        return m.group(0) if re.fullmatch(r"\d{3}\.\d{3}-\d{4}", m.group(0)) else "[phone]"
    return re.sub(r"(?<![\d.])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)", phone, text)


def candidates(passages) -> list:
    return [p for p in passages if CANDIDATE.search(p.text) and not WAGE.search(p.file + " " + p.heading)
            and not WAGE.search(p.text[:300])]


def batches(items, limit=BATCH_CHARS) -> list:
    out, cur, size = [], [], 0
    for p in items:
        n = len(p.text) + 60
        if cur and size + n > limit:
            out.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += n
    if cur:
        out.append(cur)
    return out


def prompt(batch) -> str:
    lines = []
    for p in batch:
        where = f"{p.file}, {p.where}" + (f", under {p.heading}" if p.heading else "")
        lines.append(f"[{p.id}] ({where})\n{p.text}")
    return "Passages:\n\n" + "\n\n".join(lines)


def parse(reply: str) -> list:
    m = re.search(r"\{.*\}", reply or "", re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return []
    items = data.get("criteria", []) if isinstance(data, dict) else []
    return [x for x in items if isinstance(x, dict)]


# ---------------------------------------------------------------- rows
def _pick(value, allowed, default):
    v = str(value or "").strip()
    for a in allowed:
        if v.lower() == a.lower():
            return a
    return default


def code_rows(facts) -> list:
    """Rows from the notice's own record (notice.facts): its set-aside and its NAICS codes, as the API gives
    them. A notice that names no set-aside gets no set-aside row: no row is made from an absence."""
    rows = []
    if facts.get("set_aside_code"):
        rows.append({"Kind": "set-aside or socio-economic status",
                     "Requirement as written": f"typeOfSetAside: {facts['set_aside_code']}"
                     + (f" ({facts['set_aside_text']})" if facts.get("set_aside_text") else ""),
                     "File": "notice.json", "Place": "typeOfSetAside", "Heading": "", "Threshold": "", "Unit": "",
                     "Scale": "", "Period": "", "Mandatory": "Yes", "Documents asked": "", "Notes": "",
                     "How decided": HOW_CODE, "Source passage": ""})
    if facts.get("naics"):
        rows.append({"Kind": "size standard", "Requirement as written": "naicsCode: " + ", ".join(facts["naics"]),
                     "File": "notice.json", "Place": "naicsCode", "Heading": "", "Threshold": "", "Unit": "",
                     "Scale": "", "Period": "", "Mandatory": "Yes", "Documents asked": "",
                     "Notes": "the size standard itself is read from the documents, never looked up (D2)",
                     "How decided": HOW_CODE, "Source passage": ""})
    return rows


def _quotable(p):
    return getattr(p, "quotable", "") or p.text


def columns_text(text: str) -> str:
    """The text read column by column, for a table whose columns a PDF reader joined line by line ("HR/OE
    will need companies that     The solicitation and requirement documents" / "quote a commercial
    own the tool and ..."): each line is cut at gaps of 3 spaces or more, the pieces are grouped by where
    they start on the line (starts within 8 characters are one column), and the columns follow one another.
    Lines with no such gap belong to the first column."""
    pieces = []
    for n, line in enumerate(text.split("\n")):
        for m in re.finditer(r"\S(?:.*?\S)?(?=\s{3,}|\s*$)", line):
            pieces.append((m.start(), n, m.group(0)))
    starts = sorted({p[0] for p in pieces})
    groups = []
    for x in starts:
        if groups and x - groups[-1][-1] <= 8:
            groups[-1].append(x)
        else:
            groups.append([x])
    if len(groups) < 2:
        return text
    first = [g[0] for g in groups]
    col = lambda x: max(i for i, f in enumerate(first) if f <= x)
    out = []
    for i in range(len(first)):
        out.extend(t for x, n, t in sorted(pieces, key=lambda p: (p[1], p[0])) if col(x) == i)
    return "\n".join(out)


_LIST_DATE = re.compile(r"[ \t]{2,}(?:\(?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}\)?|"
                        r"\d{4}-\d{2})[ \t]*$", re.I | re.M)
_CLAUSE_START = re.compile(r"\W*(?:[A-M]\.\d{1,2}\s+)?(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?(?:52|\d{3,4})\.\d{3}-\d")


def list_text(text: str) -> str:
    """A clause list's text with its date column left out, so that a title wrapped past the date reads as one
    line again ("52.219-6   Notice of Total Small Business   2026-02" / "Set-Aside. (Deviation 2026-" /
    "O0038)"; "52.204-7  SYSTEM FOR AWARD MANAGEMENT—REGISTRATION   NOV 2025" / "(DEVIATION)")."""
    return _LIST_DATE.sub("", text)


def box_28_marked(text: str) -> bool:
    """SF 1449's block 28 ("CONTRACTOR IS REQUIRED TO SIGN THIS DOCUMENT AND RETURN ... COPIES") binds only
    when the contracting officer marks its box: the reader shows the mark as an X before "28."."""
    return bool(re.search(r"\bx\s*28\.\s*(?:the\s+)?contractor is required to sign", _norm(text)))


_NOT_LATIN = re.compile(r"[\u0400-\u04ff\u0590-\u06ff\u0900-\u0dff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_MAXIMUM = re.compile(r"\b(?:up to|no more than|not more than|maximum of|not to exceed|at most)\b", re.I)
_SCALE = {"": 1, "thousand": 1e3, "million": 1e6, "billion": 1e9}
_WARNING = re.compile(r"^(?:failure (?:of|to)|if an? (?:offeror|quoter|vendor) fails|offers? (?:that|which) "
                      r"(?:fail|do not))\b.*\b(?:may|will|shall)\b.*\b(?:render|result|be|receive|not be)\b", re.I)
_UNIT_WORDS = {"dollars": r"\$|dollar|\bUSD\b", "employees": r"employ", "years": r"\byears?\b",
               "months": r"\bmonths?\b", "percent": r"%|percent", "miles": r"\bmiles?\b"}


def form_label_value(req: str, text: str, gap: int = 500) -> bool:
    """A form's label and its value, which a PDF of a form puts apart ("SIZE STANDARD:" ... "$19 Million"
    with other boxes between): the quote is "LABEL: value", the label is in the text, and the value within
    `gap` characters after it."""
    if ":" not in req or "..." in req:
        return False
    label, value = (x.strip() for x in req.split(":", 1))
    if not (3 <= len(label) <= 70 and label.upper() == label and 1 <= len(value) <= 40):
        return False
    hay, l, v = _norm(text), _norm(label + ":"), _norm(value)
    found = _find_label(hay, l)
    while found:
        j = hay.find(v, found[1])
        if 0 <= j - found[1] <= gap:
            return True
        found = _find_label(hay, l, found[0] + 1)
    return False


def _find_label(hay: str, label: str, start: int = 0):
    """(start, end) of a form's label in normalised text, its words in order but perhaps split over lines
    with other boxes between ("NORTH AMERICAN ... INDUSTRY ... CLASSIFICATION ... STANDARD (NAICS):"), each
    word within 200 characters of the one before; None if absent."""
    i = hay.find(label, start)
    if i >= 0:
        return i, i + len(label)
    words = label.split()
    if len(words) < 2:
        return None
    first = hay.find(words[0], start)
    while first >= 0:
        end, ok = first + len(words[0]), True
        for w in words[1:]:
            j = hay.find(w, end)
            if j < 0 or j - end > 200:
                ok = False
                break
            end = j + len(w)
        if ok:
            return first, end
        first = hay.find(words[0], first + 1)
    return None


def quoted_in_form(req: str, text: str, gap: int = 500) -> bool:
    """quoted_in, where a part of the quote may also be a form's "LABEL: value" with boxes between
    ("NAICS: 238220 ... SIZE STANDARD: $19 Million"); used only when the quote has a "..."."""
    hay, pos = _norm(text), 0
    for part in [x.strip() for x in req.split("...") if x.strip(" .;,")]:
        n = _norm(part).strip(" .;,")
        i = hay.find(n, pos)
        if i >= 0:
            pos = i + len(n)
            continue
        if ":" not in part:
            return False
        label, value = (x.strip() for x in part.split(":", 1))
        if not (3 <= len(label) <= 70 and label.upper() == label and 1 <= len(value) <= 40):
            return False
        l, v = _norm(label + ":"), _norm(value).strip(" .;,")
        found = _find_label(hay, l, pos)
        j = hay.find(v, found[1]) if found else -1
        if not found or j < 0 or j - found[1] > gap:
            return False
        pos = j + len(v)
    return True


def to_row(item, p, nxt=None, prv=None) -> tuple:
    """(row, None) or (None, why it was dropped). nxt, prv: the next and the previous passage of the same
    file, or None."""
    req = str(item.get("requirement") or "").strip()
    where = p.where
    if not req:
        return None, "no quoted words"
    if not (quoted_in(req, p.text) or quoted_in(req, _quotable(p))):
        joined = _quotable(p) + ("\n" + _quotable(nxt) if nxt is not None else "")
        before = (_quotable(prv) + "\n" + _quotable(p)) if prv is not None else ""
        if nxt is not None and quoted_in(req, joined):
            where = p.where if p.where == nxt.where else _join_where(p.where, nxt.where)
        elif before and quoted_in(req, before):          # the quote starts at the end of the passage before
            where = p.where if p.where == prv.where else _join_where(prv.where, p.where)
        elif _CLAUSE_START.match(req) and (quoted_in(req, list_text(joined)) or quoted_in(req, list_text(
                p.text + ("\n" + nxt.text if nxt is not None else "")))):   # "(DEVIATION)" on 3 pages: not furniture here
            pass                                         # a line of a clause list, its title wrapped past the date
        elif quoted_in(req, columns_text(joined)):        # a table whose columns were read across the page
            if nxt is not None and not quoted_in(req, columns_text(_quotable(p))) and p.where != nxt.where:
                where = _join_where(p.where, nxt.where)
        elif "..." in req and quoted_in_form(req, joined):
            if nxt is not None and not quoted_in_form(req, _quotable(p)) and p.where != nxt.where:
                where = _join_where(p.where, nxt.where)
        elif form_label_value(req, joined):              # a form's label and its box, apart in the text
            if nxt is not None and not form_label_value(req, _quotable(p)) and p.where != nxt.where:
                where = _join_where(p.where, nxt.where)
            label, value = req.split(":", 1)
            req = f"{label.strip()}: ... {value.strip()}"
        else:
            return None, "quoted words not in the passage"
    if re.search(r"contractor is required to sign this document", _norm(req)) and not box_28_marked(
            p.text + ("\n" + nxt.text if nxt is not None else "")):
        return None, "SF 1449 block 28 is not marked"
    notes = str(item.get("notes") or "").strip()
    docs = str(item.get("documents") or "").strip()
    if _NOT_LATIN.search(notes + docs):                  # the model wrote a note in another language
        notes = "the model's note was not in English and is left out"
        docs = "" if _NOT_LATIN.search(docs) else docs
    thr = re.sub(r"[,\s$]", "", str(item.get("threshold") or ""))
    if thr and (not re.fullmatch(r"\d+(?:\.\d+)?", thr) or not threshold_in(thr, req)):
        notes = "; ".join(x for x in (notes, f"the model's threshold '{thr}' is not in the quoted words") if x)
        thr = ""
    if thr and _MAXIMUM.search(req) and re.search(r"(?:up to|no more than|not more than|maximum of|not to "
                                                  r"exceed|at most)\s+(?:[a-z-]+\s+)?\(?\$?" + re.escape(thr.split(".")[0]), req, re.I):
        notes = "; ".join(x for x in (notes, f"{thr} is a maximum in the quoted words, not a minimum") if x)
        thr = ""
    unit = _pick(item.get("unit"), answers.UNITS, "") if thr else ""
    if unit in ("years", "months") and re.search(r"\b(?:within|in) (?:the )?(?:last|past|preceding)\s+(?:[a-z-]+\s+)?"
                                                 r"\(?" + re.escape(thr.split(".")[0]) + r"\b", req, re.I):
        notes = "; ".join(x for x in (notes, f"{thr} {unit} is the period in the quoted words, not a threshold") if x)
        thr, unit = "", ""
    if unit and not re.search(_UNIT_WORDS.get(unit, "."), req, re.I):
        notes = "; ".join(x for x in (notes, f"the model's unit '{unit}' is not in the quoted words") if x)
        unit = ""
    scale = _pick(item.get("scale"), answers.CHOICES["Scale"], "") if thr else ""
    if scale and scale not in req.lower() and not re.search(rf"\d\s*{scale[0]}\b", req, re.I):
        notes = "; ".join(x for x in (notes, f"the model's scale '{scale}' is not in the quoted words") if x)
        scale = ""
    kind = _pick(item.get("kind"), answers.KINDS, "other")
    if thr and kind == "representation or certificate to sign":
        # "If the Offeror is proposing a total contract price that will exceed $7 million": a representation's
        # number says when it applies, not what the firm must reach
        notes = "; ".join(x for x in (notes, f"{thr}{' ' + scale if scale else ''} says when the representation "
                                             f"applies, not a threshold") if x)
        thr, unit, scale = "", "", ""
    row = {"Kind": kind, "Requirement as written": req,
           "File": p.file, "Place": where, "Heading": p.heading, "Threshold": thr, "Unit": unit, "Scale": scale,
           "Period": str(item.get("period") or "").strip(),
           "Mandatory": _pick(item.get("mandatory"), ["Yes", "No"], "Yes"),
           "Documents asked": docs, "Notes": notes, "How decided": HOW_MODEL,
           "Source passage": p.id}
    return row, None


def _core(text: str) -> str:
    t = _norm(text)
    t = re.sub(r"^(?:[☐☒]\s*)?(?:[a-m]\.)?(?:\d{1,2}(?:\.\d{1,2}){0,3}\.?|[a-z]\)|\([a-z0-9]+\))\s+", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _alike(a: str, b: str) -> bool:
    import difflib
    ca, cb = _core(a), _core(b)
    if not ca or not cb:
        return False
    if ca == cb or (min(len(ca), len(cb)) >= 20 and (ca in cb or cb in ca)):
        return True
    if len(os.path.commonprefix([ca, cb])) >= 60:        # one quote shortened with "..." after the start
        return True
    return difflib.SequenceMatcher(None, ca, cb).ratio() >= 0.85


_CLAUSE_NO = re.compile(r"\b((?:52|\d{3,4})\.\d{3}-\d{1,4})\b")
_VERB = re.compile(r"\b(?:shall|must|will|is|are|be|represents?|certif(?:y|ies)|agrees?|requires?|required|"
                   r"provides?|submit|complete|comply|acknowledge|maintain|have|has)\b", re.I)
_TITLE_ONLY_KINDS = ("registration", "set-aside or socio-economic status", "size standard")


def _clause(text: str):
    m = _CLAUSE_NO.search(text or "")
    return m.group(1) if m else None


def _heading_clause(heading: str):
    """The clause the passage is IN: the last part of its heading starts with the clause's number
    ("E.5 52.240-90 SECURITY ...", "C.9 VAAR 852.219-75 ..."), not "E.2 ADDENDUM to FAR 52.212-1"."""
    last = (heading or "").split(" > ")[-1]
    if re.search(r"INSTRUCTIONS|EVALUATION|ADDENDUM|TERMS AND CONDITIONS", last, re.I):
        return None                         # 52.212-1, 52.212-2, 52.212-4: not a provision to sign
    m = re.match(r"(?:[A-M]\.\d{1,2}\s+)?(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?((?:52|\d{3,4})\.\d{3}-\d{1,4})\b", last)
    return m.group(1) if m else None


def title_only(row) -> bool:
    """A model row whose quote only names a clause ("52.204-7 System for Award Management (Nov 2024)",
    "SYSTEM FOR AWARD MANAGEMENT—MAINTENANCE"): no verb, no threshold."""
    if row.get("How decided") != HOW_MODEL or row.get("Threshold"):
        return False
    return not _VERB.search(row["Requirement as written"])


_OFFER_LIST = re.compile(
    r"^(?:\(?\d{1,2}\)\s*)?(?:submit signed and dated (?:offers|quotes|quotations)|the solicitation number|"
    r"the (?:time specified in the solicitation for receipt|name, address,? (?:and )?telephone number)|"
    r"the (?:offeror|quoter)'s unique entity identifier|information necessary to evaluate the factors|"
    r"responses to provisions that require|a statement specifying the extent of agreement|"
    r"a technical description of the items being offered|terms of any express(?:ed)? warranty|"
    r"price and any discount terms|\"?remit to\"? address)")


def offer_list_item(row) -> bool:
    """A model row that is one item of FAR 52.212-1(b)'s standard list of what an offer must show."""
    return row.get("How decided") == HOW_MODEL and bool(_OFFER_LIST.match(_norm(row["Requirement as written"])))


def title_line(row) -> bool:
    """A model row that only names a clause: its quote starts with a clause number (after a paragraph number
    such as "E.5"), is at most 220 characters and has no "shall", "must", "will", "represents" or
    "certifies" ("52.203-18 Prohibition on Contracting with Entities that Require ..."); not a set-aside,
    size standard or registration line, which merge instead (D13)."""
    req = row["Requirement as written"]
    if row.get("How decided") != HOW_MODEL or row["Kind"] in _TITLE_ONLY_KINDS or not _CLAUSE_NO.search(req):
        return False
    starts = re.match(r"\W*(?:[A-M]\.\d{1,2}\s+)?(?:(?:FAR|DFARS|VAAR|HSAR)\s+)?(?:52|\d{3,4})\.\d{3}-\d{1,4}\b", req)
    return bool(starts) and len(req) <= 220 and not re.search(r"\b(?:shall|must|will|represents|certifies)\b", req)


def _near(a, b, gap: int = 4) -> bool:
    """Two rows from passages of one file at most `gap` passages apart: the parts of one provision, not two
    statements that a heading carried on for pages (round 2's notice 11: "5652.204-9006 ..." over 24
    passages)."""
    if a.get("File") != b.get("File"):
        return False
    try:
        ia, ib = int(str(a.get("Source passage", ""))[1:]), int(str(b.get("Source passage", ""))[1:])
    except ValueError:
        return False
    return abs(ia - ib) <= gap


def same(a, b):
    """One condition stated twice: the reason ("words", "clause", "provision", "title", "threshold"), or None.
    Two model rows with alike words, whatever their kinds; a representation and a submission requirement in the
    same provision (the disclosure it asks for: 52.204-24 (e), 52.240-90's 72-hour disclosure). Otherwise only
    rows of the same kind: alike words; the same clause number in both quotes; two statements of one
    representation provision (its number in the quote or in the heading); two set-aside sentences in one
    clause; a line that only names a clause beside a row of the same kind (registration, set-aside, size
    standard); or the same threshold, unit and scale."""
    if (a.get("How decided") == HOW_MODEL and b.get("How decided") == HOW_MODEL
            and _alike(a["Requirement as written"], b["Requirement as written"])):
        return "words"                                   # the same words, even under two kinds
    ha, hb = _heading_clause(a.get("Heading", "")), _heading_clause(b.get("Heading", ""))
    rep, sub = "representation or certificate to sign", "submission requirement"
    if ha and ha == hb and {a["Kind"], b["Kind"]} == {rep, sub} and _near(a, b):
        return "provision"                               # a disclosure that a representation asks for
    if offer_list_item(a) and offer_list_item(b):
        return "list"                                    # items of 52.212-1(b)'s list of what an offer shows
    if a["Kind"] != b["Kind"]:
        return None
    if _alike(a["Requirement as written"], b["Requirement as written"]):
        return "words"
    ca, cb = _clause(a["Requirement as written"]), _clause(b["Requirement as written"])
    if ca and ca == cb:
        return "clause"
    if a["Kind"] == rep:
        pa = ca or ha
        pb = cb or hb
        if pa and pa == pb and (ca and ca == cb or _near(a, b) or (ca and ca == hb) or (cb and cb == ha)):
            return "provision"                           # one quote names the clause, the other is in it
    if a["Kind"] == "set-aside or socio-economic status" and ha and ha == hb:
        return "clause"                                  # two sentences of one set-aside clause
    if a["Kind"] == "set-aside or socio-economic status" and program(a) and program(a) == program(b):
        return "program"                                 # the same set-aside, from the record or a document
    if (a["Kind"] == "size standard" and HOW_MODEL == a.get("How decided") == b.get("How decided")
            and not (a["Threshold"] and b["Threshold"])):
        return "size"                                    # the size standard's number and a sentence about it
    if a["Kind"] in _TITLE_ONLY_KINDS and (title_only(a) or title_only(b)):
        if a["Kind"] == "set-aside or socio-economic status" and program(a) and program(b):
            return None                                  # two different set-asides: a conflict to show
        return "title"
    if a["Threshold"] and b["Threshold"]:
        va = float(a["Threshold"]) * _SCALE.get(a["Scale"], 1)
        vb = float(b["Threshold"]) * _SCALE.get(b["Scale"], 1)
        if (abs(va - vb) <= 1e-9 * max(va, vb) and a["Unit"] == b["Unit"]
                and a["Kind"] in ("size standard", "past performance", "experience of the firm")):
            return "threshold"                           # "$16.5 million" and "USD 16,500,000.00"
    return None


_PROGRAMS = [("SDVOSB", r"sdvosb|service[- ]disabled"), ("EDWOSB", r"edwosb|economically disadvantaged women"),
             ("WOSB", r"\bwosb|women[- ]owned"), ("HUBZone", r"hubzone|\bhz[cs]\b"), ("8(a)", r"\b8\s?\(a\)|\b8an?\b"),
             ("VOSB", r"\bvosb|veteran[- ]owned"), ("small business", r"small business|\bsba\b|\bsbp\b")]


def program(row):
    """The one set-aside program a set-aside row names (SDVOSB, WOSB, ...), or None when it names none or
    several (an SF 1449 line listing every box)."""
    text = _norm(row["Requirement as written"])
    if re.search(r"unrestricted or|100\s*% for|set aside:", text):
        return None                         # an SF 1449's set-aside block: which box is marked is the quote check's
    found = [name for name, pat in _PROGRAMS if re.search(pat, text)]
    for broad, narrow in (("VOSB", "SDVOSB"), ("WOSB", "EDWOSB")):
        if narrow in found and broad in found:
            found.remove(broad)
    found = [f for f in found if f != "small business"] or found
    return found[0] if len(found) == 1 else None


def _join_notes(*notes) -> str:
    """Notes joined with "; ", each part once."""
    out = []
    for n in notes:
        for part in (n or "").split("; "):
            if part and part not in out:
                out.append(part)
    return "; ".join(out)


def _short(text: str, n: int = 80) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " ..."


def merge(rows) -> list:
    """merge_once until nothing more merges: a row kept early (one form named in a list) may be alike to a
    row that came later (the whole list), which the first pass compared only with the row it joined."""
    out = merge_once(rows)
    while True:
        again = merge_once(out)
        if len(again) == len(out):
            return again
        out = again


def merge_once(rows) -> list:
    """Each condition once. The row kept is the first one, unless it only names a clause (or is only a
    title) and the other states the condition in words. The other places go into Notes; statements of the same provision are
    counted there."""
    out, more = [], {}
    for r in rows:
        twin, why = next(((o, w) for o in out for w in [same(o, r)] if w), (None, None))
        if twin is None:
            out.append(dict(r))
            continue
        rep = "representation or certificate to sign"
        if (title_only(twin) and not title_only(r)) or (     # keep the row that states it in words,
                why == "provision" and twin["Kind"] != rep and r["Kind"] == rep) or (   # or the representation,
                why == "size" and r["Threshold"] and not twin["Threshold"]):        # or the size's number
            keep = dict(r)
            if why == "provision" and not title_only(twin):   # the disclosure counts as one more part
                extra = (f"also in {twin['File']}, {twin['Place']}"
                         if (twin["File"], twin["Place"]) != (r["File"], r["Place"]) else "")
                more_n = more.pop(id(twin), 0) + 1
            else:
                extra = f"also in {twin['File']}, {twin['Place']}: {_short(twin['Requirement as written'])}"
                more_n = more.pop(id(twin), 0)
            twin_notes = twin["Notes"]
            if why == "provision":                           # another part's own notes would mislead here
                twin_notes = "; ".join(x for x in twin_notes.split("; ") if x.startswith("also in"))
            keep["Notes"] = _join_notes(r["Notes"], twin_notes, extra)
            out[out.index(twin)] = keep
            more[id(keep)] = more_n
            continue
        if why in ("provision", "list"):
            more[id(twin)] = more.get(id(twin), 0) + 1
            if why == "list":
                twin["_list"] = True
        place = f"also in {r['File']}, {r['Place']}"
        if (twin["File"], twin["Place"]) != (r["File"], r["Place"]) and place not in twin["Notes"]:
            twin["Notes"] = "; ".join(x for x in (twin["Notes"], place) if x)
    for i, r in enumerate(out, 1):
        n = more.get(id(r), 0)
        if n and r.pop("_list", False):
            r["Notes"] = "; ".join(x for x in (r["Notes"], f"{n} more item{'s' if n > 1 else ''} of the same "
                                               f"list of what an offer must show") if x)
        elif n:
            clause = _clause(r["Requirement as written"]) or _heading_clause(r.get("Heading", ""))
            r["Notes"] = "; ".join(x for x in (r["Notes"], f"{n} more part{'s' if n > 1 else ''} of "
                                               f"{clause}") if x)
        r["No."] = str(i)
    return out


def extract(passages, facts, model) -> tuple:
    """model: .invoke(messages) -> a message with .content (llm.text_llm(MAX_TOKENS))."""
    from langchain_core.messages import HumanMessage, SystemMessage
    by_id = {p.id: p for p in passages}
    cand = candidates(passages)
    order = {p.id: i for i, p in enumerate(passages)}
    report = {"passages": len(passages), "candidates": len(cand), "calls": 0, "proposed": 0, "kept": 0,
              "cut off": 0, "not JSON": 0, "split": 0, "dropped": {}}
    found, dropped, moved = [], [], []

    def drop(why, item, pid):
        report["dropped"][why] = report["dropped"].get(why, 0) + 1
        dropped.append({"passage": pid, "kind": str(item.get("kind") or ""), "why": why,
                        "requirement": str(item.get("requirement") or "")})

    def after(p):
        i = order.get(p.id)
        q = passages[i + 1] if i is not None and i + 1 < len(passages) else None
        return q if q is not None and q.file == p.file else None

    def before(p):
        i = order.get(p.id)
        q = passages[i - 1] if i else None
        return q if q is not None and q.file == p.file else None

    def places(text, p):
        """"see P453" in the model's notes: the passage's place instead of its id, which no reader sees."""
        def place(m):
            q = by_id.get(m.group(0))
            return m.group(0) if q is None else (q.where if q.file == p.file else f"{q.file}, {q.where}")
        return re.sub(r"\bP\d{1,4}\b", place, text)

    def run(batch, depth=0):
        reply = model.invoke([SystemMessage(SYSTEM), HumanMessage(prompt(batch))])
        report["calls"] += 1
        content = getattr(reply, "content", reply)
        meta = getattr(reply, "response_metadata", None) or {}
        cut = meta.get("finish_reason") == "length"
        items = parse(content)
        bad = not re.search(r"\{.*\}", content or "", re.S) or (not items and '"criteria"' not in (content or ""))
        if cut or bad:
            report["cut off" if cut else "not JSON"] += 1
            if len(batch) > 1 and depth < 3:          # the reply did not fit: ask again in two halves
                report["split"] += 1
                half = len(batch) // 2
                run(batch[:half], depth + 1)
                run(batch[half:], depth + 1)
                return
        report["proposed"] += len(items)
        ids = {p.id for p in batch}
        for item in items:
            pid = str(item.get("passage") or "")
            p = by_id.get(pid) if pid in ids else None
            if p is None:                              # a wrong id: the one passage whose words it quotes
                req = str(item.get("requirement") or "")
                hits = [q for q in batch if req and quoted_in(req, q.text)]
                p = hits[0] if len(hits) == 1 else None
            if p is None:
                drop("names no passage of its batch", item, pid)
                continue
            row, why = to_row(item, p, after(p), before(p))
            if row is None and why == "quoted words not in the passage":   # the quote may be in another passage
                req = str(item.get("requirement") or "")              # of the batch: every check of to_row,
                elsewhere = [(q, r) for q in batch if q is not p and req   # clause lists included
                         for r in [to_row(item, q, after(q), before(q))[0]] if r is not None]
                if len(elsewhere) > 1:                         # a neighbour joined in: the passage that holds it
                    elsewhere = [(q, r) for q, r in elsewhere if to_row(item, q)[0] is not None]
                if len(elsewhere) == 1:
                    row = elsewhere[0][1]
                    report["moved"] = report.get("moved", 0) + 1
                    moved.append({"named": p.id, "found in": elsewhere[0][0].id, "requirement": req})
            if row is None:
                drop(why, item, p.id)
                continue
            if title_line(row):
                drop("only names a clause", item, row["Source passage"])
                continue
            src = by_id[row["Source passage"]]
            row["Notes"], row["Documents asked"] = places(row["Notes"], src), places(row["Documents asked"], src)
            if _WARNING.match(_norm(row["Requirement as written"])):
                drop("a general warning", item, row["Source passage"])
                continue
            found.append(row)

    for batch in batches(cand):
        run(batch)
    report["kept"] = len(found)
    rows = merge(code_rows(facts) + found)
    report["rows after merging"] = len(rows)
    report["dropped rows"] = dropped
    report["moved rows"] = moved
    return rows, report
