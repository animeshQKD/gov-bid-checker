r"""
run_criteria.py - Phase 2: run criteria.py on development notices, by their position in the round's
development set (never a held-out notice: it cannot name one).

    python run_criteria.py --positions 1,2          # round 2's development notices 1 and 2
    python run_criteria.py --positions 6 --ocr      # with OCR for pages without a text layer

For each notice it writes results\criteria-r2-dev06.json (the rows, the report, the model calls and tokens)
and results\criteria-r2-dev06.txt (the rows to read, then the rows code dropped and why, with e-mail
addresses and phone numbers hidden), and prints the report. results\ is git-ignored. The models are llm.py's chain (DECISIONS.md, D6): it makes
model calls, which cost Hugging Face credits: on 2026-12-17 development notices 1 and 2 took 25 calls,
62,283 input and 79,707 output tokens: at most $0.0181 at the prices of 2026-11-23 (D6).
Before any criteria call it asks the main model (HF_MODEL) for one word and shows its full error if it
fails; it then stops, and after a notice that a backup model answered in part it warns and stops, unless
--allow-fallback is given: a run answered by a backup does not measure the main model.
"""
import argparse
import json
import os
import sys
import time

import criteria
import notice
import passages
import pool


def write(rows, report, nid, out_base):
    os.makedirs(os.path.dirname(out_base) or ".", exist_ok=True)
    with open(out_base + ".json", "w", encoding="utf-8") as f:
        json.dump({"notice": nid, "files_version": criteria.FILES_VERSION, "report": report, "rows": rows}, f,
                  ensure_ascii=False, indent=1)
    lines = [f"Notice {nid}: {len(rows)} criteria (criteria.py {criteria.FILES_VERSION})", ""]
    for r in rows:
        lines.append(f"{r['No.']}. [{r['Kind']}] {criteria.mask(r['Requirement as written'])}")
        lines.append(f"    {r['File']}, {r['Place']}" + (f", under {criteria.mask(r['Heading'])}" if r["Heading"] else ""))
        extra = [f"{k}: {criteria.mask(r[k])}" for k in ("Threshold", "Unit", "Scale", "Period", "Documents asked",
                                                          "Notes") if r.get(k)]
        extra.append(f"mandatory {r['Mandatory']}; {r['How decided']}")
        lines.append("    " + "; ".join(extra))
    dropped = report.get("dropped rows", [])
    if dropped:
        lines += ["", f"Dropped by code ({len(dropped)}): the model's rows that failed a check"]
        for d in dropped:
            lines.append(f"  - {d['passage']} [{d['kind']}] {d['why']}: {criteria.mask(d['requirement'])}")
    moved = report.get("moved rows", [])
    if moved:
        lines += ["", f"Moved by code ({len(moved)}): quotes not in the passage the model named, found in one other"]
        for d in moved:
            lines.append(f"  - {d['named']} -> {d['found in']}: {criteria.mask(d['requirement'])[:160]}")
    with open(out_base + ".txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv=None, docs_dir="documents", rounds=None, model=None, results_dir="results"):
    parser = argparse.ArgumentParser(description="criteria.py on development notices (by position).")
    parser.add_argument("--round", type=int, default=2)
    parser.add_argument("--positions", required=True, help="development positions, e.g. 1,2,6")
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--allow-fallback", action="store_true",
                        help="go on when the main model fails and a backup answers (the run then does not "
                             "measure the main model)")
    args = parser.parse_args(argv)
    rule = (rounds or pool.ROUNDS)[args.round]
    dev = pool.effective_sets(rule["sets"])["development"]
    try:
        positions = [int(x) for x in args.positions.split(",") if x.strip()]
    except ValueError:
        print("--positions wants numbers, e.g. 1,2,6")
        return 2
    if not positions or any(not 1 <= p <= len(dev) for p in positions):
        print(f"--positions must be from 1 to {len(dev)} (development notices only)")
        return 2
    if model is None:
        import llm
        if os.getenv("USE_HF", "0") == "1":
            main_name = os.getenv("HF_MODEL", llm.DEFAULT_HF_MODEL).strip()
            try:                                  # one tiny call to the main model alone, its full error shown
                llm.hf_chat_model(main_name, max_tokens=criteria.MAX_TOKENS).invoke("Reply with the single word OK.")
            except Exception as e:  # noqa: BLE001
                print(f"The main model {main_name} did not answer: {type(e).__name__}: {str(e)[:600]}")
                if not args.allow_fallback:
                    print("Stopped before any criteria call: a backup model would answer instead, and the run "
                          "would not measure the main model. Try again later, or add --allow-fallback.")
                    return 3
        model = llm.text_llm(max_tokens=criteria.MAX_TOKENS)
        usage = llm.USAGE
    else:
        usage = {}
    for pos in positions:
        nid = dev[pos - 1]
        folder = os.path.join(docs_dir, nid)
        with open(os.path.join(folder, "notice.json"), encoding="utf-8") as f:
            facts = notice.facts(json.load(f))
        before = (usage.get("input_tokens", 0), usage.get("output_tokens", 0))
        calls_before = dict(usage.get("by_provider", {}))
        t0 = time.time()
        ps = passages.notice_passages(folder, args.ocr)
        rows, report = criteria.extract(ps, facts, model)
        report["seconds"] = round(time.time() - t0, 1)
        report["input tokens"] = usage.get("input_tokens", 0) - before[0]
        report["output tokens"] = usage.get("output_tokens", 0) - before[1]
        report["providers so far"] = dict(usage.get("by_provider", {}))
        base = os.path.join(results_dir, f"criteria-r{args.round}-dev{pos:02d}")
        write(rows, report, nid, base)
        print(f"development {pos} ({nid}): " + "; ".join(f"{k} {v}" for k, v in report.items()
                                                         if k not in ("dropped rows", "moved rows")))
        print(f"  -> {base}.txt")
        backup = fallback_calls(calls_before, usage.get("by_provider", {}))
        if backup:
            print(f"  WARNING: {sum(backup.values())} of {report['calls']} calls of this notice were answered by "
                  f"a backup model ({', '.join(f'{k} {v}' for k, v in backup.items())}): not a measure of the "
                  f"main model")
            if not args.allow_fallback and pos != positions[-1]:
                print("  Stopped here (add --allow-fallback to go on).")
                return 3
    return 0


def fallback_calls(before: dict, after: dict) -> dict:
    """Calls answered, between two counts of llm.USAGE['by_provider'], by any provider but the main
    Hugging Face model (named "HF <model>"; the backups are "HF backup ...", "Groq ...")."""
    out = {}
    for name, n in after.items():
        d = n - before.get(name, 0)
        if d and not (name.startswith("HF ") and not name.startswith("HF backup")):
            out[name] = d
    return out


if __name__ == "__main__":
    sys.exit(main())
