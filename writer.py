"""
writer.py - the Writer (DECISIONS.md, D4, changed 2026-12-21): for one notice and one firm, a short memo on what
decides the summary, written by CODE from the verdicts and workings, and, for each Unclear row that counts, a
question for the contracting officer or a check for the firm, written by a model and kept or dropped by code.

Why code writes the memo: in three development runs the model's memo, though checked, still said things its rows
do not (a contract "ongoing to 2025-05-31" that ended then; a credential the firm "does not hold" where the profile
only does not show it), and once lost a No-bid's reason; the questions and checks were right far more often
(Animesh's choice, 2026-12-21).

One model call per notice and firm, and none when no Unclear row counts, from the Unclear rows only (matrix.build:
e-mails and phones already hidden). Code keeps the model's item for a row only if:
- it is for an Unclear row that counts, "for" the contracting officer or the firm, and names no row (R4, row 4)
  and not the text it was given (the contracting officer has the whole solicitation, not the checker's quote);
- traceground 0.2.0 (project 3, no model) finds every number and quotation of it in that row, and code's own
  check finds every small whole number there (traceground takes the month of "2023-09-30" for a "9");
- it calls no contract similar unless the row's evidence shows a contract judged similar.
Otherwise code writes "Check:" and the row's working, and says why.
"""
import json
import re

import traceground

FILES_VERSION = "2026-12-26a"
MAX_TOKENS = 16000          # 4000 cut replies off mid-JSON on the laptop, 2026-12-21 (reasoning counts too)
FOR = ("contracting officer", "firm")
SYSTEM = """You help a small business act on the rows of a compliance matrix that code could not decide (Unclear)
for a US federal solicitation. Each row gives the solicitation's requirement as quoted, the firm's evidence from
its profile and code's working.

Answer with JSON only: {"items": [{"row": 9, "for": "contracting officer", "text": "..."}, ...]}: one item for EACH
row given, in that order.
- "for": "contracting officer" when the solicitation's own words leave unclear what it requires (a condition that
  may or may not apply, a term it does not define, a unit it does not give): "text" is one question the firm could
  send the contracting officer, polite and specific;
- "for": "firm" when the answer lies in the firm's own records (its size under a code, certifications, staff,
  insurance, past contracts, registration): "text" is one sentence saying what the firm must check or find.
Rules for "text":
- Never name a row (R4, row 4), the matrix, or "the text provided": the contracting officer has the whole
  solicitation, and you see only a quote of it. Refer to a paragraph or attachment by the name the quote gives.
- When the profile does not show something, say "the profile does not show", never "the firm does not have".
- Call a past contract similar only if the row's evidence says it was judged "similar"; never state the value or
  size of the firm's contracts: no row gives them.
- Copy numbers and dates exactly as the row gives them; put words in quotation marks only when copied exactly
  from the row's requirement.
- Never claim that the solicitation does not state, define or list something: you see one passage, not the
  whole solicitation, and another row may give it. Ask instead ("Please confirm the coverage limits required").
- Never ask the contracting officer about the firm's own facts, and never say whether the firm should bid."""

_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_SMALL = re.compile(r"(?<![\w.,$/-])\d{1,3}(?![\w]|[.,/-]\d)")
_NAMES_ROW = re.compile(r"\bR\d+\b|\brows?\s+\d+|\bthe\s+matrix\b|\b(?:provided|given)\s+text\b|\bquoted\s+"
                        r"(?:requirement|text|passage|row)\b|"
                        r"\btext\s+(?:provided|given)\b|\bnot\s+included\s+in\s+the\s+(?:provided|given)\b", re.I)
_SIMILAR = re.compile(r"\b(?:\d+|one|two|three|four|five|a)\s+(?:\w+\s+)?similar\s+(?:contracts?|references?|"
                      r"projects?)\b|\bjudged\s+(?:as\s+)?similar\b|\b(?:is|are|was|were)\s+similar\b(?!\s+in\b)", re.I)
_NEGATED = re.compile(r"\b(?:not|none|no|neither|nor|without)\b[^.;]{0,25}$", re.I)
_JUDGED_SIMILAR = re.compile(r"\):\s*similar\b")


def source_text(r) -> str:
    """What a row says, as the evidence traceground checks an item against."""
    parts = [f"Row {r['No.']} ({r['Kind']}). Requirement: {r['Requirement as written']}",
             f"Threshold: {r['Threshold']}" if r.get("Threshold") else "", f"Verdict: {r['Verdict']}",
             f"Company evidence: {r['Company evidence']}", f"Working: {r['Working']}", f"Where: {r['Where']}"]
    return ". ".join(p for p in parts if p)


def _short(text, n=3000):
    """Whole, as a rule (a requirement cut at 600 characters made the model ask the contracting officer for the
    rest of a list, 2026-12-21); only a very long cell is cut, and says so."""
    return text if len(text) <= n else text[:n] + " [cut here by the checker, not by the solicitation]"


def asked(matrix) -> list:
    """The rows that get a question or a check: Unclear and counted in the summary."""
    return [r for r in matrix if r["Verdict"] == "Unclear" and r["Counts in summary"] == "Yes"]


def _rows(nos) -> str:
    return ("row " if len(nos) == 1 else "rows ") + ", ".join(map(str, nos))


def memo_by_code(matrix, summ) -> list:
    """[(sentence, [rows])]: each Not met row with code's working, the rows to check by kind, the declarations to
    sign. Nothing but the verdicts and workings code already wrote."""
    counted = [r for r in matrix if r["Counts in summary"] == "Yes"]
    out = []
    for r in counted:
        if r["Verdict"] == "Not met":
            out.append((f"Row {r['No.']} ({r['Kind']}) is not met: {r['Working']}.", [r["No."]]))
    if summ == "No-bid":
        nos = [r["No."] for r in counted if r["Verdict"] == "Not met"]
        out.append((f"A row that is not met makes the summary No-bid, whatever the other rows say ({_rows(nos)}).",
                    nos))
    check = [r for r in counted if r["Verdict"] == "Unclear"]
    if check:
        kinds = {}
        for r in check:
            kinds.setdefault(r["Kind"], []).append(r["No."])
        n = len(check)
        out.append((f"{n} row{'s' if n != 1 else ''} to check before bidding: " +
                    "; ".join(f"{k} ({_rows(v)})" for k, v in kinds.items()) +
                    f". {'It has' if n == 1 else 'Each has'} a question for the contracting officer or a check for "
                    "the firm (sheet Questions and checks).", [r["No."] for r in check]))
    sign = [r["No."] for r in counted if r["Verdict"] == "Declare"]
    if sign:
        one = len(sign) == 1
        out.append((f"{len(sign)} declaration{'' if one else 's'} to sign ({_rows(sign)}): read "
                    f"{'it' if one else 'each'} as the solicitation words it before signing.", sign))
    if not out:
        out.append(("Every row that counts is met, by what the profile states.", [r["No."] for r in counted]))
    return out


def prompt(matrix, title) -> str:
    lines = [f"The solicitation: {title or '(no title)'}", "", "The rows code could not decide:"]
    for r in asked(matrix):
        lines.append(f"R{r['No.']} [{r['Kind']}]. Requirement: {_short(r['Requirement as written'])} | "
                     f"Evidence: {_short(r['Company evidence'])} | Working: {_short(r['Working'])}")
    return "\n".join(lines)


def _json(content):
    m = re.search(r"\{.*\}", content or "", re.S)
    try:
        out = json.loads(m.group(0)) if m else {}
        return out if isinstance(out, dict) else {}
    except json.JSONDecodeError:
        return {}


class _Small:
    """A high finding of the small-number check, shaped like traceground's."""
    severity = "high"

    def __init__(self, n):
        self.message = f'"{n}" is not in the row (a date\'s month or day does not count)'


def _small_numbers(text, sources):
    """traceground 0.2.0 takes "9" as supported by the month of "2023-09-30"; here a whole number of up to three
    digits must stand alone in the sources, dates left out on both sides."""
    clean = _DATE.sub(" ", text)
    pool = _DATE.sub(" ", " ".join(t for _sid, t in sources))
    pool = re.sub(r"(\d)\.0+(?!\d)", r"\1", pool)                 # "100.00 %" gives 100
    return [_Small(n) for n in dict.fromkeys(_SMALL.findall(clean))
            if not re.search(rf"(?<![\d.,-]){n}(?![\d]|[.,-]\d)", pool)]


def _traceground(text, rows):
    """High findings for `text` against its row: traceground's (numbers, small ones too, and quotes), then the
    small-number check above."""
    sources = [(f"R{r['No.']}", source_text(r)) for r in rows]
    res = traceground.check_answer(text, sources, check_small_integers=True)
    return [f for f in res.findings if f.severity == "high"] + _small_numbers(text, sources)


def calls_similar(text) -> bool:
    """Whether `text` says a contract is (or was judged) similar, not negated just before."""
    return any(not _NEGATED.search(text[:m.start()]) for m in _SIMILAR.finditer(text))


def check_items(items, matrix):
    """[(row, for, text, written by, note)] for every asked row, in matrix order: the model's item when it passes,
    else code's check from the row's working."""
    ask = {r["No."]: r for r in asked(matrix)}
    got, notes = {}, {}
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        try:
            n = int(str(it.get("row", "")).lstrip("Rr"))
        except ValueError:
            continue
        who, text = str(it.get("for", "")).strip().lower(), re.sub(r"\s+", " ", str(it.get("text", ""))).strip()
        if n not in ask or n in got or who not in FOR or not text:
            continue
        if _NAMES_ROW.search(text):
            notes[n] = ("the model's text was dropped (it names a row, the matrix or the text it was given, which "
                        "the reader does not have)")
            continue
        if calls_similar(text) and not _JUDGED_SIMILAR.search(ask[n]["Company evidence"]):
            notes[n] = "the model's text was dropped (it calls a contract similar; none in the row was judged so)"
            continue
        high = _traceground(text, [ask[n]])
        if high:
            notes[n] = f"the model's text was dropped (check: {high[0].message})"
            continue
        got[n] = (who, text[:500])
    out = []
    for n, r in ask.items():
        if n in got:
            out.append((n, got[n][0], got[n][1], "model", ""))
        else:
            out.append((n, "firm", f"Check: {r['Working']}", "code",
                        notes.get(n, "the model gave no usable item for this row")))
    return out


def write(matrix, summ, why, title, model) -> dict:
    """{"memo": [(sentence, rows)] by code, "dropped": [], "items": items, "error": "", "reply": the model's text,
    "memo_by": "code"}; one model call, none when no Unclear row counts. error: no answer, or a reply that could
    not be read (every item is then code's)."""
    out = {"memo": memo_by_code(matrix, summ), "dropped": [], "items": [], "error": "", "reply": "", "memo_by": "code"}
    if not asked(matrix):
        return out
    from langchain_core.messages import HumanMessage, SystemMessage
    try:
        reply = model.invoke([SystemMessage(SYSTEM), HumanMessage(prompt(matrix, title))])
        content = getattr(reply, "content", reply)
    except Exception as e:  # noqa: BLE001   no provider answered: every item code's
        content, out["error"] = "", f"the model could not be reached ({type(e).__name__})"
    content = content if isinstance(content, str) else str(content or "")
    data = _json(content)
    if not out["error"] and not data:
        out["error"] = f"the model's reply could not be read: cut off or not JSON ({len(content)} characters)"
    out["items"], out["reply"] = check_items(data.get("items", []), matrix), content
    return out
