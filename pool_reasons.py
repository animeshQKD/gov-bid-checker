r"""
pool_reasons.py - Phase 0: why notices of a pool round were or were not candidates, as counts only, with NO
request to SAM.gov (DECISIONS.md, D7).

    python pool_reasons.py              # the current round
    python pool_reasons.py --round 1

For every notice on the round's saved pages it gives the first rule the notice fails, in this order: not of
the requested current type, no PSC, a PSC starting with a digit (a product), a PSC letter the round excludes,
a place of performance outside the United States (round 2), no attachment link, a notice of an earlier round;
otherwise it is a candidate. It also counts the place-of-performance country codes as the API wrote them and
the PSC letters of the candidates. No notice ID, title or link is printed. It writes pool_reasons.txt.
"""
import argparse
import json
import os
import sys
from collections import Counter

import pool


def reason(notice, rule, excluded):
    psc = (notice.get("classificationCode") or "").strip()
    if notice.get("type") not in dict(pool.PTYPES).values():
        return "not of the requested type"
    if not psc:
        return "no PSC"
    if not psc[:1].isalpha():
        return "PSC starts with a digit (a product)"
    if psc[:1].upper() in rule["exclude_psc"]:
        return f"PSC letter {psc[:1].upper()} excluded"
    if rule["us_only"] and pool.country(notice) not in (None, "USA"):
        return "place of performance outside the United States"
    if not pool.links(notice):
        return "no attachment link"
    if notice.get("noticeId") in excluded:
        return "a notice of an earlier round"
    return "candidate"


def report(pages, rule, excluded):
    reasons, countries, letters, by_type = Counter(), Counter(), Counter(), Counter()
    for page in pages:
        for n in page.get("opportunitiesData") or []:
            r = reason(n, rule, excluded)
            reasons[r] += 1
            by_type[(n.get("type"), r == "candidate")] += 1
            countries[repr(pool.country(n))] += 1
            if r == "candidate":
                letters[(n.get("classificationCode") or "?")[:1]] += 1
    total = sum(reasons.values())
    lines = [f"notices on the saved pages: {total}", "", "first rule failed:"]
    lines += [f"  {v:5d}  {k}" for k, v in reasons.most_common()]
    lines += ["", "candidates by type:"]
    lines += [f"  {by_type[(t, True)]:5d} of {by_type[(t, True)] + by_type[(t, False)]:5d}  {t}"
              for t in dict(pool.PTYPES).values()]
    lines += ["", "place-of-performance country code as written (None: not given):"]
    lines += [f"  {v:5d}  {k}" for k, v in countries.most_common()]
    lines += ["", "candidates by PSC letter: " + "; ".join(f"{v} {k}" for k, v in letters.most_common())]
    return lines


def main(argv=None, rounds=None):
    parser = argparse.ArgumentParser(description="Why notices were or were not candidates (counts only).")
    parser.add_argument("--round", type=int, default=pool.CURRENT)
    parser.add_argument("--out", default="pool_reasons.txt")
    args = parser.parse_args(argv)
    rule = (rounds or pool.ROUNDS)[args.round]
    pages = []
    for code, _ in pool.PTYPES:
        with open(os.path.join(rule["pool_dir"], f"search-{code}.json"), encoding="utf-8") as f:
            pages.append(json.load(f))
    lines = [f"pool_reasons.py, round {args.round}, requests made: 0", *report(pages, rule, pool.earlier_ids(rule))]
    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
