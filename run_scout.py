r"""
run_scout.py - Phase 5: the Scout on the laptop, with SAM_API_KEY from .env (never from the command line).

    python run_scout.py --naics 561720                       # one request
    python run_scout.py --profile profiles\firm_a.json       # the codes the profile is small under (at most 3)
    python run_scout.py --naics 561720,561210 --days 14 --set-aside SBA

Writes results\scout-YYYYMMDD-HHMM.txt (the open service solicitations, soonest deadline first, and what was left
out and why) and results\scout-YYYYMMDD-HHMM.json (their records, contacts dropped), both git-ignored. One request
per NAICS code (scout.py); the key is never printed.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request

import company_profile
import probe_sam as ps
import scout


def main(argv=None, opener=urllib.request.urlopen, env_path=".env", results_dir="results", now=None):
    parser = argparse.ArgumentParser(description="Open service solicitations on SAM.gov for NAICS codes.")
    parser.add_argument("--naics", default="", help=f"codes, comma-separated, at most {scout.MAX_NAICS}")
    parser.add_argument("--profile", default="", help="a profile (.json or .xlsx): its small-under codes")
    parser.add_argument("--days", type=int, default=scout.DEFAULT_DAYS, help="posted in the last N days")
    parser.add_argument("--set-aside", default="", help="a set-aside code, for example SBA or SDVOSBC")
    args = parser.parse_args(argv)
    key = ps.read_key(env_path)
    if not key:
        print("No SAM_API_KEY in .env. Put it there in your own editor.")
        return 2
    codes = args.naics
    if args.profile:
        p = company_profile.load(args.profile)
        codes = scout.profile_naics(p)[:scout.MAX_NAICS]
        if not codes:
            print(f"{args.profile} names no NAICS code the firm is small under.")
            return 2
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        naics = scout.check_naics(codes)
        result = scout.search(key, naics, now, args.days, args.set_aside or None, opener)
    except ValueError as e:
        print(ps.redact(str(e), key))
        return 2
    lines = scout.report_lines(result, naics, args.days, now)
    os.makedirs(results_dir, exist_ok=True)
    stem = os.path.join(results_dir, f"scout-{now:%Y%m%d-%H%M}")
    with open(stem + ".txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(ps.redact("\n".join(lines), key) + "\n")
    with open(stem + ".json", "w", encoding="utf-8", newline="\n") as f:
        f.write(ps.redact(json.dumps(result["records"], ensure_ascii=False, indent=1, sort_keys=True), key))
    print("\n".join(ps.redact(x, key) for x in lines[:2] + lines[2:12]))
    if len(result["rows"]) > 10:
        print(f"  ... and {len(result['rows']) - 10} more in {stem}.txt")
    print(f"-> {stem}.txt, {stem}.json")
    return 0 if not result["problems"] else 1


if __name__ == "__main__":
    sys.exit(main())
