r"""
reading_report.py - Phase 1: how well extract.py reads the documents of a pool round, with NO request.

    python reading_report.py                 # round 2 (development and held out)
    python reading_report.py --round 3
    python reading_report.py --ocr           # pages with no text layer read by OCR (python fetch_ocr_data.py first)

For each notice it reads every saved file with extract.py and counts: files read and not read (and why),
PDF pages, pages with no text layer (for OCR), characters. Development notices are listed one per line
with their position and notice ID, and each development file that is not read or has empty pages is named;
held-out notices are given as totals only (working rule 12). Nothing is sent anywhere. It writes
reading_report.txt.
"""
import argparse
import os
import sys
from collections import Counter

import extract
import pool


def notice_counts(folder, use_ocr=False):
    c, problems = Counter(), []
    for f in extract.read_notice(folder, use_ocr):
        c["files"] += 1
        c[f"kind {f.kind}"] += 1
        if f.status == "read":
            c["read"] += 1
        else:
            c["not read"] += 1
            problems.append(f"{f.name}: {f.status}")
        if f.pages:
            c["pdf pages"] += f.pages
            c["pages with no text layer"] += len(f.empty_pages)
            c["pages read by OCR"] += len(f.ocr_pages)
            if f.empty_pages:
                problems.append(f"{f.name}: {len(f.empty_pages)} of {f.pages} pages with no text layer"
                                + (f", {len(f.ocr_pages)} read by OCR" if use_ocr else ""))
        c["characters"] += f.chars
        c["description"] += f.kind == "description"
    return c, problems


def main(argv=None, docs_dir="documents", rounds=None):
    parser = argparse.ArgumentParser(description="How well extract.py reads a round's documents (no request).")
    parser.add_argument("--round", type=int, default=2)
    parser.add_argument("--ocr", action="store_true", help="read pages with no text layer by OCR")
    parser.add_argument("--out", default="reading_report.txt")
    args = parser.parse_args(argv)
    if args.ocr:
        import ocr
        if not ocr.available():
            print("No OCR language file: run python fetch_ocr_data.py first.")
            return 2
    rule = (rounds or pool.ROUNDS)[args.round]
    if not os.path.exists(rule["sets"]):
        print(f"No sets file for round {args.round} ({rule['sets']}).")
        return 2
    sets = pool.effective_sets(rule["sets"])
    lines = [f"reading_report.py, round {args.round}{', with OCR' if args.ocr else ''}, requests made: 0"]
    for set_name in pool.SET_NAMES:
        total = Counter()
        lines += ["", f"{set_name}: {len(sets[set_name])} notices"]
        for place, nid in enumerate(sets[set_name], start=1):
            folder = os.path.join(docs_dir, nid)
            if not os.path.isdir(folder):
                total["notices not fetched"] += 1
                continue
            c, problems = notice_counts(folder, args.ocr)
            total.update(c)
            if set_name == "development":
                lines.append(f"  {place:2d}. {nid}: {c['read']} of {c['files']} files read, "
                             f"{c['pages with no text layer']} of {c['pdf pages']} PDF pages without text, "
                             f"{c['characters']} characters, description {'yes' if c['description'] else 'no'}")
                lines += [f"        {p}" for p in problems]
        lines.append(f"  totals: " + "; ".join(f"{k} {v}" for k, v in sorted(total.items())))
    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
