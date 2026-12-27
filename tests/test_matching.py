"""matching.py: each check on invented rows and the invented firms."""
import datetime
import json

import company_profile
import criteria
import matching
import run_matching

ON = datetime.date(2027, 1, 15)
A, B, C = (company_profile.load(f"profiles/firm_{n}.json") for n in "abc")


def row(kind, req, threshold="", unit="", scale="", period="", how=criteria.HOW_MODEL, mandatory="Yes", notes="",
        heading=""):
    return {"Kind": kind, "Requirement as written": req, "Threshold": threshold, "Unit": unit, "Scale": scale,
            "Period": period, "Mandatory": mandatory, "Documents asked": "", "Notes": notes, "How decided": how,
            "File": "sol.pdf", "Place": "p. 1", "Heading": heading}


def facts(naics=("561720",)):
    return {"naics": list(naics), "as_of": ON, "as_of_is": "the response deadline"}


def v(r, p, f=None):
    return matching.check(r, p, f or facts())["Verdict"]


def test_set_aside_from_the_record_and_the_documents():
    sdvosb = row("set-aside or socio-economic status", "typeOfSetAside: SDVOSBC (Service-Disabled Veteran-Owned "
                 "Small Business (SDVOSB) Set-Aside (FAR 19.14))", how=criteria.HOW_CODE)
    assert (v(sdvosb, A), v(sdvosb, B), v(sdvosb, C)) == ("Not met", "Met", "Unclear")     # C has applied
    small = row("set-aside or socio-economic status", "This acquisition is 100% set aside for small business concerns.")
    assert (v(small, A), v(small, B), v(small, C)) == ("Met", "Met", "Not met")      # C: not small under 561720
    box = row("set-aside or socio-economic status", "SET ASIDE: 100% FOR: X SMALL BUSINESS WOMEN-OWNED SMALL")
    assert v(box, A) == "Met"
    assert v(small, A, facts(("336611",))) == "Unclear"                          # A states nothing for that code


def test_size_standard_by_receipts_employees_or_the_firms_own_word():
    dollars = row("size standard", "SIZE STANDARD: ... $22 Million", "22", "dollars", "million")
    assert (v(dollars, A), v(dollars, C)) == ("Met", "Not met")                   # $9.5M; $22.6M
    assert matching.check(dollars, C, facts())["Threshold (computed)"] == "$22,000,000"
    employees = row("size standard", "size standard is 500 employees", "500", "employees")
    assert v(employees, C) == "Met"
    no_unit = row("size standard", "the Small Business Size Standard is 1250.", "1250")
    assert v(no_unit, A) == "Unclear"
    record = row("size standard", "naicsCode: 561720", how=criteria.HOW_CODE)
    assert (v(record, A), v(record, C)) == ("Met", "Not met")


def test_sam_registration_and_its_expiry():
    sam = row("registration", "Offerors must have an active registration in the System for Award Management (SAM).")
    assert (v(sam, A), v(sam, C)) == ("Met", "Not met")                           # C's expires 2027-01-10
    other = row("registration", "register your company CAGE code at the JCP office prior to requesting TGI")
    assert v(other, A) == "Unclear"


def test_past_performance_counts_recent_contracts_and_leaves_similarity_open():
    three = row("past performance", "Provide three (3) past performance references. Work must have been performed "
                "within the past three years.", "3", "number", period="within the past three years")
    assert v(three, A) == "Unclear" and v(three, C) == "Not met"                  # C: 1 contract after 2024-01-15
    similar = row("past performance", "a minimum of three (3) past performance references within the past three (3) "
                  "years, similar in size, scope, and complexity", "3", "number", period="within the past three (3) years")
    assert v(similar, A) == "Unclear"
    assert v(similar, B) == "Unclear"                                             # 3 recent (one as a subcontractor)
    assert v(similar, C) == "Not met"                                             # 1 recent: too few even if similar
    judged = matching.check(similar, A, dict(facts(), similar={0: True, 1: True, 2: True}))
    assert judged["Verdict"] == "Unclear" and "no value to compare" in judged["Working"]      # "similar in size"
    kind = row("past performance", "three (3) references for janitorial services within the past three (3) years",
               "3", "number", period="within the past three (3) years")
    j = {0: ("similar", "janitorial"), 1: ("similar", "maintenance"), 2: ("not similar", "HR"), 3: ("similar", ""),
         4: ("similar", "inspection"), "work": "janitorial services"}
    out = matching.check(kind, A, dict(facts(), similar=j))
    assert out["Verdict"] == "Met" and "the work read: janitorial services" in out["Working"]
    j2 = {0: ("not similar", ""), 1: ("unclear", ""), 2: ("not similar", ""), 4: ("not similar", "")}
    short = matching.check(kind, A, dict(facts(), similar=j2))                     # 1 unclear, 0 similar: the judge's
    assert short["Verdict"] == "Unclear" and "a model's judgement" in short["Working"]   # reading never makes Not met
    j3 = {0: ("similar", ""), 1: ("unclear", ""), 2: ("unclear", ""), 4: ("not similar", "")}
    assert matching.check(kind, A, dict(facts(), similar=j3))["Verdict"] == "Unclear"
    assert "janitorial services, two office buildings (2023-10-01 to 2026-09-30): similar" in out["Company evidence"]
    prime = row("past performance", "three (3) references, rendered by the Offeror as the prime contractor only, "
                "within the past three years", "3", "number", period="within the past three years")
    assert v(prime, A) == "Unclear" and v(prime, B) == "Not met"                   # B has 2 recent as prime
    done = row("past performance", "at least three (3) completed projects within the past ten (10) years", "3", "number",
               period="within the past ten (10) years")
    assert v(done, C) == "Not met"                                                # C's third is still ongoing
    years = row("past performance", "The offeror shall show five (5) years of relevant past performance", "5", "years")
    assert v(years, A) == "Unclear" and "established" in matching.check(years, A, facts())["Company evidence"]
    up_to = row("past performance", "Offerors shall submit up to three (3) recent (within the last 3 years) and "
                "relevant past performance references", period="within the last 3 years",
                notes="3 is a maximum in the quoted words, not a minimum")
    assert v(up_to, C) == "Unclear"
    assert "a maximum, not a minimum" in matching.check(up_to, C, facts())["Working"]


def test_zip30_judge_shortfall_maximum_subcontractors_and_left_out_contracts():
    up_to = row("past performance", "up to three (3) completed projects within the last three (3) years", period=
                "within the last three (3) years", notes="3 is a maximum in the quoted words, not a minimum")
    none = matching.check(up_to, C, facts())                                       # C's completed ones ended in 2023
    assert none["Verdict"] == "Unclear" and "no contract in the profile qualifies" in none["Working"]
    one = matching.check(up_to, A, dict(facts(), similar={0: ("similar", "cleaning")}))
    assert one["Verdict"] == "Met"                                                 # one similar meets "up to three"
    subs = row("past performance", "If subcontractors are proposed three (3) past performance references are required "
               "for each subcontractor.", "3", "number", notes="Only if subcontractors are proposed")
    out = matching.check(subs, A, dict(facts(), similar={0: ("not similar", "")}))
    assert out["Verdict"] == "Unclear" and "proposed subcontractors" in out["Working"]
    for n in ("three (3) past performance references are required for each proposed subcontractor",):
        assert v(row("past performance", n, "3", "number"), B) == "Unclear"
    own = row("past performance", "three (3) references; subcontractors may not be used for the work", "3", "number")
    assert "proposed subcontractors" not in matching.check(own, A, facts())["Working"]   # the firm's own references
    prime = row("past performance", "three (3) references, rendered by the Offeror as the prime contractor only, "
                "within the past three years", "3", "number", period="within the past three years")
    ev = matching.check(prime, A, dict(facts(), similar={3: ("similar", "admin")}))["Company evidence"]
    assert "left out: administrative support and data entry (2021-01-15 to 2024-01-14): similar, not as prime" in ev
    done = row("past performance", "at least three (3) completed projects within the past three (3) years", "3",
               "number", period="within the past three (3) years")
    ev = matching.check(done, C, facts())["Company evidence"]
    assert "custodial services, retail stores (2024-01-01 to ongoing), not completed" in ev
    assert "role players for emergency exercises (2022-07-01 to 2023-06-30), ended before 2024-01-15" in ev
    assert matching.years_in("within the last five (5) years") == 5


def test_experience_staff_licences_and_authorisations():
    ten = row("experience of the firm", "The CxA firm shall have a minimum of ten years of experience", "10", "years")
    assert (v(ten, A), v(ten, B)) == ("Unclear", "Not met")
    staff = row("key personnel or staff qualification", "a minimum of 5 years of experience within the past 10 years "
                "serving as a Quality Control Manager", "5", "years")
    assert v(staff, A) == "Unclear" and v(staff, C) == "Unclear"
    cmmc = row("licence or certification", "MUST HAVE AN ACTIVE CONDITIONAL OR FINAL CMMC LEVEL 2 ASSESSMENT")
    assert (v(cmmc, A), v(cmmc, B), v(cmmc, C)) == ("Met", "Not met", "Not met")   # C holds level 1 only
    iso = row("licence or certification", "The contractor shall be ISO 9000 compliant or have a quality system "
              "acceptable to the United States Coast Guard.")
    assert (v(iso, A), v(iso, C)) == ("Met", "Unclear")                           # C's ISO 9001 lapsed; "or"
    bluebeam = row("manufacturer authorisation", "Please provide a letter from Bluebeam indicating that they are an "
                   "authorized reseller.")
    assert (v(bluebeam, A), v(bluebeam, B)) == ("Met", "Unclear")


def test_declarations_submission_steps_joint_ventures_and_the_summary():
    rep = row("representation or certificate to sign", "The Offeror represents that- (1) It [ ] is, [ ] is not an "
              "inverted domestic corporation")
    out = matching.check(rep, A, facts())
    assert out["Verdict"] == "Declare" and "Inverted domestic corporation: No" in out["Company evidence"]
    tele = row("representation or certificate to sign", "It will not provide covered telecommunications equipment")
    assert "Not answered" in matching.check(tele, C, facts())["Company evidence"]
    step = row("submission requirement", "OFFEROR TO COMPLETE BLOCKS 12, 17, 23, 24, AND 30.")
    assert v(step, A) == "To submit"
    jv = row("other", "the SDVOSB partner must perform at least 40% of the work performed by the joint venture")
    assert v(jv, B) == "Not applicable"
    rows = [step, jv, rep, row("insurance or bonding", "insurance of $500,000 per occurrence", mandatory="No")]
    verdicts = [matching.check(r, B, facts()) for r in rows]
    assert matching.summary(rows, verdicts) == "Bid after signing 1 declaration"
    rows.append(row("size standard", "SIZE STANDARD: $2 Million", "2", "dollars", "million"))
    verdicts.append(matching.check(rows[-1], B, facts()))
    assert matching.summary(rows, verdicts) == "No-bid"


def test_facts_from_code_rows_and_notice():
    rows = [row("size standard", "naicsCode: 561720, 561790", how=criteria.HOW_CODE)]
    f = matching.facts_from(rows, today=datetime.date(2026, 12, 19))
    assert f["naics"] == ["561720", "561790"] and f["as_of"] == datetime.date(2026, 12, 19) and f["as_of_is"] == "today"
    f = matching.facts_from(rows, {"naics": ["561720"], "response_deadline_parsed": "2027-01-08T14:00:00-05:00"})
    assert f["as_of"] == datetime.date(2027, 1, 8) and f["as_of_is"] == "the response deadline"


def test_run_matching_development_only(tmp_path, capsys):
    (tmp_path / "documents" / "devA").mkdir(parents=True)
    (tmp_path / "documents" / "devA" / "notice.json").write_text(json.dumps(
        {"noticeId": "devA", "naicsCode": "561720", "responseDeadLine": "2027-01-15T14:00:00-05:00"}), encoding="utf-8")
    (tmp_path / "results").mkdir()
    rows = [dict(row("size standard", "naicsCode: 561720", how=criteria.HOW_CODE), **{"No.": "1"}),
            dict(row("submission requirement", "Submit signed and dated offers"), **{"No.": "2"})]
    (tmp_path / "results" / "criteria-r2-dev01.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": ["heldB"], "reserves": []}), encoding="utf-8")
    kw = dict(docs_dir=str(tmp_path / "documents"), results_dir=str(tmp_path / "results"),
              rounds={2: {"sets": str(sets)}}, here=".")
    assert run_matching.main(["--positions", "1"], **kw) == 0
    txt = (tmp_path / "results" / "matching-r2-dev01.txt").read_text(encoding="utf-8")
    assert "checked as of 2027-01-15 (the response deadline)" in txt
    assert "Firm A: Bid" in txt and "Firm C: No-bid" in txt and "To submit" in txt
    summary = (tmp_path / "results" / "matching-r2-summary.txt").read_text(encoding="utf-8")
    assert "requests 0, model calls 0" in summary
    assert run_matching.main(["--positions", "2"], **kw) == 2                    # no held-out notice by number


def test_zip28_joint_ventures_registrations_cmmc_acronyms_and_prohibitions():
    listed = row("other", "An entity (including parent entities, subsidiaries, affiliates, joint venture partners, and "
                 "first-tier subcontractors) MAY NOT HOLD OR BE CONCURRENTLY AWARDED BOTH CONTRACTS")
    assert v(listed, A) == "Unclear"                                              # binds everyone, not only a JV
    jv_cert = row("representation or certificate to sign", "A certification, signed by an authorized official of each "
                  "partner to the joint venture, stating: a. The parties have entered into a joint venture agreement")
    assert v(jv_cert, B) == "Not applicable"
    jv_choice = row("representation or certificate to sign", "The Contractor represents that it [ ] is, [ ] is not a "
                    "joint venture that complies with the requirements of 13 CFR 127.506(a) through (c).")
    assert v(jv_choice, B) == "Declare"
    sbs = row("registration", "All respondents must have an active registration in the System for Award Management "
              "(SAM) at www.sam.gov and certified in by SBA in Small Business Search (SBS).")
    f = dict(facts(), set_aside_program="SDVOSB")
    assert (v(sbs, A, f), v(sbs, B, f), v(sbs, C, f)) == ("Not met", "Met", "Not met")   # C: SAM lapses 01-10
    assert v(sbs, C, dict(f, as_of=datetime.date(2026, 12, 29))) == "Unclear"                 # SDVOSB applied
    listed_db = row("registration", "Offers received from entities that are not certified SDVOSBs and listed in the "
                    "SBA certification database at the time of offer shall not be considered.")
    assert (v(listed_db, A, f), v(listed_db, B, f)) == ("Not met", "Met")
    no_level = row("licence or certification", "The current CMMC status entered in the Supplier Performance Risk System "
                   "(SPRS) at the CMMC level required by paragraph (b)(1) of this provision")
    assert v(no_level, C) == "Unclear"                                            # held, but no level is known
    assert v(no_level, C, dict(facts(), cmmc_level=2)) == "Not met"
    assert v(no_level, A, dict(facts(), cmmc_level=2)) == "Met"
    assert v(no_level, B, dict(facts(), cmmc_level=2)) == "Not met"               # no other way in the row
    qei = row("licence or certification", "Offeror identifies the QEI-certified inspector(s) and provides current QEI "
              "certificates for each person who will witness and certify inspections")
    assert (v(qei, B), v(qei, A)) == ("Met", "Unclear")
    dhs = row("other", "prohibits the Department of Homeland Security from entering into any contract with a foreign "
              "incorporated entity which is treated as an inverted domestic corporation")
    assert v(dhs, A) == "Met"
    rows = [row("size standard", "naicsCode: 541611", how=criteria.HOW_CODE),
            row("licence or certification", "MUST HAVE AN ACTIVE CMMC LEVEL 2 ASSESSMENT"),
            row("set-aside or socio-economic status", "typeOfSetAside: SDVOSBC (x)", how=criteria.HOW_CODE)]
    f2 = matching.facts_from(rows, today=ON)
    assert f2["cmmc_level"] == 2 and f2["set_aside_program"] == "SDVOSB"


def test_the_matching_report_hides_e_mails_and_phones():
    r = dict(row("submission requirement", "acknowledge by e-mail to officer@agency.invalid or 555-123-4567"),
             **{"No.": "1"})
    v_ = {n: [matching.check(r, p, facts())] for n, p in zip("abc", (A, B, C))}
    text = "\n".join(run_matching.report_lines(1, "x", [r], dict(facts(), as_of_is="today"), v_, {n: "Bid" for n in "abc"}))
    assert "officer@" not in text and "555-123" not in text and "[e-mail]" in text


def test_an_approval_named_in_passing_is_not_another_way_to_meet_a_row():
    socom = row("licence or certification", "***Vendors must be SOCOM approved to provide services and provide their "
                "approval information as part of their quote. ***")
    assert v(socom, A) == "Not met"
    faa = row("licence or certification", "Any vendor, except the OEM or a Production Approval Holder (PAH), "
              "repairing Coast Guard aircraft components MUST be FAA 145 certified")
    assert v(faa, A) == "Unclear"


def test_similarity_judge_parses_and_never_guesses():
    import similarity
    from langchain_core.messages import AIMessage

    class Model:
        def __init__(self, reply):
            self.reply, self.seen = reply, []

        def invoke(self, messages):
            self.seen.append(messages[1].content)
            return AIMessage(self.reply)

    projects = [{"Description": "janitorial services"}, {"Description": "HR consulting"},
                {"Description": "janitorial services"}]
    m = Model('{"work": "janitorial", "contracts": [{"n": 1, "judgement": "similar", "reason": "same trade"}, '
              '{"n": 2, "judgement": "maybe"}]}')
    out = similarity.judge("Janitorial at an airport", ["three (3) references, contact officer@agency.invalid"],
                           projects, m)
    assert out[0] == out[2] == ("similar", "same trade") and out[1][0] == "unclear" and out["work"] == "janitorial"
    assert "officer@" not in m.seen[0] and m.seen[0].count("janitorial services") == 1     # each description once
    assert similarity.judge("t", [], projects, m) == {}

    class Down:
        def invoke(self, messages):
            raise TimeoutError
    assert all(v[0] == "unclear" for v in similarity.judge("t", ["r"], projects, Down()).values())


def test_run_matching_with_the_judge(tmp_path):
    from langchain_core.messages import AIMessage
    (tmp_path / "documents" / "devA").mkdir(parents=True)
    (tmp_path / "documents" / "devA" / "notice.json").write_text(json.dumps(
        {"noticeId": "devA", "title": "Janitorial services", "naicsCode": "561720",
         "responseDeadLine": "2027-01-15T14:00:00-05:00"}), encoding="utf-8")
    (tmp_path / "results").mkdir()
    rows = [dict(row("past performance", "three (3) references for janitorial services within the past three (3) "
                     "years", "3", "number", period="within the past three (3) years"), **{"No.": "1"})]
    (tmp_path / "results" / "criteria-r2-dev01.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": [], "reserves": []}), encoding="utf-8")

    class Model:
        calls = 0

        def invoke(self, messages):
            Model.calls += 1
            return AIMessage('{"work": "janitorial", "contracts": [{"n": 1, "judgement": "similar", "reason": "x"}]}')
    kw = dict(docs_dir=str(tmp_path / "documents"), results_dir=str(tmp_path / "results"),
              rounds={2: {"sets": str(sets)}}, here=".", model=Model())
    assert run_matching.main(["--positions", "1", "--judge"], **kw) == 0
    assert Model.calls == 3                                         # one per firm
    txt = (tmp_path / "results" / "matching-r2-dev01.txt").read_text(encoding="utf-8")
    assert "the judge read the work as: janitorial" in txt and "contract 1: similar (x)" in txt
    Model.calls = 0
    assert run_matching.main(["--positions", "1"], **kw) == 0 and Model.calls == 0  # no --judge: no call


def test_zip40_a_period_is_not_experience_and_responsibility_records():
    period = row("past performance", "The Contractor shall be able to demonstrate successful performance of previous "
                 "contracts. Contracts shall be within the past three years.", "3", "years",
                 period="within the past three years")
    assert not matching.is_experience(period)
    out = matching.check(period, A, facts())
    assert out["Verdict"] == "Unclear" and out["Working"].startswith("the row asks for contracts within the period "
                                                                     "and gives no number")
    assert "contracts ended or ongoing after" in out["Company evidence"]
    judged = matching.check(period, A, dict(facts(), similar={0: ("similar", "x"), "work": "cleaning"}))
    assert "1 of them judged of the kind asked" in judged["Working"]
    exp = row("past performance", "The offeror shall show five (5) years of relevant past performance experience.",
              "5", "years")
    assert matching.is_experience(exp) and "years old" in matching.check(exp, A, facts())["Working"]
    rq = row("registration", "Vendors whose System for Award Management (SAM) registration includes a "
             "Responsibility /Qualification record due to termination for cause or default may be determined "
             "unacceptable")
    assert matching.check(rq, A, facts())["Verdict"] == "Unclear"


def test_zip42_a_period_without_a_unit_and_registration_assertions():
    r = row("past performance", "Experience must have been completed within the past three (3) years")
    out = matching.check(r, A, facts())
    assert out["Verdict"] == "Unclear" and "contracts completed after" in out["Company evidence"]
    assert out["Working"].startswith("the row asks for contracts within the period and gives no number")
    none = row("past performance", "Past performance shall be that of the vendor (prime).")
    assert matching.check(none, A, facts())["Working"] == "the row asks for no number of contracts that code can count"
    a = row("registration", "Vendors that list information that is not substantiated by their SAM registration "
            "assertions (i.e., number of employees), may be deemed unacceptable and removed from consideration.")
    assert matching.check(a, A, facts())["Verdict"] == "Unclear"

    cond = row("other", "If the Offeror has represented in paragraph (d) of this provision that it \u201cwill provide "
               "covered defense telecommunications equipment or services,\u201d the Offeror shall provide the following "
               "information as part of the offer:")
    assert matching.check(cond, A, facts())["Verdict"] == "Not applicable"
