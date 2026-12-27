r"""
measure.py - Phase 6: the checker on the 20 held-out notices, once, scored against the frozen answers and verdicts
(DECISIONS.md, D7). Adapted from project 5's measure.py (2026-12-12); written on 2026-12-26, before any held-out run.

    python measure.py --run      the criteria (with the model) and the checks for the 3 invented firms, notice by
                                 notice; writes documents\checker_held_out.json after each notice; a notice already
                                 in it is never run again (a stopped run goes on from where it stopped); needs .env
    python measure.py --score    the numbers: writes documents\measure_held_out.txt and prints it

The only program that reads the held-out notices' documents, and only when both the criterion answers and the
verdicts are frozen and unchanged (answers_frozen.json, verdicts_frozen.json). It prints and writes only held-out
positions (H01 ... H20) and counts: no notice ID, no word of a solicitation, an answer, a verdict or a row. The .json
file holds the checker's rows and verdicts: it stays in documents\ and is not opened while the checker can change.

The run uses the checker as it is (criteria.py, run_matching.py with the similarity judge, matching.py), with OCR if
Tesseract's data is here, without the Writer (its memo and items are not measured), and within the published app's
limits (changed 2026-12-27, before any notice was saved: the first attempt at H01 took 396 model calls on files the
app would never check): like the app's search, it reads the description and at most the first app.MAX_FILES
attachments in their saved order, and app.limits() decides as on the Space; a notice over the limits (a file over
app.MAX_FILE_MB MB, or PDFs over app.MAX_PAGES pages together) is recorded as REFUSED, with no model call, and its
answers count as not found. Before the first notice it asks
the main model (HF_MODEL) for one word and stops if it fails; a notice that a backup model answered in part is not
saved, and the run stops, unless --allow-fallback: a run answered by a backup does not measure the main model.

Scored:
  criteria   recall, precision, repeats and field agreement (score.py): an answer is FOUND by a row
  verdicts   for each answer found, the checker's verdict on the row that finds it best against the frozen verdict,
             per firm: right, a table of right verdict x checker's verdict, and "false Met" (the checker says Met where
             the right verdict is not Met) on its own line; for answers not found, how many have the right verdict
             Not met (a missed criterion that should have stopped the bid)
  summaries  for each notice and firm, the checker's summary against the one the frozen verdicts give by the same
             rule (verdicts.summary); "false Bid": the checker says Bid or Bid after signing where the right summary
             is No-bid or Bid only after checking
  cost       model calls (by provider), input and output tokens, and seconds per notice
"""
import json
import os
import sys
import time

import answers
import score
import verdicts

FILES_VERSION = "2026-12-27a"
KINDS = verdicts.VERDICTS
SUMMARIES = ["Bid", "Bid after signing declarations", "Bid only after checking", "No-bid"]
CHECKER_JSON, REPORT = "checker_held_out.json", "measure_held_out.txt"
ROW_FIELDS = ("No.", "Kind", "Requirement as written", "Threshold", "Unit", "Mandatory")


def frozen(root) -> str:
    """'' when both answer files are frozen and unchanged, else why not."""
    for name, rec in (("answers_held_out.xlsx", "answers_frozen.json"),
                      ("verdicts_held_out.xlsx", "verdicts_frozen.json")):
        r = os.path.join(root, rec)
        if not os.path.isfile(r):
            return f"no {rec}: not frozen"
        with open(r, encoding="utf-8") as f:
            if answers.sha256(os.path.join(root, name)) != json.load(f)["sha256"]:
                return f"{name} is not the frozen file (its SHA-256 differs)"
    return ""


def short(summary) -> str:
    """matching.summary's text -> one of SUMMARIES ('Bid after signing 3 declarations' -> '... declarations')."""
    return "Bid after signing declarations" if summary.startswith("Bid after signing") else summary


def fallback_calls(before: dict, after: dict) -> dict:
    """Calls answered by any provider but the main Hugging Face model (run_criteria.py's rule)."""
    out = {}
    for name, n in after.items():
        d = n - before.get(name, 0)
        if d and not (name.startswith("HF ") and not name.startswith("HF backup")):
            out[name] = d
    return out


# ---------------------------------------------------------------- the run

def as_the_app(folder, work):
    """Copies into work what the app's search would have: notice.json, description.json and the first MAX_FILES
    attachments (saved as 01_..., 02_... in SAM.gov's order). Returns (attachments left out, why refused or '')."""
    import re
    import shutil
    import app
    names = sorted(os.listdir(folder))
    attach = [n for n in names if re.match(r"^\d{2,}_", n) and os.path.isfile(os.path.join(folder, n))]
    kept = attach[:app.MAX_FILES]
    for n in ["notice.json", "description.json"] + kept:
        if os.path.isfile(os.path.join(folder, n)):
            shutil.copy(os.path.join(folder, n), os.path.join(work, n))
    paths = [os.path.join(work, n) for n in kept]
    why = ""
    if any(os.path.getsize(p) > app.MAX_FILE_MB * 1024 * 1024 for p in paths):
        why = f"a file over {app.MAX_FILE_MB} MB"
    else:
        pages = sum(app._pages(p) for p in paths if p.lower().endswith(".pdf"))
        if pages > app.MAX_PAGES:
            why = f"PDFs of {pages} pages together, over {app.MAX_PAGES}"
    return len(attach) - len(kept), why


def check_notice(folder, model, use_ocr, profiles, usage) -> dict:
    """One held-out notice, within the app's limits: its rows, and the verdicts and summary for each firm."""
    import shutil
    import tempfile
    work = tempfile.mkdtemp(prefix="measure-")
    try:
        left_out, why = as_the_app(folder, work)
        if why:
            return {"refused": why, "left out": left_out, "rows": [], "verdicts": {c: [] for c in profiles},
                    "summary": {c: "Refused" for c in profiles}, "passages": 0,
                    "cost": {"calls": {}, "input tokens": 0, "output tokens": 0, "seconds": 0.0}, "fallback": {}}
        got = _check(work, model, use_ocr, profiles, usage)
        got["left out"] = left_out
        return got
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _check(folder, model, use_ocr, profiles, usage) -> dict:
    import criteria
    import notice
    import passages
    import run_matching
    with open(os.path.join(folder, "notice.json"), encoding="utf-8") as f:
        nf = notice.facts(json.load(f))
    t0 = time.time()
    before = (dict(usage.get("by_provider", {})), usage.get("input_tokens", 0), usage.get("output_tokens", 0))
    found = passages.notice_passages(folder, use_ocr)
    rows, _report = criteria.extract(found, nf, model)
    _facts, verdict_rows, summ = run_matching.match_notice(rows, profiles, nf, model)
    calls = {k: v - before[0].get(k, 0) for k, v in usage.get("by_provider", {}).items() if v - before[0].get(k, 0)}
    return {"rows": [{k: r.get(k, "") for k in ROW_FIELDS} for r in rows],
            "verdicts": {c: [v["Verdict"] for v in vs] for c, vs in verdict_rows.items()},
            "summary": {c: short(s) for c, s in summ.items()}, "passages": len(found),
            "cost": {"calls": calls, "input tokens": usage.get("input_tokens", 0) - before[1],
                     "output tokens": usage.get("output_tokens", 0) - before[2],
                     "seconds": round(time.time() - t0, 1)},
            "fallback": fallback_calls(before[0], usage.get("by_provider", {}))}


def run(root, ids, model, use_ocr, profiles, usage, out_path, allow_fallback=False, progress=print) -> int:
    """Checks every held-out notice not yet in out_path, saving after each. Returns 0, or 3 when it stopped."""
    done = {}
    if os.path.isfile(out_path):
        with open(out_path, encoding="utf-8") as f:
            done = json.load(f)["notices"]
    for i, nid in enumerate(ids, 1):
        pos = f"H{i:02d}"
        if nid in done:
            continue
        folder = os.path.join(root, nid)
        if not os.path.isfile(os.path.join(folder, "notice.json")):
            progress(f"{pos}: no notice.json in its folder (python notice.py --round 2 or 3); stopped")
            return 3
        got = check_notice(folder, model, use_ocr, profiles, usage)
        c = got["cost"]
        left = f"; {got['left out']} attachment(s) beyond the app's {_max_files()} left out" if got["left out"] else ""
        if got.get("refused"):
            line = f"{pos}: refused by the app's limits ({got['refused']}); no model call{left}"
        else:
            line = (f"{pos}: {got['passages']} passages, {len(got['rows'])} rows; {sum(c['calls'].values())} model "
                    f"calls; tokens in {c['input tokens']:,}, out {c['output tokens']:,}; {c['seconds']} s{left}")
        if got["fallback"] and not allow_fallback:
            progress(line + f"; a backup model answered {sum(got['fallback'].values())} call(s): not saved; stopped. "
                            "Run again later (the notices saved stay), or add --allow-fallback.")
            return 3
        done[nid] = got
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"files_version": FILES_VERSION, "notices": done}, f, ensure_ascii=False, indent=1)
        progress(line + (f"; backup calls {sum(got['fallback'].values())}" if got["fallback"] else ""))
    return 0


def _max_files():
    import app
    return app.MAX_FILES


# ---------------------------------------------------------------- the score

def score_all(ids, ans_by_id, truth, checker) -> list:
    """The report's lines. truth: {(nid, No., firm): verdict}; checker: {nid: check_notice()}; ans_by_id: {nid:
    [answer rows]}. Only positions and counts appear."""
    pos = {nid: f"H{i:02d}" for i, nid in enumerate(ids, 1)}
    refused = [nid for nid in ids if checker.get(nid, {}).get("refused")]
    out = [f"Measured: {len(checker)} of {len(ids)} held-out notices run; refused by the app's limits: "
           f"{len(refused)}" + (f" ({', '.join(pos[n] for n in refused)})" if refused else ""),
           "Criteria (score.py's rules; a refused notice's answers count as not found)"]
    tot = {"answers": 0, "rows": 0, "found": 0, "rows that find": 0, "repeats": 0, "wrong kind": 0}
    agree, found_by = {}, {}
    for nid in ids:
        rows = checker.get(nid, {}).get("rows", [])
        s = score.score_notice(ans_by_id.get(nid, []), rows)
        found_by[nid] = s
        for k in tot:
            tot[k] += s[k]
        for k, (a, b) in s["agree"].items():
            agree.setdefault(k, [0, 0])
            agree[k][0] += a
            agree[k][1] += b
        out.append(f"  {pos[nid]}: recall {score.pct(s['found'], s['answers'])}, precision "
                   f"{score.pct(s['rows that find'], s['rows'])}, repeats {s['repeats']}"
                   + ("" if nid in checker else "  (not run)") + ("  (refused)" if nid in refused else ""))
    out.append(f"  ALL: recall {score.pct(tot['found'], tot['answers'])}, precision "
               f"{score.pct(tot['rows that find'], tot['rows'])}, repeats {tot['repeats']}, found with another kind "
               f"{tot['wrong kind']}")
    if refused:
        ok = [n for n in ids if n in checker and n not in refused]
        f_ = sum(found_by[n]["found"] for n in ok)
        a_ = sum(found_by[n]["answers"] for n in ok)
        out.append(f"  on the notices checked (not refused): recall {score.pct(f_, a_)}")
    out.append("  agreement on the answers found: " + ", ".join(f"{k} {score.pct(a, b)}" for k, (a, b) in agree.items()))
    out.append("Verdicts, on the answers found (the row that finds each answer best)")
    all_right = all_n = all_false = 0
    for c in verdicts.FIRMS:
        table = {t: {k: 0 for k in KINDS} for t in KINDS}
        missed = missed_not_met = 0
        for nid in ids:
            mine = checker.get(nid, {}).get("verdicts", {}).get(c, [])
            best = found_by[nid]["best row"]
            for i, a in enumerate(ans_by_id.get(nid, [])):
                t = truth[(nid, a["No."], c)]
                if i not in best or best[i] >= len(mine):
                    missed += 1
                    missed_not_met += t == "Not met"
                    continue
                table[t][mine[best[i]]] += 1
        n = sum(sum(v.values()) for v in table.values())
        right = sum(table[k][k] for k in KINDS)
        false_met = sum(table[t]["Met"] for t in KINDS if t != "Met")
        all_right, all_n, all_false = all_right + right, all_n + n, all_false + false_met
        out.append(f"  Firm {c}: right {score.pct(right, n)}; false Met {false_met} (right verdict Not met "
                   f"{table['Not met']['Met']}, Unclear {table['Unclear']['Met']}, Declare {table['Declare']['Met']}, "
                   f"other {false_met - table['Not met']['Met'] - table['Unclear']['Met'] - table['Declare']['Met']});"
                   f" answers not found {missed}, of which Not met {missed_not_met}")
        out.append("    right \\ checker: " + "; ".join(
            f"{t}: " + ", ".join(f"{k} {table[t][k]}" for k in KINDS) for t in KINDS))
    out.append(f"  ALL: right {score.pct(all_right, all_n)}; false Met {all_false}")
    out.append("Summaries (notice x firm; refused notices apart)")
    table = {t: {k: 0 for k in SUMMARIES} for t in SUMMARIES}
    for nid in ids:
        if nid not in checker or nid in refused:
            continue
        for c in verdicts.FIRMS:
            t = verdicts.summary([(truth[(nid, a["No."], c)], a["Mandatory"]) for a in ans_by_id.get(nid, [])])
            mine = checker[nid]["summary"].get(c)
            if mine in SUMMARIES:
                table[t][mine] += 1
    n = sum(sum(v.values()) for v in table.values())
    right = sum(table[k][k] for k in SUMMARIES)
    false_bid = sum(table[t][k] for t in ("No-bid", "Bid only after checking")
                    for k in ("Bid", "Bid after signing declarations"))
    out.append(f"  right {score.pct(right, n)}; false Bid {false_bid}; refused {len(refused) * len(verdicts.FIRMS)}")
    out.append("  right \\ checker: " + "; ".join(f"{t}: " + ", ".join(f"{k} {table[t][k]}" for k in SUMMARIES)
                                                for t in SUMMARIES))
    out.append("Cost per notice")
    costs = [checker[nid]["cost"] for nid in ids if nid in checker and nid not in refused]
    if costs:
        calls = {}
        for c_ in costs:
            for k, v in c_["calls"].items():
                calls[k] = calls.get(k, 0) + v
        k = len(costs)
        total_calls = sum(calls.values())
        tin, tout = sum(c_["input tokens"] for c_ in costs), sum(c_["output tokens"] for c_ in costs)
        secs = sum(c_["seconds"] for c_ in costs)
        out.append(f"  {k} notices checked: {total_calls} model calls ({', '.join(f'{p} {v}' for p, v in sorted(calls.items()))})"
                   f", {total_calls / k:.1f} a notice; tokens in {tin:,} ({tin / k:,.0f} a notice), out {tout:,} "
                   f"({tout / k:,.0f} a notice); {secs:.0f} s ({secs / k:.0f} s a notice)")
        backup = sum(sum(checker[nid].get("fallback", {}).values()) for nid in ids if nid in checker)
        out.append(f"  calls answered by a backup model: {backup}")
    return out


def load_truth(root):
    ans_by_id = {}
    for _n, a in answers._rows(os.path.join(root, "answers_held_out.xlsx")):
        ans_by_id.setdefault(a["Notice ID"], []).append(a)
    truth = {(r["Notice ID"], r["No."], r["Firm"]): r["Verdict"]
             for _n, r in verdicts._filled(os.path.join(root, "verdicts_held_out.xlsx"))}
    return ans_by_id, truth


def main(argv=None, root="documents", model=None, usage=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    allow = "--allow-fallback" in args
    args = [a for a in args if a != "--allow-fallback"]
    if args not in (["--run"], ["--score"]):
        print(__doc__)
        return 2
    why = frozen(root)
    if why:
        print(f"Not measured: {why}.")
        return 1
    ids = answers.held_out_ids()
    out_path = os.path.join(root, CHECKER_JSON)
    if args == ["--run"]:
        import company_profile
        import ocr as ocr_module
        if model is None:
            import criteria
            import llm
            if os.getenv("USE_HF", "0") == "1":
                main_name = os.getenv("HF_MODEL", llm.DEFAULT_HF_MODEL).strip()
                try:                              # one tiny call to the main model alone, its full error shown
                    llm.hf_chat_model(main_name, max_tokens=criteria.MAX_TOKENS).invoke("Reply with the single word OK.")
                except Exception as e:  # noqa: BLE001
                    print(f"The main model {main_name} did not answer: {type(e).__name__}: {str(e)[:600]}")
                    if not allow:
                        print("Stopped before any held-out notice. Try again later, or add --allow-fallback.")
                        return 3
            model = llm.text_llm(max_tokens=criteria.MAX_TOKENS)
            usage = llm.USAGE
        here = os.path.dirname(os.path.abspath(__file__))
        profiles = {c: company_profile.load(os.path.join(here, "profiles", f)) for c, f in verdicts.FIRMS.items()}
        use_ocr = ocr_module.available()
        print(f"OCR for pages without text: {'yes' if use_ocr else 'no (python fetch_ocr_data.py)'}")
        return run(root, ids, model, use_ocr, profiles, usage if usage is not None else {}, out_path, allow)
    if not os.path.isfile(out_path):
        print("Not scored: run python measure.py --run first.")
        return 1
    ans_by_id, truth = load_truth(root)
    with open(out_path, encoding="utf-8") as f:
        checker = json.load(f)["notices"]
    text = "\n".join(score_all(ids, ans_by_id, truth, checker)) + "\n"
    with open(os.path.join(root, REPORT), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    sys.stdout.write(text + f"Wrote {os.path.join(root, REPORT)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
