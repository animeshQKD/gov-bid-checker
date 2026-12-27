"""company_profile.py on invented firms (no real firm's data)."""
import json

import pytest

import company_profile as P


def good():
    return P.from_json("profiles/firm_a.json")


def test_the_three_invented_firms_have_no_problem_and_values_are_text():
    for n in "abc":
        assert P.check(P.load(f"profiles/firm_{n}.json")) == [], n
    p = P.from_json({**json.load(open("profiles/firm_a.json", encoding="utf-8")),
                     "company": {**json.load(open("profiles/firm_a.json", encoding="utf-8"))["company"],
                                 "Average annual receipts (USD)": "9,500,000"}})
    assert p["company"]["Average annual receipts (USD)"] == "9500000"


def test_problems_name_the_place_never_the_value():
    bad = json.loads(json.dumps(good()))
    bad["company"]["SAM.gov registration expires"] = ""
    bad["company"]["Office states"] = "VA, Virginia"
    bad["NAICS"][0]["Code"] = "56172"
    bad["NAICS"][1]["Primary"] = "Yes"
    bad["Statuses"] = [{"Program": "SDVOSB", "Holds": "Maybe", "Certified by": "", "Valid until": ""}]
    bad["Past performance"][0]["End date"] = "2020-01-01"
    problems = P.check(P.from_json(bad))
    assert "Company, SAM.gov registration expires: is empty, but the registration is active" in problems
    assert "Company, Office states: names a state code not in the list" in problems
    assert "NAICS, row 3, Code: is not a six-digit NAICS code" in problems
    assert "NAICS: more than one code is marked primary" in problems
    assert "Statuses, row 3, Holds: is not one of the listed values" in problems
    assert "Past performance, row 3, End date: is before the start date" in problems
    assert not any("Virginia" in p or "56172" in p for p in problems)


def test_excel_round_trip_and_template(tmp_path):
    path = tmp_path / "firm.xlsx"
    P.to_excel(good(), str(path))
    back = P.load(str(path))
    assert back == good()
    with pytest.raises(FileExistsError):
        P.to_excel(good(), str(path))
    assert P.main(["--template", str(tmp_path / "empty.xlsx")]) == 0
    empty = P.load(str(tmp_path / "empty.xlsx"))
    assert "Company, Name: is empty" in P.check(empty)
    assert P.main(["--check", str(path)]) == 0
    assert P.main(["--to-json", str(path), str(tmp_path / "firm.json")]) == 0
    assert P.load(str(tmp_path / "firm.json")) == good()


def test_no_identification_numbers_or_person_names_are_asked():
    fields = [f for _, fs in P.KEY_VALUE.values() for f, *_ in fs] + [c for cs in P.TABLES.values() for c, *_ in cs]
    assert not any(w in " ".join(fields) for w in ("UEI", "CAGE", "EIN", "DUNS", "Social Security"))
