r"""
run_matching.py - Phase 3: the development notices' criteria rows against the three invented firms
(profiles\firm_a.json, firm_b.json, firm_c.json), by code. No SAM.gov request and no model call.

    python run_matching.py                       # round 2, development positions 1 to 20
    python run_matching.py --positions 1,5
    python run_matching.py --judge               # and the similarity judge: one model call per notice and firm
                                                 # that has past-performance rows (development only, like
                                                 # run_criteria.py: the paid OpenAI key is never needed)
    python run_matching.py --excel               # and each notice's matrix for each firm, an Excel file
    python run_matching.py --judge --write       # and the Writer: one model call per notice and firm, its memo
                                                 # and questions checked by code (implies --excel)

Reads results\criteria-r2-devNN.json (written by run_criteria.py) and documents\<noticeId>\notice.json (the
response deadline: the date checked against). Writes results\matching-r2-devNN.txt (each row's verdict for
each firm, with the firm's evidence and the working) and results\matching-r2-summary.txt (each notice's
summary for each firm, and the counts of verdicts); with --excel, also results\matrices\r2-devNN-firm_a.xlsx
(and b, c): matrix.py's sheets, written over the last run's; with --write, also results\writer-r2-devNN.txt (each firm's
memo as kept, the sentences dropped and why, and the questions and checks) and writer-r2-devNN-replies.json (the
model's replies as they came, e-mails and phones hidden). Development notices only, chosen by position: a held-out
notice cannot be named. Without --judge or --write: no SAM.gov request and no model call. With either, llm.py's chain, its
main model checked first (as run_criteria.py does); the run stops if a backup answers, unless --allow-fallback.
"""
import argparse
import collections
import json
import os
import sys

import company_profile
import criteria
import matching
import matrix
import notice
import writer
import pool
import run_criteria
import similarity

FIRMS = ("a", "b", "c")


def load_profiles(here):
    return {n: company_profile.load(os.path.join(here, "profiles", f"firm_{n}.json")) for n in FIRMS}


def past_performance_rows(rows):
    """The quotes the similarity judge reads: the notice's past-performance rows that count contracts."""
    return [r["Requirement as written"] for r in rows
            if r.get("Kind") == "past performance" and not matching.is_experience(r)]


def match_notice(rows, profiles, nfacts, model=None):
    """{firm: [verdict per row]} and {firm: summary} for one notice's rows; with a model, the similarity judge
    first (facts["judged"][firm] keeps its judgements for the report)."""
    facts = matching.facts_from(rows, nfacts)
    facts["judged"] = {}
    out, summ = {}, {}
    reqs = past_performance_rows(rows)
    for n, p in profiles.items():
        f = dict(facts)
        if model is not None and reqs and p["Past performance"]:
            f["similar"] = similarity.judge(nfacts.get("title"), reqs, p["Past performance"], model)
            facts["judged"][n] = f["similar"]
        out[n] = [matching.check(r, p, f) for r in rows]
        summ[n] = matching.summary(rows, out[n])
    return facts, out, summ


def report_lines(pos, nid, rows, facts, verdicts, summ):
    lines = [f"Development {pos} ({nid}): {len(rows)} rows; checked as of {facts['as_of']} ({facts['as_of_is']}); "
             f"NAICS {', '.join(facts['naics']) or 'none'}"]
    for n in FIRMS:
        lines.append(f"  Firm {n.upper()}: {summ[n]}")
        judged = facts.get("judged", {}).get(n)
        if judged:
            lines.append(f"    the judge read the work as: {judged.get('work') or '-'}")
            for i, (j, reason) in sorted((k, v) for k, v in judged.items() if isinstance(k, int)):
                lines.append(f"    contract {i + 1}: {j}" + (f" ({reason})" if reason else ""))
    lines.append("")
    for i, r in enumerate(rows):
        lines.append(f"{r.get('No.', i + 1)}. [{r['Kind']}] {criteria.mask(r['Requirement as written'])[:160]}"
                     + ("" if r.get("Mandatory", "Yes") != "No" else "  (Mandatory No: not in the summary)"))
        for n in FIRMS:
            v = verdicts[n][i]
            lines.append(f"    {n.upper()}: {v['Verdict']} | {criteria.mask(v['Working'])}"
                         + (f" | evidence: {v['Company evidence']}" if v["Company evidence"] != "-" else ""))
    return lines


def writer_lines(pos, nid, summ, written) -> list:
    """The Writer's output for one notice, firm by firm, as kept and as dropped."""
    lines = [f"Development {pos} ({nid}): the Writer"]
    for n in FIRMS:
        w = written[n]
        lines.append(f"  Firm {n.upper()}: {summ[n]}" + (f" ({w['error']})" if w["error"] else ""))
        lines += [f"    memo: {s}" for s, _nos in w["memo"]]
        lines += [f"    dropped: {s}  [{why}]" for s, why in w["dropped"]]
        lines += [f"    R{no} for {who} ({by}): {text}" + (f"  [{note}]" if note else "")
                  for no, who, text, by, note in w["items"]]
    return [criteria.mask(x) for x in lines]


def main(argv=None, docs_dir="documents", results_dir="results", rounds=None, here=None, model=None):
    parser = argparse.ArgumentParser(description="Development notices' rows against the three invented firms.")
    parser.add_argument("--round", type=int, default=2)
    parser.add_argument("--positions", default="")
    parser.add_argument("--judge", action="store_true", help="also judge the similarity of past contracts (model calls)")
    parser.add_argument("--allow-fallback", action="store_true", help="go on when a backup model answers")
    parser.add_argument("--excel", action="store_true", help="also write each notice's matrix for each firm (.xlsx)")
    parser.add_argument("--write", action="store_true", help="also the Writer's memo and questions (model calls; "
                                                             "implies --excel)")
    args = parser.parse_args(argv)
    args.excel = args.excel or args.write
    use_model = args.judge or args.write
    rule = (rounds or pool.ROUNDS)[args.round]
    dev = pool.effective_sets(rule["sets"])["development"]
    positions = [int(x) for x in args.positions.split(",") if x.strip()] or list(range(1, len(dev) + 1))
    if any(p < 1 or p > len(dev) for p in positions):
        print(f"Positions run from 1 to {len(dev)} (development notices only).")
        return 2
    profiles = load_profiles(here or os.path.dirname(os.path.abspath(__file__)))
    for n, p in profiles.items():
        problems = company_profile.check(p)
        if problems:
            print(f"profiles\\firm_{n}.json has {len(problems)} problems: {problems[0]}")
            return 2
    usage = {}
    if use_model and model is None:
        import llm
        if os.getenv("USE_HF", "0") == "1":
            main_name = os.getenv("HF_MODEL", llm.DEFAULT_HF_MODEL).strip()
            try:                                  # one tiny call to the main model alone, its full error shown
                llm.hf_chat_model(main_name, max_tokens=similarity.MAX_TOKENS).invoke("Reply with the single word OK.")
            except Exception as e:  # noqa: BLE001
                print(f"The main model {main_name} did not answer: {type(e).__name__}: {str(e)[:600]}")
                if not args.allow_fallback:
                    print("Stopped before any model call: a backup would answer instead. Try again later, or add "
                          "--allow-fallback.")
                    return 3
        model = llm.text_llm(max_tokens=max(similarity.MAX_TOKENS, writer.MAX_TOKENS))
        usage = llm.USAGE
    if not use_model:
        model = None
    wstats = collections.Counter()
    table, counts = [], {n: collections.Counter() for n in FIRMS}
    for pos in positions:
        nid = dev[pos - 1]
        path = os.path.join(results_dir, f"criteria-r{args.round}-dev{pos:02d}.json")
        if not os.path.exists(path):
            print(f"development {pos}: {path} not found (run run_criteria.py first)")
            continue
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        rows = saved["rows"]
        nf, record, manifest = {}, {}, {}
        npath = os.path.join(docs_dir, nid, "notice.json")
        if os.path.exists(npath):
            with open(npath, encoding="utf-8") as f:
                record = json.load(f)
            nf = notice.facts(record)
        mpath = os.path.join(docs_dir, nid, "manifest.json")
        if os.path.exists(mpath):
            with open(mpath, encoding="utf-8") as f:
                manifest = json.load(f)
        calls_before = dict(usage.get("by_provider", {}))
        facts, verdicts, summ = match_notice(rows, profiles, nf, model if args.judge else None)
        written = {}
        if args.write:
            for n in FIRMS:
                m = matrix.build(rows, verdicts[n])
                written[n] = writer.write(m, summ[n], matrix.why(m), nf.get("title"), model)
                wstats["memo sentences by code"] += len(written[n]["memo"])
                wstats["items by the model"] += sum(1 for i in written[n]["items"] if i[3] == "model")
                wstats["items by code"] += sum(1 for i in written[n]["items"] if i[3] == "code")
                wstats["no answer"] += bool(written[n]["error"])
            with open(os.path.join(results_dir, f"writer-r{args.round}-dev{pos:02d}-replies.json"), "w",
                      encoding="utf-8", newline="\n") as f:          # the model's own words, to see why one failed
                json.dump({n: criteria.mask(written[n]["reply"]) for n in FIRMS}, f, ensure_ascii=False, indent=1)
            wout = os.path.join(results_dir, f"writer-r{args.round}-dev{pos:02d}.txt")
            with open(wout, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(writer_lines(pos, nid, summ, written)) + "\n")
        backup = run_criteria.fallback_calls(calls_before, usage.get("by_provider", {}))
        out = os.path.join(results_dir, f"matching-r{args.round}-dev{pos:02d}.txt")
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(report_lines(pos, nid, rows, facts, verdicts, summ)) + "\n")
        for n in FIRMS:
            counts[n].update(v["Verdict"] for v in verdicts[n])
        if args.excel:
            versions = {"criteria": saved.get("files_version", "-"), "matching": matching.FILES_VERSION,
                        "matrix": matrix.FILES_VERSION}
            if args.write:
                versions["writer"] = writer.FILES_VERSION
            os.makedirs(os.path.join(results_dir, "matrices"), exist_ok=True)
            for n in FIRMS:
                xpath = os.path.join(results_dir, "matrices", f"r{args.round}-dev{pos:02d}-firm_{n}.xlsx")
                fx = dict(facts, similar=facts["judged"].get(n) or {})
                try:
                    matrix.write_excel(xpath, matrix.build(rows, verdicts[n]), summ[n], profiles[n], fx, record,
                                       manifest, versions, overwrite=True, description_saved=os.path.exists(
                                           os.path.join(docs_dir, nid, "description.json")), written=written.get(n))
                except PermissionError:
                    print(f"  {xpath} could not be written (open in Excel? close it and run again)")
                    return 1
        table.append(f"  {pos:2d}. " + " | ".join(f"{n.upper()}: {summ[n]}" for n in FIRMS))
        print(table[-1] + f"   -> {out}")
        if backup and use_model:
            print(f"  WARNING: a backup model answered ({backup}): not a measure of the main model")
            if not args.allow_fallback:
                print("  Stopped here (add --allow-fallback to go on).")
                return 3
    calls = sum(usage.get("by_provider", {}).values()) if use_model else 0
    tokens = f"; input tokens {usage.get('input_tokens', 0)}, output tokens {usage.get('output_tokens', 0)}, " \
             f"providers {dict(usage.get('by_provider', {}))}" if use_model else ""
    lines = [f"run_matching.py, round {args.round}, development positions {','.join(map(str, positions))}; "
             f"requests 0, model calls {calls}{tokens}"]
    if args.write:
        lines.append("Writer: " + "; ".join(f"{k} {wstats[k]}" for k in
                                            ("memo sentences by code", "items by the model", "items by code",
                                             "no answer")))
    lines += ["Summaries:"] + table + ["Verdicts over all rows:"]
    order = ("Met", "Not met", "Unclear", "Declare", "To submit", "Not applicable")
    for n in FIRMS:
        lines.append(f"  Firm {n.upper()}: " + "; ".join(f"{k} {counts[n][k]}" for k in order))
    text = "\n".join(lines) + "\n"
    with open(os.path.join(results_dir, f"matching-r{args.round}-summary.txt"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(text)
    print("\n".join(lines[:2 if args.write else 1] + lines[-4:]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
