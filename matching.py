r"""
matching.py - Phase 3: each criterion row against a company profile, by code (DECISIONS.md, D3, D4, D14).

    from matching import check, summary
    v = check(row, profile, facts)     # facts: {"as_of": date, "naics": [...], "set_aside_code": ..., "similar": ...}
    v["Verdict"], v["Company evidence"], v["Working"]

Verdicts: Met, Not met, Unclear, Declare (a representation for the firm to sign), and two that never count
in the summary: "To submit" (a submission step: the checklist of what the offer must contain, D14) and "Not
applicable" (a row that binds only a joint venture, for a firm that bids alone). A row marked Mandatory No
keeps its verdict but is left out of the summary as well.
The rules are the solicitation's own words; the profile holds the firm's own statements. The checker never
decides whether a firm qualifies for a program or is small under SBA's rules: it compares what the firm
states with what the row says, and says so in the working. Doubt gives Unclear, never Met.
Whether past work is SIMILAR to the solicitation's is a judgement code does not make: facts["similar"], if
given, maps a past-performance row's index to True or False; without it a row that asks for similar work is
Unclear when enough projects are recent, and Not met when even all recent projects would be too few.
"""
import datetime
import re

import criteria

FILES_VERSION = "2026-12-25a"
HOW = "checked in code"
COUNTED = ("Met", "Not met", "Unclear", "Declare")
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20}
SCALE = {"": 1, "thousand": 1e3, "million": 1e6, "billion": 1e9}
# the API's set-aside codes (typeOfSetAside) and the program each names
SET_ASIDE_CODES = {"SBA": "small business", "SBP": "small business", "8A": "8(a)", "8AN": "8(a)",
                   "HZC": "HUBZone", "HZS": "HUBZone", "SDVOSBC": "SDVOSB", "SDVOSBS": "SDVOSB",
                   "WOSB": "WOSB", "WOSBSS": "WOSB", "EDWOSB": "EDWOSB", "EDWOSBSS": "EDWOSB",
                   "VSA": "VOSB", "VSS": "VOSB"}
# holdings code can look for: (name, the row's words for it, the profile certificate's words for it)
HOLDINGS = [("ISO 9001", r"\bISO\s*900[01]\b", r"\bISO\s*9001"),
            ("CMMC", r"\bCMMC\b", r"\bCMMC\b"),
            ("FAA Part 145 repair station", r"\b(?:FAA|Part)\s*(?:Part\s*)?145\b|\b145 (?:certified|repair)",
             r"\b145\b"),
            ("SOCOM approval", r"\bSOCOM approved\b", r"\bSOCOM\b"),
            ("BCxA Certified Commissioning Firm", r"\bBCxA\b|Certified Commissioning Firm",
             r"\bBCxA\b|Certified Commissioning Firm")]
_SAM = re.compile(r"System for Award Management|\bSAM\b|sam\.gov|\bUEI\b|unique entity identifier|52\.204-7\b", re.I)
# a row whose subject is a joint venture ("A joint venture may be considered...", "...the work performed by the joint
# venture", "...each partner to the joint venture"); not one that only lists joint venture partners among others
_JV = re.compile(r"^\W*(?:a|the|any|each)\s+(?:[\w-]+\s+)?joint venture\b|"
                 r"\b(?:by|to|in|of|for)\s+(?:the|a|any|such)\s+(?:[\w-]+\s+)?joint venture\b", re.I)
_JV_LISTED = re.compile(r"including[^.]{0,120}joint venture", re.I)
_CHOICE = re.compile(r"\bis\s*,?\s*(?:\[\s*\]|☐|_+)?\s*is not\b|\[ \] is not|☐ is not|__\s*is not", re.I)


def verdict(v, evidence, working, how=HOW, threshold="", documents=""):
    return {"Verdict": v, "Company evidence": evidence or "-", "Working": working, "How decided": how,
            "Threshold (computed)": threshold, "Documents to submit": documents}


def _date(s):
    try:
        return datetime.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _usd(x) -> str:
    return f"${x:,.0f}"


def _number(text):
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return None


def years_in(text):
    """The years a period names ("within the past three (3) years" -> 3; "the last 5 years" -> 5), or None."""
    m = re.search(r"\b(\d{1,2}|" + "|".join(_WORDS) + r")\s*(?:\(\d{1,2}\)\s*)?(?:full\s+|consecutive\s+)?years?\b",
                  text or "", re.I)
    if not m:
        return None
    w = m.group(1).lower()
    return int(w) if w.isdigit() else _WORDS[w]


def _minus_years(d, n):
    try:
        return d.replace(year=d.year - n)
    except ValueError:                                  # 29 February
        return d.replace(year=d.year - n, day=28)


def row_program(row, facts=None):
    """The program a set-aside row names: from the API's code for the record's row, else from its words."""
    text = row.get("Requirement as written", "")
    m = re.match(r"typeOfSetAside:\s*(\w+)", text)
    if m:
        return SET_ASIDE_CODES.get(m.group(1).upper())
    marked = re.search(r"\bX\s+(SMALL BUSINESS|SERVICE-DISABLED|ECONOMICALLY DISADVANTAGED|WOMEN-OWNED|HUBZONE|8\(A\))",
                       text)                          # the SF 1449 box marked X (the quote check kept the mark)
    if marked:
        return {"SMALL BUSINESS": "small business", "SERVICE-DISABLED": "SDVOSB", "WOMEN-OWNED": "WOSB",
                "ECONOMICALLY DISADVANTAGED": "EDWOSB", "HUBZONE": "HUBZone", "8(A)": "8(a)"}[marked.group(1)]
    return criteria.program(row)


def _naics_answers(profile, codes):
    found = {r["Code"]: r["Small under this code"] for r in profile["NAICS"]}
    return [(c, found.get(c, "")) for c in codes]


def check_small(row, profile, facts, what):
    """Small under the solicitation's NAICS code, as the firm itself represents it (the profile's NAICS sheet)."""
    codes = re.findall(r"\b\d{6}\b", row.get("Requirement as written", "")) or list(facts.get("naics") or [])
    codes = [c for c in codes if c in (facts.get("naics") or codes)] or codes
    if not codes:
        return verdict("Unclear", "-", f"{what}: the row names no NAICS code and the notice gives none")
    c, answer = _naics_answers(profile, codes[:1])[0]
    evidence = f"NAICS {c}: small under this code: {answer or 'not in the profile'}"
    if answer == "Yes":
        return verdict("Met", evidence, f"{what}: the firm represents itself as small under NAICS {c} (its own "
                                        f"representation; SBA's rules decide, not this checker)")
    if answer == "No":
        return verdict("Not met", evidence, f"{what}: the firm says it is not small under NAICS {c}")
    return verdict("Unclear", evidence, f"{what}: the profile does not say whether the firm is small under "
                                        f"NAICS {c}")


def check_set_aside(row, profile, facts):
    prog = row_program(row, facts)
    if prog is None:
        return verdict("Unclear", "-", "the row names no single set-aside program code can check")
    if prog == "small business":
        return check_small(row, profile, facts, "a small business set-aside")
    held = next((s for s in profile["Statuses"] if s["Program"] == prog), None)
    on = facts["as_of"]
    if held is None or held["Holds"] == "No":
        return verdict("Not met", f"{prog}: {'No' if held else 'not in the profile'}",
                       f"the row asks for {prog}; the profile does not show the firm holds it")
    by = f", certified by {held['Certified by']}" if held["Certified by"] else ""
    until = f", valid until {held['Valid until']}" if held["Valid until"] else ""
    evidence = f"{prog}: {held['Holds']}{by}{until}"
    if held["Holds"] == "Applied":
        return verdict("Unclear", evidence, f"the row asks for {prog}; the firm has applied, and the profile shows "
                                            f"no decision")
    end = _date(held["Valid until"])
    if end and end < on:
        return verdict("Not met", evidence, f"{prog} valid until {end}, before {on} ({facts.get('as_of_is', 'the response deadline')})")
    return verdict("Met", evidence, f"the row asks for {prog}; the firm states it holds it{by}{until} (the firm's "
                                    f"statement; the checker does not decide program eligibility)")


def check_size(row, profile, facts):
    thr, unit = _number(row.get("Threshold", "")), (row.get("Unit") or "").lower()
    if row.get("How decided") == criteria.HOW_CODE or thr is None:
        return check_small(row, profile, facts, "the size standard of the solicitation's NAICS code")
    limit = thr * SCALE.get((row.get("Scale") or "").lower(), 1)
    company = profile["company"]
    if unit == "dollars":
        have = _number(company["Average annual receipts (USD)"])
        if have is None:
            return verdict("Unclear", "-", f"size standard {_usd(limit)}: the profile gives no average annual "
                                           f"receipts", threshold=_usd(limit))
        ok = have <= limit
        return verdict("Met" if ok else "Not met", f"average annual receipts {_usd(have)} (the firm's figure)",
                       f"{_usd(have)} {'is not above' if ok else 'is above'} the size standard {_usd(limit)}; how "
                       f"receipts are averaged is SBA's rule, not checked here", threshold=_usd(limit))
    if unit == "employees":
        have = _number(company["Average number of employees"])
        if have is None:
            return verdict("Unclear", "-", f"size standard {limit:,.0f} employees: the profile gives no employee "
                                           f"count", threshold=f"{limit:,.0f} employees")
        ok = have <= limit
        return verdict("Met" if ok else "Not met", f"average number of employees {have:,.0f} (the firm's figure)",
                       f"{have:,.0f} {'is not above' if ok else 'is above'} the size standard {limit:,.0f} "
                       f"employees", threshold=f"{limit:,.0f} employees")
    return verdict("Unclear", "-", f"the size standard {row.get('Threshold')} is printed without its unit (dollars "
                                   f"or employees), so it is not compared (D3)")


def check_registration(row, profile, facts):
    text = row.get("Requirement as written", "") + " " + row.get("Heading", "")
    if _RESPONSIBILITY.search(text):                         # a record in SAM.gov, not the registration itself
        return verdict("Unclear", "-", "the row is about a Responsibility/Qualification record in SAM.gov (a "
                                       "termination for cause or default, or an administrative agreement), which the "
                                       "profile does not record")
    if _ASSERTIONS.search(text):                             # the offer against the registration, not the registration
        return verdict("Unclear", "-", "the row asks that what the offer states agree with the firm's SAM.gov "
                                       "registration; code does not compare the two: check before submitting")
    certified = re.search(r"\bSBA\b|certifi|Small Business Search|\bSBS\b", text, re.I)
    prog = criteria.program(row)
    if certified and (prog in (None, "small business")):
        prog = facts.get("set_aside_program") or prog
    program_v = check_set_aside(dict(row, **{"Requirement as written": f"set aside for {prog}"}), profile, facts) \
        if certified and prog and prog != "small business" else None
    if not _SAM.search(text):
        if program_v:
            return program_v
        return verdict("Unclear", "-", "a registration other than SAM.gov, which the profile does not record")
    sam = _check_sam(profile, facts)
    if program_v is None:
        return sam
    order = ["Not met", "Unclear", "Met"]
    worst = min((sam, program_v), key=lambda v: order.index(v["Verdict"]))
    return verdict(worst["Verdict"], f"{sam['Company evidence']}; {program_v['Company evidence']}",
                   f"SAM.gov: {sam['Working']}; the row also asks for SBA's certification: {program_v['Working']}")


def _check_sam(profile, facts):
    company, on = profile["company"], facts["as_of"]
    active, end = company["SAM.gov registration active"], _date(company["SAM.gov registration expires"])
    evidence = f"SAM.gov registration active: {active or 'not answered'}" + (f", expires {end}" if end else "")
    if active != "Yes":
        return verdict("Not met", evidence, "the row asks for an active SAM.gov registration; the profile says it is "
                                            "not active")
    if end is None:
        return verdict("Unclear", evidence, "active, but the profile gives no expiry date")
    if end < on:
        return verdict("Not met", evidence, f"the registration expires on {end}, before {on} ({facts.get('as_of_is', 'the response deadline')})")
    return verdict("Met", evidence, f"active, and it expires on {end}, not before {on} ({facts.get('as_of_is', 'the response deadline')}); "
                                    f"renew "
                                    f"it before it lapses if the row also asks for it at award")


def _recent(indexed, years, on):
    """(profile index, contract) pairs that ended, or are ongoing, within the last `years` years before `on`."""
    if years is None:
        return list(indexed)
    start = _minus_years(on, years)
    return [(i, p) for i, p in indexed if (_date(p["End date"]) or on) >= start and (_date(p["Start date"]) or on) <= on]


def _judgement(value):
    """A judgement as similarity.judge gives it ((judgement, reason)), or a bare True / False (tests)."""
    if isinstance(value, tuple):
        return value
    if value is True:
        return ("similar", "")
    if value is False:
        return ("not similar", "")
    return ("unclear", "not judged")


_SUBS_ONLY = re.compile(r"\b(?:if|when|where)\s+(?:any\s+)?subcontractors?\s+(?:are|is)\s+proposed|"
                        r"\bfor\s+each\s+(?:proposed\s+|significant\s+)?subcontractor", re.I)


_PERIOD = re.compile(r"\b(?:within|in|during|over)\s+the\s+(?:past|last|previous|preceding)\s+(?:[a-z]+\s*)?"
                     r"(?:\(\d{1,2}\)\s*)?years?\b", re.I)
_IF_FIRM = re.compile(r"\W*if\s+the\s+(?:offeror|quoter|contractor|vendor)\s+(?:has\s+)?represent", re.I)
_ASSERTIONS = re.compile(r"\bassertions?\b|\bnot\s+substantiated\b|\bsubstantiated\s+by\b", re.I)
_RESPONSIBILITY = re.compile(r"Responsibility\s*/\s*Qualification|termination\s+for\s+(?:cause|default)|"
                             r"administrative\s+agreement", re.I)


def is_experience(row) -> bool:
    """A past-performance row whose years are the firm's experience ("five (5) years of relevant past performance"),
    not the period its contracts must fall in ("contracts shall be within the past three years": a period)."""
    if (row.get("Unit") or "") != "years":
        return False
    m = _PERIOD.search(row.get("Requirement as written", ""))
    return not (m and years_in(m.group(0)) == _number(row.get("Threshold", "")))


def check_past_performance(row, profile, facts):
    text, notes = row.get("Requirement as written", ""), row.get("Notes", "")
    if is_experience(row):
        return check_experience(row, profile, facts)          # "five (5) years of relevant past performance"
    if _SUBS_ONLY.search(text):                               # references of proposed subcontractors, not the firm's
        return verdict("Unclear", "-", "the row asks for references of proposed subcontractors, which the profile "
                                       "does not record; it applies only if the firm proposes subcontractors")
    thr = _number(row.get("Threshold", "")) if (row.get("Unit") or "") == "number" else None
    maximum = not thr and ("is a maximum" in notes or bool(re.search(r"\bup to\b", text, re.I)))
    need = int(thr) if thr else (1 if maximum else None)
    period_only = need is None and bool((row.get("Unit") or "") == "years" or     # a period, and no number of
                                        _PERIOD.search(text + " " + row.get("Period", "")))   # contracts
    if need is None and not period_only:
        return verdict("Unclear", "-", "the row asks for no number of contracts that code can count")
    years = None
    if re.search(r"within|last|past|preceding|recent", row.get("Period", "") + " " + text, re.I):
        years = years_in(row.get("Period", "")) or years_in(text)
    on = facts["as_of"]
    judged = facts.get("similar") or {}
    left = []                                                 # (index, contract, why left out)
    indexed = list(enumerate(profile["Past performance"]))      # indices stay the profile's, as the judge's are
    if re.search(r"prime contractor only|as the prime", text, re.I):
        left += [(i, p, "not as prime") for i, p in indexed if p["Role"] != "Prime"]
        indexed = [(i, p) for i, p in indexed if p["Role"] == "Prime"]
    if re.search(r"\bcompleted\b", text, re.I):
        left += [(i, p, "not completed") for i, p in indexed if not (_date(p["End date"]) and _date(p["End date"]) <= on)]
        indexed = [(i, p) for i, p in indexed if _date(p["End date"]) and _date(p["End date"]) <= on]
    recent = _recent(indexed, years, on)
    if years:
        kept = {i for i, _ in recent}
        left += [(i, p, f"ended before {_minus_years(on, years)}") for i, p in indexed if i not in kept]
    done = bool(re.search(r"\bcompleted\b", text, re.I))       # an ongoing contract was left out above
    window = (f"{'completed' if done else 'ended or ongoing'} after {_minus_years(on, years)}" if years
              else "(the row gives no period)")
    def shown(i, p):
        j = f": {_judgement(judged[i])[0]}" if i in judged else ""
        return f"{p['Description']} ({p['Start date']} to {p['End date'] or 'ongoing'}){j}"
    evidence = f"{len(recent)} of {len(profile['Past performance'])} contracts {window}" + (
        ": " + "; ".join(shown(i, p) for i, p in recent) if recent else "")
    if left:
        evidence += "; left out: " + "; ".join(f"{shown(i, p)}, {why}" for i, p, why in sorted(left, key=lambda x: x[0]))
    # every past-performance row asks, in words or by context, for work like the solicitation's: code counts,
    # the judge (facts["similar"]) decides what is like it. A shortfall found by counting is Not met; one that rests
    # on the judge's reading is Unclear (D15); a maximum ("up to three") is not a minimum, so it is never Not met.
    if period_only:
        kinds = [_judgement(judged.get(i))[0] for i, _ in recent] if judged else []
        said = (f"; {kinds.count('similar')} of them judged of the kind asked and {kinds.count('unclear')} unclear "
                f"(a model's judgement)" if judged else "")
        return verdict("Unclear", evidence, f"the row asks for contracts within the period and gives no number; "
                                            f"{len(recent)} in the profile qualify by date and role{said}")
    asked = f"up to {_words_or(need, row)} asked, a maximum, not a minimum" if maximum else \
        f"{need} contract{'s' if need != 1 else ''} asked"
    if len(recent) < need:
        if maximum:
            return verdict("Unclear", evidence, f"{asked}; no contract in the profile qualifies by date and role")
        return verdict("Not met", evidence, f"{asked}; even if every one were of the kind asked, {len(recent)} "
                                            f"{'is' if len(recent) == 1 else 'are'} too few")
    if not judged:
        return verdict("Unclear", evidence, f"{asked} and {len(recent)} in the profile qualify by date and role; "
                                            f"whether they are of the kind the row asks is a judgement not made here")
    kinds = [_judgement(judged.get(i))[0] for i, _ in recent]
    similar, unclear = kinds.count("similar"), kinds.count("unclear")
    work = f" (the work read: {judged['work']})" if judged.get("work") else ""
    if similar >= need:
        if re.search(r"\bsize\b|dollar value|magnitude", text, re.I):
            return verdict("Unclear", evidence, f"{asked}; {similar} judged of the kind asked{work}; the row also asks "
                                                f"for a similar size, and the notice gives no value to compare")
        return verdict("Met", evidence, f"{asked}; {similar} of the {len(recent)} judged of the kind asked{work} "
                                        f"(a model's judgement of the descriptions)")
    return verdict("Unclear", evidence, f"{asked}; {similar} of {len(recent)} judged of the kind asked and "
                                        f"{unclear} unclear{work}: a model's judgement, so check the contracts "
                                        f"against the work before deciding")


def _words_or(need, row):
    m = re.search(r"\bup to\s+(\w+(?:\s*\(\d+\))?)", row.get("Requirement as written", ""), re.I)
    return m.group(1) if m else str(need)


def check_experience(row, profile, facts):
    thr = _number(row.get("Threshold", "")) if (row.get("Unit") or "") == "years" else None
    est = _date(profile["company"]["Date established"])
    if thr is None or est is None:
        return verdict("Unclear", f"established {est or 'not given'}", "the row asks for no number of years that "
                                                                         "code can compare")
    on = facts["as_of"]
    age = (on - est).days / 365.25
    evidence = f"established {est}: {age:.1f} years before {on}"
    if age < thr:
        return verdict("Not met", evidence, f"{thr:g} years of experience asked; the firm is {age:.1f} years old")
    return verdict("Unclear", evidence, f"{thr:g} years asked and the firm is {age:.1f} years old; whether its "
                                        f"experience is of the kind the row asks is not checked by code")


def check_staff(row, profile, facts):
    thr = _number(row.get("Threshold", "")) if (row.get("Unit") or "") == "years" else None
    staff = profile["Staff"]
    listed = "; ".join(f"{s['Role']} ({s['Count']}, {s['Years of experience']} years)" for s in staff) or "no staff listed"
    if thr is None:
        return verdict("Unclear", listed, "whether the firm's staff meet the row is a judgement not made by code")
    enough = [s for s in staff if (_number(s["Years of experience"]) or 0) >= thr]
    if not enough:
        return verdict("Unclear", listed, f"{thr:g} years asked; no listed role has that many (key staff may be "
                                          f"hired: check before bidding)")
    return verdict("Unclear", listed, f"{thr:g} years asked; {', '.join(s['Role'] for s in enough)} "
                                      f"{'has' if len(enough) == 1 else 'have'} that many; whether the role is the "
                                      f"one asked is not checked by code")


def _cmmc_level(text):
    m = re.search(r"CMMC\s*Level\s*(\d)", text or "", re.I)
    return int(m.group(1)) if m else None


def check_licence(row, profile, facts):
    text, on = row.get("Requirement as written", ""), facts["as_of"]
    topics = [(n, rp) for n, rr, rp in HOLDINGS if re.search(rr, text, re.I)]
    certs = profile["Certifications"]
    if not topics:
        names = "; ".join(c["Name"] for c in certs) or "no certifications listed"
        held = [(src, name, a) for src, name in [("certification", c["Name"]) for c in certs] +
                [("staff", f"{s['Role']} ({s['Licences or certifications']})") for s in profile["Staff"]
                 if s["Licences or certifications"]]
                for a in re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", name) if re.search(rf"\b{a}\b", text)]
        if held:
            src, name, a = held[0]
            return verdict("Met", name, f"the row names {a}; the profile's {src} list shows it ({name})",
                           documents=row.get("Documents asked", ""))
        return verdict("Unclear", names, "the row names a licence or certification code cannot match to the profile")
    alternatives = bool(re.search(r"acceptable|equivalent|\bOEM\b|\bor have\b|\bor\s+(?:an?\s+)?(?:[\w-]+\s+){0,2}approv",
                                  text, re.I))
    found, missing, lapsed, low, unknown = [], [], [], [], []
    for name, rp in topics:
        held = [c for c in certs if re.search(rp, c["Name"], re.I)]
        if not held:
            missing.append(name)
            continue
        valid = [c for c in held if not c["Valid until"] or _date(c["Valid until"]) >= on]
        if not valid:
            lapsed.append(f"{held[0]['Name']} (valid until {held[0]['Valid until']})")
            continue
        if name == "CMMC":
            want = _cmmc_level(text) or facts.get("cmmc_level")
            have = max((_cmmc_level(c["Name"]) or 0) for c in valid)
            if not want:
                unknown.append(f"{valid[0]['Name']} held; the solicitation's rows name no CMMC level")
                continue
            if have < want:
                low.append(f"{valid[0]['Name']}: level {have}, level {want} asked")
                continue
        found.append(valid[0]["Name"] + (f", valid until {valid[0]['Valid until']}" if valid[0]["Valid until"] else ""))
    evidence = "; ".join(found + lapsed + low) or "not in the profile"
    working = "; ".join(x for x in (f"held: {', '.join(found)}" if found else "",
                                    f"not in the profile: {', '.join(missing)}" if missing else "",
                                    f"lapsed by {on}: {', '.join(lapsed)}" if lapsed else "",
                                    "; ".join(low)) if x)
    if unknown and not (missing or lapsed or low):
        return verdict("Unclear", "; ".join(unknown), "; ".join(unknown))
    if found and (alternatives or not (missing or lapsed or low)):
        return verdict("Met", evidence, working, documents=row.get("Documents asked", ""))
    if alternatives:
        return verdict("Unclear", evidence, working + "; the row allows other ways to meet it")
    return verdict("Not met", evidence, working)


def check_authorisation(row, profile, facts):
    text, on = row.get("Requirement as written", "") + " " + row.get("Documents asked", ""), facts["as_of"]
    auth = profile["Authorisations"]
    named = [a for a in auth if a["Manufacturer"] and re.search(rf"\b{re.escape(a['Manufacturer'])}\b", text, re.I)
             and (not a["Valid until"] or _date(a["Valid until"]) >= on)]
    listed = "; ".join(f"{a['Kind']}: {a['Manufacturer']}" for a in auth) or "no authorisations listed"
    if named:
        a = named[0]
        return verdict("Met", f"{a['Kind']}: {a['Manufacturer']}", f"the row names {a['Manufacturer']}; the firm "
                                                                    f"states it is its {a['Kind'].lower()}",
                       documents=row.get("Documents asked", ""))
    return verdict("Unclear", listed, "the row asks for a manufacturer's authorisation the profile does not show for "
                                      "the maker named (or names none): a letter may be needed")


def check_clearance(row, profile, facts):
    text = row.get("Requirement as written", "")
    have = profile["company"]["Facility clearance"]
    want = next((lvl for lvl in ("Top Secret", "Secret", "Confidential") if re.search(rf"\b{lvl}\b", text, re.I)), None)
    if not want:
        return verdict("Unclear", f"facility clearance: {have}", "the row names no clearance level code can compare")
    order = ["None", "Confidential", "Secret", "Top Secret"]
    ok = order.index(have) >= order.index(want) if have in order else False
    return verdict("Met" if ok else "Unclear", f"facility clearance: {have}",
                   f"{want} asked; the firm states {have}" + ("" if ok else " (clearances can be sponsored: check)"))


def check_declaration(row, profile, facts):
    text = row.get("Requirement as written", "")
    hits = [f for f, rx in __import__("company_profile").DECLARED if re.search(rx, text, re.I)]
    docs = row.get("Documents asked", "") or "the representation, as the solicitation words it"
    if not hits:
        return verdict("Declare", "-", "a representation for the firm to complete and sign", how="needs a declaration",
                       documents=docs)
    answers = {f: profile["declarations"].get(f, "") or "Not answered" for f in hits}
    evidence = "; ".join(f"{f}: {a}" for f, a in answers.items())
    yes = [f for f, a in answers.items() if a == "Yes"]
    if yes:
        return verdict("Unclear", evidence, f"the profile answers Yes to: {', '.join(yes)}; read what the provision "
                                            f"says follows from that", how="the profile's declarations")
    return verdict("Declare", evidence, "a representation for the firm to complete and sign as the solicitation "
                                        "words it", how="needs a declaration", documents=docs)


CHECKS = {"set-aside or socio-economic status": check_set_aside, "size standard": check_size,
          "registration": check_registration, "past performance": check_past_performance,
          "experience of the firm": check_experience, "key personnel or staff qualification": check_staff,
          "licence or certification": check_licence, "manufacturer authorisation": check_authorisation,
          "security clearance": check_clearance, "representation or certificate to sign": check_declaration}


def check(row, profile, facts):
    """The verdict for a row."""
    kind, text = row.get("Kind"), row.get("Requirement as written", "")
    if kind == "submission requirement":
        return verdict("To submit", "-", "a step of the offer: in the checklist, not in the summary (D14)",
                       how="checklist", documents=row.get("Documents asked", "") or text)
    if _JV.search(text) and not _JV_LISTED.search(text) and profile["company"]["Bids as a joint venture"] == "No" \
            and not (kind == "representation or certificate to sign" and _CHOICE.search(text)):
        return verdict("Not applicable", "bids as a joint venture: No", "the row binds a joint venture; the firm "
                                                                          "bids alone")
    f = CHECKS.get(kind)
    if f:
        return f(row, profile, facts)
    if kind == "insurance or bonding":
        return verdict("Unclear", "-", "insurance and bonds are not in the profile: check the amounts with the "
                                       "insurer or surety")
    if kind == "other":
        hits = [f for f, rx in __import__("company_profile").DECLARED if re.search(rx, text, re.I)]
        if hits:
            answers = {f: profile["declarations"].get(f, "") or "Not answered" for f in hits}
            evidence = "; ".join(f"{f}: {a}" for f, a in answers.items())
            if all(a == "No" for a in answers.values()) and _IF_FIRM.match(text):
                return verdict("Not applicable", evidence, "the row applies only if the firm has said it provides "
                               "what the row names; the profile answers: No", how="the profile's declarations")
            if all(a == "No" for a in answers.values()):
                return verdict("Met", evidence, "a prohibition the profile answers: No", how="the profile's declarations")
            return verdict("Unclear", evidence, "a prohibition the profile answers Yes to, or does not answer",
                           how="the profile's declarations")
    if kind == "location or facility":
        return verdict("Unclear", f"offices: {profile['company']['Office states'] or 'not given'}",
                       "a place or facility condition code does not compare")
    return verdict("Unclear", "-", "a condition code does not check: read it before bidding")


def counted(row, v) -> bool:
    """Whether a row's verdict counts in the summary: a Mandatory row with one of the four verdicts."""
    return v["Verdict"] in COUNTED and row.get("Mandatory", "Yes") != "No"


def summary(rows, verdicts) -> str:
    """The summary from the counted rows, by the rule of D4."""
    vs = [v["Verdict"] for r, v in zip(rows, verdicts) if counted(r, v)]
    if "Not met" in vs:
        return "No-bid"
    if "Unclear" in vs:
        return "Bid only after checking"
    n = vs.count("Declare")
    if n:
        return f"Bid after signing {n} declaration{'s' if n > 1 else ''}"
    return "Bid"


def facts_from(rows, notice_facts=None, today=None):
    """The facts matching needs: the record's NAICS codes and set-aside (from its code rows or notice.json) and
    the date to check against (the response deadline's date, else today)."""
    nf = notice_facts or {}
    naics = list(nf.get("naics") or [])
    if not naics:
        for r in rows:
            m = re.match(r"naicsCode:\s*(.*)", r.get("Requirement as written", ""))
            if m and r.get("How decided") == criteria.HOW_CODE:
                naics = re.findall(r"\d{6}", m.group(1))
    deadline = nf.get("response_deadline_parsed") or nf.get("response_deadline") or ""
    as_of = _date(str(deadline)[:10])
    code = nf.get("set_aside_code") or next((m.group(1) for r in rows for m in [re.match(
        r"typeOfSetAside:\s*(\w+)", r.get("Requirement as written", ""))] if m), None)
    levels = [lvl for r in rows for lvl in [_cmmc_level(r.get("Requirement as written", ""))] if lvl]
    return {"naics": naics, "as_of": as_of or today or datetime.date.today(),
            "as_of_is": "the response deadline" if as_of else "today",
            "set_aside_program": SET_ASIDE_CODES.get((code or "").upper()),
            "cmmc_level": max(levels) if levels else None}
