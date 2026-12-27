r"""
run_check.py - Phase 5: the whole check of one notice from the Scout's results, for one profile, on the laptop.

    python run_check.py --notice cd23ec57f77e42bba298ac508417e1ab --profile profiles\firm_a.json
    python run_check.py --notice <id> --scout results\scout-20261221-1117.json --ocr

Reads the notice's record from the Scout's .json (the newest results\scout-*.json unless --scout is given). The first
run fetches the description (one SAM.gov request, SAM_API_KEY from .env) and the attachments (no key) into
documents\check\<noticeId>\ (git-ignored); a later run reuses that folder and makes no request. Then pipeline.check:
model calls through llm.py's chain, the main model checked first as in run_criteria.py, stopping if a backup answers
unless --allow-fallback. --reuse-rows takes the criteria rows the last run saved (results\check-<id8>-rows.json) and
makes only the judge's and the Writer's calls. Writes results\check-<first 8 of the ID>-<profile>.xlsx and .txt (the summary, each row's
verdict and working, the memo and the questions and checks; e-mails and phones hidden).
"""
import argparse
import glob
import json
import os
import sys

import company_profile
import criteria
import pipeline
import probe_sam as ps
import run_criteria


def newest_scout(results_dir):
    found = sorted(glob.glob(os.path.join(results_dir, "scout-*.json")))
    return found[-1] if found else None


def lines_of(nid, result, profile_name, calls, providers):
    r = result
    out = [f"run_check.py {pipeline.FILES_VERSION}: notice {nid}; profile {profile_name}; summary {r['summary']}",
           "criteria: " + "; ".join(f"{k} {v}" for k, v in r["report"].items() if k not in ("dropped rows",
                                                                                         "moved rows")),
           f"model calls {calls}; providers {providers}", ""]
    for row, v in zip(r["rows"], r["verdicts"]):
        out.append(f"{row['No.']}. [{row['Kind']}] {criteria.mask(row['Requirement as written'])[:200]}"
                   + ("  (Mandatory No: not in the summary)" if row.get("Mandatory", "Yes") == "No" else ""))
        out.append(f"    {v['Verdict']} | {criteria.mask(v.get('Working', ''))} | evidence: "
                   f"{criteria.mask(v.get('Company evidence', '-'))}")
    w = r["written"] or {}
    out += ["", "Memo (code):"] + [f"  {s}" for s, _ in w.get("memo", [])]
    out += ["", "Questions and checks:"] + [f"  R{no} for {who} ({by}): {criteria.mask(t)}" + (f"  [{note}]" if note
                                                                                            else "")
                                            for no, who, t, by, note in w.get("items", [])]
    if w.get("error"):
        out.append(f"  ({w['error']})")
    return out


def main(argv=None, docs_dir="documents", results_dir="results", env_path=".env", model=None, opener=None):
    parser = argparse.ArgumentParser(description="The whole check of one notice for one profile.")
    parser.add_argument("--notice", required=True, help="the notice ID, from the Scout's results")
    parser.add_argument("--scout", default="", help="the Scout's .json (default: the newest in results)")
    parser.add_argument("--profile", default=os.path.join("profiles", "firm_a.json"))
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--allow-fallback", action="store_true", help="go on when a backup model answers")
    parser.add_argument("--reuse-rows", action="store_true",
                        help="the criteria rows of the last run of this notice (no criteria call: only the judge "
                             "and the Writer)")
    args = parser.parse_args(argv)
    scout_path = args.scout or newest_scout(results_dir)
    if not scout_path or not os.path.exists(scout_path):
        print("No Scout results: run run_scout.py first, or give --scout.")
        return 2
    with open(scout_path, encoding="utf-8") as f:
        records = json.load(f)
    record = records.get(args.notice)
    if not record:
        print(f"{args.notice} is not in {scout_path}.")
        return 2
    profile = company_profile.load(args.profile)
    problems = company_profile.check(profile)
    if problems:
        print(f"{args.profile} has {len(problems)} problems: {problems[0]}")
        return 2
    folder = os.path.join(docs_dir, "check", args.notice)
    mpath = os.path.join(folder, "manifest.json")
    if os.path.exists(mpath):
        with open(mpath, encoding="utf-8") as f:
            manifest = json.load(f)
        print(f"using the files already in {folder} (no request)")
    else:
        key = ps.read_key(env_path)
        if not key:
            print("No SAM_API_KEY in .env (needed for the notice's description).")
            return 2
        manifest = pipeline.fetch(record, key, folder, opener)
        got = [e for e in manifest["files"] if e.get("file")]
        print(f"fetched: description HTTP {manifest['description'].get('status')} (1 request); attachments "
              f"{len(got)} of {len(manifest['files'])}" + (f"; {manifest['skipped']} not fetched (limit "
                                                              f"{pipeline.MAX_FILES})" if manifest["skipped"] else ""))
    usage = {}
    if model is None:
        import llm
        if os.getenv("USE_HF", "0") == "1":
            main_name = os.getenv("HF_MODEL", llm.DEFAULT_HF_MODEL).strip()
            try:
                llm.hf_chat_model(main_name, max_tokens=criteria.MAX_TOKENS).invoke("Reply with the single word OK.")
            except Exception as e:  # noqa: BLE001
                print(f"The main model {main_name} did not answer: {type(e).__name__}: {str(e)[:600]}")
                if not args.allow_fallback:
                    print("Stopped before any model call. Try again later, or add --allow-fallback.")
                    return 3
        model = llm.text_llm(max_tokens=max(criteria.MAX_TOKENS, pipeline.writer.MAX_TOKENS))
        usage = llm.USAGE
    os.makedirs(results_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(args.profile))[0]
    base = os.path.join(results_dir, f"check-{args.notice[:8]}-{stem}")
    rows_path = os.path.join(results_dir, f"check-{args.notice[:8]}-rows.json")
    rows = None
    if args.reuse_rows:
        if not os.path.exists(rows_path):
            print(f"No {rows_path}: run once without --reuse-rows.")
            return 2
        with open(rows_path, encoding="utf-8") as f:
            rows = json.load(f)["rows"]
    try:
        result = pipeline.check(folder, record, profile, model, args.ocr, excel_path=base + ".xlsx",
                                manifest=manifest, usage=usage, rows=rows)
    except PermissionError:
        print(f"{base}.xlsx could not be written (open in Excel? close it and run again)")
        return 1
    if rows is None:
        with open(rows_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"notice": args.notice, "criteria": criteria.FILES_VERSION, "rows": result["rows"]}, f,
                      ensure_ascii=False, indent=1)
    by = dict(usage.get("by_provider", {}))
    calls = sum(by.values())
    lines = lines_of(args.notice, result, stem, calls, by)
    with open(base + ".txt", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:3]))
    print(f"-> {base}.txt, {base}.xlsx")
    backup = run_criteria.fallback_calls({}, by)
    if backup:
        print(f"WARNING: a backup model answered ({backup}): not a measure of the main model")
    return 0


if __name__ == "__main__":
    sys.exit(main())
