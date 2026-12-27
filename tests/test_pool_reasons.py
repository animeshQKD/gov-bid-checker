"""pool_reasons.py, offline, on invented notices."""
import json
import os

import pool
import pool_reasons as pr
from test_pool import notice, rounds_in


def test_reasons_in_order():
    r2 = pool.ROUNDS[2]
    cases = {"candidate": notice(1), "not of the requested type": notice(2, ntype="Award Notice"),
             "no PSC": notice(3, psc=None), "PSC starts with a digit (a product)": notice(4, psc="6515"),
             "PSC letter Y excluded": notice(5, psc="Y1AA"),
             "place of performance outside the United States": notice(6, country="PAK"),
             "no attachment link": notice(7, links=0), "a notice of an earlier round": notice(8)}
    for want, n in cases.items():
        assert pr.reason(n, r2, {"n0008"}) == want
    assert pr.reason(notice(5, psc="Y1AA", country="PAK"), r2, set()) == "PSC letter Y excluded"   # first rule


def test_report_counts_only(tmp_path):
    r = rounds_in(tmp_path)
    os.makedirs(r[2]["pool_dir"])
    o = [notice(1), notice(2, psc="6515"), notice(3, country="US"), notice(4, country=None)]
    k = [notice(5, ntype="Combined Synopsis/Solicitation", psc="J099")]
    for code, data in (("o", o), ("k", k)):
        with open(os.path.join(r[2]["pool_dir"], f"search-{code}.json"), "w") as f:
            json.dump({"opportunitiesData": data}, f)
    out = tmp_path / "r.txt"
    assert pr.main(["--out", str(out), "--round", "2"], rounds=r) == 0
    text = out.read_text(encoding="utf-8")
    assert "notices on the saved pages: 5" in text and "requests made: 0" in text
    assert "      3  candidate" in text and "      1  place of performance outside the United States" in text
    assert "      1  'US'" in text and "      1  None" in text
    assert "candidates by PSC letter: 2 R; 1 J" in text
    assert "    2 of     4  Solicitation" in text and "    1 of     1  Combined Synopsis/Solicitation" in text
    assert "n0001" not in text
