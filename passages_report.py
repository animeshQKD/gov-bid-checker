r"""
passages_report.py - Phase 1: how passages.py cuts the development notices of a pool round, with NO request.

    python passages_report.py            # round 2's development notices
    python passages_report.py --ocr

For each development notice: passages, passages with a heading, and the kind of the nearest heading
(section, standard form, clause, numbered paragraph, synopsis paragraph,
none). Held-out notices are not read at all.
It writes passages_report.txt.
"""
import argparse
import os
import re
import sys
from collections import Counter

import passages
import pool


def kind(heading):
    last = heading.split(" > ")[-1] if heading else ""
    if not last:
        return "none"
    if last.startswith(("SECTION", "PART")):
        return "section"
    if last.startswith("STANDARD FORM"):
        return "form"
    if re.match(r"\d{2,4}\.\d{3}-", last):
        return "clause"
    if last.startswith("("):
        return "synopsis"
    return "numbered"


def main(argv=None, docs_dir="documents", rounds=None):
    parser = argparse.ArgumentParser(description="How passages.py cuts a round's development notices.")
    parser.add_argument("--round", type=int, default=2)
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--out", default="passages_report.txt")
    args = parser.parse_args(argv)
    rule = (rounds or pool.ROUNDS)[args.round]
    dev = pool.effective_sets(rule["sets"])["development"]
    total = Counter()
    lines = [f"passages_report.py, round {args.round}{', with OCR' if args.ocr else ''}, development only, "
             f"requests made: 0"]
    for place, nid in enumerate(dev, start=1):
        folder = os.path.join(docs_dir, nid)
        if not os.path.isdir(folder):
            lines.append(f"  {place:2d}. {nid}: not fetched")
            continue
        ps = passages.notice_passages(folder, args.ocr)
        c = Counter(kind(p.heading) for p in ps)
        c["passages"] = len(ps)
        c["with heading"] = sum(1 for p in ps if p.heading)
        total.update(c)
        lines.append(f"  {place:2d}. {nid}: {c['passages']} passages, {c['with heading']} with a heading "
                     f"(section {c['section']}, form {c['form']}, clause {c['clause']}, numbered {c['numbered']}, "
                     f"synopsis {c['synopsis']}, none {c['none']})")
    lines.append("  totals: " + "; ".join(f"{k} {v}" for k, v in sorted(total.items())))
    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
