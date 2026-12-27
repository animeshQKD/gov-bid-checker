"""pool.py, offline: the API is replaced by a fake opener; every notice here is invented."""
import json
import os
import urllib.parse
from collections import Counter

import pool
from test_probe_sam import KEY, FakeResponse


def notice(i, ntype="Solicitation", psc="R408", links=1, dept="DEPT OF DEFENSE", agency="DEPT OF THE ARMY",
           country="USA"):
    return {"noticeId": f"n{i:04d}", "type": ntype, "classificationCode": psc, "naicsCode": "541611",
            "typeOfSetAside": "SBA" if i % 2 else "NONE", "fullParentPathName": f"{dept}.{agency}.OFFICE {i}",
            "resourceLinks": [f"https://sam.gov/api/prod/opps/v3/opportunities/resources/files/f{i}/download"]
            * links or None, "postedDate": "2026-12-14",
            "placeOfPerformance": {"country": {"code": country, "name": "X"}} if country else None,
            "pointOfContact": [{"fullName": "Jane Officer", "email": "jane@agency.invalid"}]}


def many():
    """90 candidates over 6 departments of 4 agencies each, plus notices that must be left out."""
    o, k = [], []
    for i in range(90):
        dept, ag = f"DEPT {i % 6}", f"DEPT {i % 6} AGENCY {(i // 6) % 4}"
        (o if i % 2 else k).append(notice(i, "Solicitation" if i % 2 else "Combined Synopsis/Solicitation",
                                          dept=dept, agency=ag, country="USA" if i % 7 else None))
    o += [notice(900, psc="6515"), notice(901, links=0), notice(902, psc=None),
          notice(903, ntype="Award Notice"), notice(904, psc="Y1AA"), notice(905, psc="Z2AA"),
          notice(906, psc="X1AA"), notice(907, psc="AJ12"), notice(908, psc="E1PZ"),
          notice(909, country="PAK"), notice(910)]                 # 910: in the earlier round's sets
    return {"o": o, "k": k}


def opener_for(by_type, totals=None, seen=None):
    def opener(request, timeout):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(request.full_url).query))
        if seen is not None:
            seen.append(q)
        data = by_type[q["ptype"]]
        total = (totals or {}).get(q["ptype"], len(data))
        return FakeResponse(200, {}, json.dumps({"totalRecords": total, "opportunitiesData": data}))
    return opener


def rounds_in(tmp_path):
    """Round 1 already made (its sets file holds n0910); round 2 current, as in pool.ROUNDS."""
    earlier = tmp_path / "sets.json"
    earlier.write_text(json.dumps({"development": ["n0910"], "held_out": [], "reserves": []}), encoding="utf-8")
    r = {k: dict(v) for k, v in pool.ROUNDS.items()}
    r[1].update(pool_dir=str(tmp_path / "pool"), sets=str(earlier), earlier=[])
    r[2].update(pool_dir=str(tmp_path / "pool2"), sets=str(tmp_path / "sets2.json"), earlier=[str(earlier)])
    r[3].update(pool_dir=str(tmp_path / "pool3"), sets=str(tmp_path / "sets3.json"),
                earlier=[str(earlier), str(tmp_path / "sets2.json")])
    return r


def run(tmp_path, argv=(), rounds=None, current=2, **kw):
    env = tmp_path / ".env"
    env.write_text(f"SAM_API_KEY={KEY}", encoding="utf-8")
    out = tmp_path / "pool.txt"
    code = pool.main(["--out", str(out), *argv], env_path=str(env), rounds=rounds or rounds_in(tmp_path),
                     current=current, **kw)
    return code, (out.read_text(encoding="utf-8") if out.exists() else "")


def test_round_rules_are_fixed():
    assert pool.CURRENT == 3
    r3 = pool.ROUNDS[3]
    assert r3["window"] == ("12/16/2026", "12/16/2026") and r3["seed"] == "gbc6c|" and r3["sizes"] == (0, 10, 10)
    assert r3["exclude_psc"] == "AEXYZ" and r3["us_only"] and len(r3["earlier"]) == 2
    assert pool.ROUNDS[2]["sizes"] == pool.ROUNDS[1]["sizes"] == (20, 20, 10)
    assert pool.ROUNDS[2]["window"] == ("12/14/2026", "12/14/2026") and pool.ROUNDS[2]["seed"] == "gbc6b|"
    assert pool.ROUNDS[2]["exclude_psc"] == "AEXYZ" and pool.ROUNDS[2]["us_only"]
    assert pool.ROUNDS[1]["window"] == ("12/15/2026", "12/15/2026") and pool.ROUNDS[1]["seed"] == "gbc6|"


def test_candidate_rule_round_2():
    r2, r1 = pool.ROUNDS[2], pool.ROUNDS[1]
    assert pool.is_candidate(notice(1), r2) and pool.is_candidate(notice(1, country=None), r2)
    for bad in (notice(1, psc="6515"), notice(1, links=0), notice(1, psc=None), notice(1, ntype="Award Notice"),
                notice(1, psc="Y1AA"), notice(1, psc="z2aa"), notice(1, psc="X1AA"), notice(1, psc="AJ12"),
                notice(1, psc="E1PZ"), notice(1, country="PAK")):
        assert not pool.is_candidate(bad, r2)
    assert pool.is_candidate(notice(1, psc="Y1AA", country="PAK"), r1)       # round 1 kept them
    assert pool.agency(notice(1)) == "DEPT OF THE ARMY"


def test_split_caps_and_determinism():
    pages = [{"opportunitiesData": many()["o"] + many()["k"]}]
    rows = pool.candidates(pages, pool.ROUNDS[2], {"n0910"})
    assert len(rows) == 90 and all("country" in r for r in rows)
    dev, held, res = pool.split(rows, "gbc6b|")
    assert (len(dev), len(held), len(res)) == (20, 20, 10)
    chosen = dev + held + res
    assert len({r["noticeId"] for r in chosen}) == 50
    assert max(Counter(r["agency"] for r in chosen).values()) <= 3
    assert max(Counter(r["department"] for r in chosen).values()) <= 10
    assert pool.split(list(reversed(rows)), "gbc6b|") == (dev, held, res)
    assert pool.split(rows, "gbc6|") != (dev, held, res)                      # the seed matters


def test_run_round_2_and_offline_check(tmp_path):
    seen = []
    code, report = run(tmp_path, opener=opener_for(many(), seen=seen))
    assert code == 0 and [q["ptype"] for q in seen] == ["o", "k"]
    assert all(q["postedFrom"] == "12/14/2026" and q["postedTo"] == "12/14/2026" for q in seen)
    assert "requests made: 2" in report and "candidates: 90" in report and KEY not in report
    assert "notices of earlier rounds left out: 1" in report
    sets = json.loads((tmp_path / "sets2.json").read_text(encoding="utf-8"))
    assert sets["rule"].startswith("round 2; order by sha256('gbc6b|'")
    for nid in sets["development"]:
        assert nid in report
    for nid in sets["held_out"] + sets["reserves"]:
        assert nid not in report
    for name in ("search-o.json", "search-k.json", "candidates.json"):
        text = (tmp_path / "pool2" / name).read_text(encoding="utf-8")
        assert "Jane" not in text and "pointOfContact" not in text and KEY not in text
    assert run(tmp_path, opener=opener_for(many()))[0] == 2                   # made once
    seen2 = []
    code, report = run(tmp_path, ["--offline"], opener=opener_for(many(), seen=seen2))
    assert code == 0 and seen2 == [] and "requests made: 0" in report
    assert "candidates.json matches the saved pages: True" in report and "sets file matches the rule: True" in report


def test_round_1_offline_check_reproduces_its_old_files(tmp_path):
    """Round 1's files as the old pool.py wrote them (no country field, rule text without a round prefix)."""
    r = rounds_in(tmp_path)
    r[1]["sets"] = str(tmp_path / "old_sets.json")
    os.makedirs(r[1]["pool_dir"])
    pages = {"o": many()["o"], "k": many()["k"]}
    for code, data in pages.items():
        with open(os.path.join(r[1]["pool_dir"], f"search-{code}.json"), "wb") as f:
            f.write(pool.canonical({"opportunitiesData": data}))
    old_rows = [{k: v for k, v in row.items() if k != "country"}
                for row in pool.candidates(list(({"opportunitiesData": d} for d in pages.values())), r[1])]
    assert all("country" not in row for row in old_rows)
    with open(os.path.join(r[1]["pool_dir"], "candidates.json"), "wb") as f:
        f.write(pool.canonical(old_rows))
    dev, held, res = pool.split(old_rows, "gbc6|")
    old_sets = {"rule": "order by sha256('gbc6|' + noticeId); caps 3 per agency, 10 per department; first 20 "
                        "development, next 20 held out, next 10 reserves",
                "window": ["12/15/2026", "12/15/2026"], "candidates_sha256": pool.sha(pool.canonical(old_rows)),
                "development": [x["noticeId"] for x in dev], "held_out": [x["noticeId"] for x in held],
                "reserves": [x["noticeId"] for x in res]}
    with open(r[1]["sets"], "wb") as f:
        f.write(pool.canonical(old_sets))
    code, report = run(tmp_path, ["--offline", "--round", "1"], rounds=r)
    assert "candidates.json matches the saved pages: True" in report and "sets file matches the rule: True" in report


def test_only_current_round_is_made(tmp_path):
    assert run(tmp_path, ["--round", "1"], opener=opener_for(many()))[0] == 2


def test_replace(tmp_path, capsys):
    run(tmp_path, opener=opener_for(many()))
    sets_path = str(tmp_path / "sets2.json")
    sets = json.loads(open(sets_path, encoding="utf-8").read())
    code, report = run(tmp_path, ["--replace", "development:17"])
    assert code == 0 and sets["development"][16] in report and sets["reserves"][0] in report
    code, report = run(tmp_path, ["--replace", "held_out:7"])
    assert code == 0 and "reserve 2 (IDs not shown)" in report
    assert sets["held_out"][6] not in report and sets["reserves"][1] not in report
    eff = pool.effective_sets(sets_path)
    assert eff["development"][16] == sets["reserves"][0] and eff["held_out"][6] == sets["reserves"][1]
    assert json.loads(open(sets_path, encoding="utf-8").read()) == sets       # the sets file is never rewritten
    assert run(tmp_path, ["--replace", "development:17"])[0] == 2             # once per position
    assert run(tmp_path, ["--replace", "testing:3"])[0] == 2


def test_stops_when_a_page_is_not_the_whole_window(tmp_path):
    code, report = run(tmp_path, opener=opener_for(many(), totals={"k": 1500}))
    assert code == 1 and "Stopped before choosing anything" in report and "1500" in report
    assert not (tmp_path / "sets2.json").exists() and not (tmp_path / "pool2").exists()


def test_not_enough(tmp_path):
    code, report = run(tmp_path, opener=opener_for({"o": [notice(i) for i in range(30)], "k": []}))
    assert code == 1 and "NOT ENOUGH" in report and "no sets file written" in report
    assert not (tmp_path / "sets2.json").exists()


def test_offline_before_any_pool(tmp_path, capsys):
    code, _ = run(tmp_path, ["--offline"])
    assert code == 2 and "Nothing to check" in capsys.readouterr().out


def test_round_3_adds_held_out_only(tmp_path):
    run(tmp_path, opener=opener_for(many()))                                 # round 2 first
    s2 = json.loads((tmp_path / "sets2.json").read_text(encoding="utf-8"))
    extra = {"o": [notice(1000 + i, dept=f"D{i % 8}", agency=f"A{i % 16}") for i in range(40)],
             "k": many()["k"]}                                                # many()["k"] are all in round 2
    code, report = run(tmp_path, opener=opener_for(extra), current=3)
    assert code == 0 and "development: 0" in report and "held out: 10" in report and "reserves: 10" in report
    s3 = json.loads((tmp_path / "sets3.json").read_text(encoding="utf-8"))
    assert s3["development"] == [] and len(s3["held_out"]) == 10 and len(s3["reserves"]) == 10
    chosen2 = set(s2["development"] + s2["held_out"] + s2["reserves"])
    assert not chosen2 & set(s3["held_out"] + s3["reserves"])
    assert s3["rule"].startswith("round 3; order by sha256('gbc6c|'") and "first 0 development, next 10 held" in s3["rule"]
    code, report = run(tmp_path, ["--offline"], current=3)
    assert "sets file matches the rule: True" in report
    code, report = run(tmp_path, ["--offline", "--round", "2"], current=3)
    assert "sets file matches the rule: True" in report
    assert run(tmp_path, ["--replace", "held_out:11"], current=3)[0] == 2      # only 10 positions
    code, report = run(tmp_path, ["--replace", "held_out:10"], current=3)
    assert code == 0 and "(IDs not shown)" in report
