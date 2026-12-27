r"""
score.py - the checker's rows against the right answers of one notice (DECISIONS.md, D7), as project 5's score.py
(2026-12-12), with this project's kinds. Used by measure.py; fixed on 2026-12-26, before any held-out run.

A right answer is FOUND by a row of the same kind that states it: their words overlap (at least half of the words of
one are in the other, and 3 words or more, or all the words of the shorter one), or, for the size standard (stated
once in a notice: the record's NAICS code), any row of that kind. One row may state several answers and several rows
one answer (copies): a row that finds only answers an earlier row found already is counted as a REPEAT.
    recall    = answers found / answers
    precision = rows that find an answer / rows           (repeats included; their number is given apart)
Field agreement, on each answer found that has a threshold, with the row that finds it best: the threshold and the
unit. "Found with another kind": answers not found that a row of another kind states in words (60 % of the answer's
words), so a wrong kind can be told from a miss.
"""
import re

FILES_VERSION = "2026-12-26a"
SINGLE = {"size standard"}
STOP = set("""a an the of and or to in for by with be shall should must is are was any as on at from this that which
these those its it their his her all such other per under upon into than not no if will may can has have had been
being do does offeror offerors quoter quoters contractor contractors vendor vendors firm firms""".split())


def words(text) -> set:
    return {w for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", (text or "").lower()) if w not in STOP and len(w) > 1}


def overlap(a: set, b: set) -> tuple:
    common = len(a & b)
    return common, (common / len(a) if a else 0.0), (common / len(b) if b else 0.0)


def links(answer, row) -> float:
    """How strongly a row states an answer: 0 if not at all."""
    if answer["Kind"] != row.get("Kind"):
        return 0.0
    wa, wr = words(answer["Requirement as written"]), words(row.get("Requirement as written", ""))
    common, of_a, of_r = overlap(wa, wr)
    if common and common >= min(3, len(wa), len(wr)) and max(of_a, of_r) >= 0.5:
        return 1.0 + common / 1000
    if answer["Kind"] in SINGLE:
        return 0.5 + common / 1000
    return 0.0


def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return None


def score_notice(ans, rows) -> dict:
    found, row_hits = {}, []                # answer index -> best row index; for each row, the answers it states
    for j, r in enumerate(rows):
        hits = [i for i, a in enumerate(ans) if links(a, r) > 0]
        row_hits.append(hits)
        for i in hits:
            if i not in found or links(ans[i], r) > links(ans[i], rows[found[i]]):
                found[i] = j
    covered, repeats = set(), 0
    for hits in row_hits:
        if hits and set(hits) <= covered:
            repeats += 1
        covered |= set(hits)
    agree = {"threshold": [0, 0], "unit": [0, 0]}
    for i, j in found.items():
        a, r = ans[i], rows[j]
        if a.get("Threshold"):
            agree["threshold"][1] += 1
            agree["threshold"][0] += _num(a["Threshold"]) == _num(r.get("Threshold", ""))
            agree["unit"][1] += 1
            agree["unit"][0] += a.get("Unit", "") == (r.get("Unit") or "")
    wrong_kind = sum(1 for i, a in enumerate(ans) if i not in found and any(
        overlap(words(a["Requirement as written"]), words(r.get("Requirement as written", "")))[1] >= 0.6
        for r in rows))
    return {"answers": len(ans), "rows": len(rows), "found": len(found),
            "rows that find": sum(1 for h in row_hits if h), "repeats": repeats, "wrong kind": wrong_kind,
            "agree": agree, "best row": dict(found)}


def pct(a, b) -> str:
    return f"{a}/{b} ({(200 * a + b) // (2 * b)} %)" if b else "-"     # half up: 5/8 is 63 %
