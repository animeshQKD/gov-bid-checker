r"""
pool.py - Phase 0: the pool of solicitations and its fixed split into 20 development and 20 held out
(DECISIONS.md, D7). Each round's rule is fixed in ROUNDS before that round is searched; round 3 is current (10 more held out
and 10 reserves; development comes from round 2).

    python pool.py                         # makes the current round, once (two requests)
    python pool.py --offline               # no request: rebuilds the current round from its saved pages, checks it
    python pool.py --offline --round 2     # the same check for round 2 (12/14/2026, 20 development, 10 held out)
    python pool.py --offline --round 1     # the same check for round 1 (12/15/2026, kept as made)
    python pool.py --replace development:17   # D7's replacement rule: position 17 of development -> next reserve
    python pool.py --replace held_out:7       # the same for a held-out position; prints no held-out ID

A live run makes exactly TWO requests to the Get Opportunities API (D11): ptype=o and ptype=k, both posted in
the round's window. Then, with no request:
  1. keeps the candidates: current type Solicitation or Combined Synopsis/Solicitation; a PSC starting with a
     letter that the round does not exclude (round 2 excludes A research and development, E purchase of
     structures, X lease or rental of structures, Y construction, Z maintenance, repair or alteration of
     structures: the PSC Manual's category names, D2); in round 2 a place of performance in the United States
     when the notice names a country; at least one attachment link; and no notice of an earlier round;
  2. writes them to the round's candidates.json and prints its SHA-256: the pool is frozen there, before any
     document is opened;
  3. orders the candidates by the SHA-256 of the round's seed + notice ID and walks that order, skipping a
     notice whose agency already has 3 chosen or whose department already has 10, until the round's sizes
     are filled (rounds 1 and 2: 20 development, 20 held out, 10 reserves; round 3: 10 held out, 10
     reserves); a live round that cannot fill its development and held-out sets writes no sets file;
  4. writes the round's sets file.

It prints counts for both sets and the development notice IDs; the held-out set is shown as counts and its
SHA-256 only (working rule 12). If a type has more notices in the window than one page holds, it stops before
choosing anything. Replacements are kept in a separate file next to the sets file, which is never rewritten.
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.request
from collections import Counter

import probe_sam as ps

DOCS = "documents"
ROUNDS = {
    1: {"window": ("12/15/2026", "12/15/2026"), "seed": "gbc6|", "exclude_psc": "", "us_only": False,
        "pool_dir": os.path.join(DOCS, "pool"), "sets": os.path.join(DOCS, "sets.json"), "earlier": [],
        "sizes": (20, 20, 10)},
    2: {"window": ("12/14/2026", "12/14/2026"), "seed": "gbc6b|", "exclude_psc": "AEXYZ", "us_only": True,
        "pool_dir": os.path.join(DOCS, "pool2"), "sets": os.path.join(DOCS, "sets2.json"),
        "earlier": [os.path.join(DOCS, "sets.json")], "sizes": (20, 20, 10)},
    # round 3 (fixed 2026-12-17): round 2 gave 20 development but only 10 held out; round 3 adds 10 held out
    # and 10 reserves, no development
    3: {"window": ("12/16/2026", "12/16/2026"), "seed": "gbc6c|", "exclude_psc": "AEXYZ", "us_only": True,
        "pool_dir": os.path.join(DOCS, "pool3"), "sets": os.path.join(DOCS, "sets3.json"),
        "earlier": [os.path.join(DOCS, "sets.json"), os.path.join(DOCS, "sets2.json")], "sizes": (0, 10, 10)},
}
CURRENT = 3
PTYPES = (("o", "Solicitation"), ("k", "Combined Synopsis/Solicitation"))
N_DEV, N_HELD, N_RESERVE = 20, 20, 10
CAP_AGENCY, CAP_DEPARTMENT = 3, 10
SET_NAMES = ("development", "held_out")
# the current round's files, for the modules that import them
POOL_DIR, SETS_PATH = ROUNDS[CURRENT]["pool_dir"], ROUNDS[CURRENT]["sets"]


def agency(notice):
    """Second level of fullParentPathName (for example DEPT OF THE ARMY); the department if there is none."""
    parts = [p.strip() for p in (notice.get("fullParentPathName") or "").split(".")]
    return parts[1] if len(parts) > 1 and parts[1] else ps.department(notice)


def links(notice):
    return [u for u in (notice.get("resourceLinks") or []) if isinstance(u, str) and u.startswith("http")]


def country(notice):
    pop = notice.get("placeOfPerformance") or {}
    c = pop.get("country") if isinstance(pop, dict) else None
    return (c.get("code") if isinstance(c, dict) else c) or None


def is_candidate(notice, rule):
    psc = (notice.get("classificationCode") or "").strip()
    first = psc[:1].upper()
    if notice.get("type") not in dict(PTYPES).values() or not first.isalpha() or first in rule["exclude_psc"]:
        return False
    if rule["us_only"] and country(notice) not in (None, "USA"):
        return False
    return bool(links(notice))


def candidate_row(notice, rule):
    row = {"noticeId": notice["noticeId"], "type": notice.get("type"),
            "psc": notice.get("classificationCode"), "naics": notice.get("naicsCode"),
            "setAside": notice.get("typeOfSetAside") or None, "department": ps.department(notice),
            "agency": agency(notice), "attachmentLinks": len(links(notice)),
            "postedDate": notice.get("postedDate")}
    if rule["us_only"]:
        row["country"] = country(notice)                 # round 1's rows had no country field
    return row


def earlier_ids(rule):
    ids = set()
    for path in rule["earlier"]:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
        ids.update(s["development"] + s["held_out"] + s["reserves"])
    return ids


def candidates(pages, rule, excluded=frozenset()):
    """Candidate rows from the saved pages, one per notice ID, sorted by notice ID."""
    rows = {}
    for page in pages:
        for n in page.get("opportunitiesData") or []:
            nid = n.get("noticeId")
            if nid and nid not in excluded and is_candidate(n, rule):
                rows[nid] = candidate_row(n, rule)
    return [rows[k] for k in sorted(rows)]


def order_key(notice_id, seed):
    return hashlib.sha256((seed + notice_id).encode("utf-8")).hexdigest()


def split(rows, seed, sizes=(N_DEV, N_HELD, N_RESERVE)):
    """(development, held out, reserves) by the fixed rule of D7; sizes = (development, held out, reserves)."""
    n_dev, n_held, n_res = sizes
    chosen, per_agency, per_dept = [], Counter(), Counter()
    for row in sorted(rows, key=lambda r: order_key(r["noticeId"], seed)):
        if per_agency[row["agency"]] >= CAP_AGENCY or per_dept[row["department"]] >= CAP_DEPARTMENT:
            continue
        chosen.append(row)
        per_agency[row["agency"]] += 1
        per_dept[row["department"]] += 1
        if len(chosen) == n_dev + n_held + n_res:
            break
    return chosen[:n_dev], chosen[n_dev:n_dev + n_held], chosen[n_dev + n_held:]


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def counts(title, rows):
    out = [f"{title}: {len(rows)}"]
    for field in ("type", "setAside", "department"):
        c = Counter(r[field] or "(none)" for r in rows)
        out.append(f"  by {field}: " + "; ".join(f"{v} {k}" for k, v in c.most_common()))
    out.append("  by PSC letter: " + "; ".join(f"{v} {k}" for k, v in
                                               Counter((r["psc"] or "?")[:1] for r in rows).most_common()))
    return out


def replacements_path(sets_path):
    return os.path.splitext(sets_path)[0] + "-replacements.json"


def effective_sets(sets_path):
    """The sets with every recorded replacement applied (position by position)."""
    with open(sets_path, encoding="utf-8") as f:
        sets = json.load(f)
    out = {name: list(sets[name]) for name in SET_NAMES}
    rpath = replacements_path(sets_path)
    if os.path.exists(rpath):
        with open(rpath, encoding="utf-8") as f:
            for r in json.load(f):
                out[r["set"]][r["position"] - 1] = r["by"]
    return out


def replace(spec, sets_path):
    """D7's replacement rule: the given position takes the first unused reserve. Returns report lines."""
    set_name, _, pos = spec.partition(":")
    with open(sets_path, encoding="utf-8") as f:
        sets = json.load(f)
    if set_name not in SET_NAMES or not pos.isdigit() or not 1 <= int(pos) <= len(sets.get(set_name, [])):
        raise ValueError(f"--replace wants development:N or held_out:N with N a position in that set, not {spec!r}")
    pos = int(pos)
    rpath = replacements_path(sets_path)
    done = []
    if os.path.exists(rpath):
        with open(rpath, encoding="utf-8") as f:
            done = json.load(f)
    if any(r["set"] == set_name and r["position"] == pos for r in done):
        raise ValueError(f"{set_name} position {pos} was already replaced")
    used = {r["by"] for r in done}
    unused = [i for i, nid in enumerate(sets["reserves"], start=1) if nid not in used]
    if not unused:
        raise ValueError("no reserve left")
    k = unused[0]
    current = effective_sets(sets_path)[set_name][pos - 1]
    done.append({"set": set_name, "position": pos, "replaced": current, "by": sets["reserves"][k - 1],
                 "reserve": k})
    with open(rpath, "wb") as f:
        f.write(canonical(done))
    if set_name == "development":
        return [f"development position {pos}: {current} replaced by reserve {k}, {sets['reserves'][k - 1]}"]
    return [f"held_out position {pos} replaced by reserve {k} (IDs not shown)"]


def search(key, opener, rule):
    """Two requests. Returns (pages, problems); a problem stops the run before anything is chosen."""
    pages, problems = [], []
    for code, name in PTYPES:
        params = ps.build_params(key, *rule["window"], ps.MAX_LIMIT)
        params["ptype"] = code
        status, _, body = ps.fetch(params, opener)
        if status != 200:
            problems.append(f"ptype={code}: HTTP {status}: {ps.redact(body[:300], key)}")
            continue
        data = json.loads(body)
        data["opportunitiesData"] = [ps.strip_contacts(n) for n in data.get("opportunitiesData") or []]
        total, got = data.get("totalRecords") or 0, len(data["opportunitiesData"])
        if total > got:
            problems.append(f"ptype={code}: {total} notices in the window but {got} on the page")
        other = Counter(n.get("type") for n in data["opportunitiesData"] if n.get("type") != name)
        data["_probe"] = {"ptype": code, "window": list(rule["window"]), "totalRecords": total, "onPage": got,
                          "otherCurrentTypes": dict(other)}
        pages.append(data)
    return pages, problems


def write_report(lines, out, key=None):
    text = (ps.redact("\n".join(lines), key) if key else "\n".join(lines)) + "\n"
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {out})")


def main(argv=None, opener=urllib.request.urlopen, env_path=".env", rounds=None, current=None):
    parser = argparse.ArgumentParser(description="The pool and its fixed split (D7).")
    parser.add_argument("--offline", action="store_true", help="no request: rebuild from the saved pages")
    current = current or CURRENT
    parser.add_argument("--round", type=int, default=current)
    parser.add_argument("--replace", metavar="SET:POSITION", help="apply D7's replacement rule to one position")
    parser.add_argument("--out", default=None, help="default pool.txt, pool_offline.txt or pool_replace.txt")
    args = parser.parse_args(argv)
    rounds = rounds or ROUNDS
    if args.round not in rounds:
        print(f"No round {args.round}.")
        return 2
    rule = rounds[args.round]
    pool_dir, sets_path = rule["pool_dir"], rule["sets"]
    page_paths = [os.path.join(pool_dir, f"search-{code}.json") for code, _ in PTYPES]
    cand_path = os.path.join(pool_dir, "candidates.json")

    if args.replace:
        out = args.out or "pool_replace.txt"
        if not os.path.exists(sets_path):
            print(f"No {sets_path}: make the pool first.")
            return 2
        try:
            lines = replace(args.replace, sets_path)
        except ValueError as err:
            print(f"Not done: {err}")
            return 2
        write_report([f"pool.py --replace, round {args.round}, requests made: 0", *lines], out)
        return 0

    out = args.out or ("pool_offline.txt" if args.offline else "pool.txt")
    key = None
    if args.offline:
        missing = [p for p in page_paths + [cand_path, sets_path] if not os.path.exists(p)]
        if missing:
            print("Nothing to check: no pool was made yet (missing " + ", ".join(missing) + ").")
            return 2
        lines = [f"pool.py --offline, round {args.round}, requests made: 0"]
        pages = []
        for p in page_paths:
            with open(p, encoding="utf-8") as f:
                pages.append(json.load(f))
    else:
        if args.round != current:
            print(f"Only the current round ({current}) can be made; use --offline for round {args.round}.")
            return 2
        key = ps.read_key(env_path)
        if not key:
            print("No SAM_API_KEY in .env.")
            return 2
        if os.path.exists(sets_path):
            print(f"{sets_path} exists: the split is made once. Use --offline to check it.")
            return 2
        pages, problems = search(key, opener, rule)
        lines = [f"pool.py, round {args.round}, window {rule['window'][0]} to {rule['window'][1]}, "
                 f"requests made: {len(PTYPES)}"]
        for page in pages:
            pr = page["_probe"]
            lines.append(f"  ptype={pr['ptype']}: totalRecords {pr['totalRecords']}, on page {pr['onPage']}, "
                         f"other current types {pr['otherCurrentTypes'] or 'none'}")
        if problems:
            write_report(lines + ["Stopped before choosing anything:"] + [f"  {p}" for p in problems], out, key)
            return 1
        os.makedirs(pool_dir, exist_ok=True)
        for page, p in zip(pages, page_paths):
            with open(p, "wb") as f:
                f.write(ps.redact(canonical(page).decode("utf-8"), key).encode("utf-8"))

    excluded = earlier_ids(rule)
    rows = candidates(pages, rule, excluded)
    cand_raw = canonical(rows)
    if args.offline:
        with open(cand_path, "rb") as f:
            lines.append(f"candidates.json matches the saved pages: {f.read() == cand_raw}")
    else:
        with open(cand_path, "wb") as f:
            f.write(cand_raw)
    lines.append(f"notices of earlier rounds left out: {len(excluded)}")
    lines.append(f"candidates: {len(rows)}; candidates.json SHA-256 {sha(cand_raw)}")

    n_dev, n_held, n_res = rule["sizes"]
    dev, held, reserve = split(rows, rule["seed"], rule["sizes"])
    prefix = "" if args.round == 1 else f"round {args.round}; "       # round 1's text, kept as made
    sets = {"rule": f"{prefix}order by sha256('{rule['seed']}' + noticeId); caps {CAP_AGENCY} per "
                    f"agency, {CAP_DEPARTMENT} per department; first {n_dev} development, next {n_held} held "
                    f"out, next {n_res} reserves",
            "window": list(rule["window"]), "candidates_sha256": sha(cand_raw),
            "development": [r["noticeId"] for r in dev], "held_out": [r["noticeId"] for r in held],
            "reserves": [r["noticeId"] for r in reserve]}
    held_sha = sha(canonical(sets["held_out"]))
    enough = len(dev) + len(held) == n_dev + n_held
    if not args.offline and not enough:
        # since 2026-12-17: a round short of 40 is not frozen (round 2 was, before this check existed)
        write_report(lines + [f"NOT ENOUGH candidates under the caps: {len(dev) + len(held)} of {n_dev + n_held}; "
                              "nothing chosen, no sets file written"], out, key)
        return 1
    if args.offline:
        with open(sets_path, encoding="utf-8") as f:
            lines.append(f"sets file matches the rule: {json.load(f) == sets}")
    else:
        with open(sets_path, "wb") as f:
            f.write(canonical(sets))
    lines += [""] + counts("development", dev) + [""] + counts("held out", held)
    lines += [f"  held-out IDs SHA-256: {held_sha}", "", f"reserves: {len(reserve)}", "",
              "development notice IDs:"] + [f"  {i:2d}. {r['noticeId']}  PSC {r['psc']}"
                                            for i, r in enumerate(dev, start=1)]
    if not enough:
        lines.append(f"NOT ENOUGH candidates under the caps: {len(dev) + len(held)} of {n_dev + n_held}")
    write_report(lines, out, key)
    return 0 if enough else 1


if __name__ == "__main__":
    sys.exit(main())
