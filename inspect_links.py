r"""
inspect_links.py - Phase 0: what the links in the probe's saved page look like, with NO request to SAM.gov.

    python inspect_links.py documents\probe\search-20261216.json

Before any attachment is downloaded we need to know where the links point: a link on api.sam.gov goes
through the API gateway and probably counts against the daily limit of the key (DECISIONS.md, D11); a link
on another host may not. This script only reads the page probe_sam.py saved and writes:
  * for each kind of link (resourceLinks, description, additionalInfoLink, uiLink, links): the host and
    the shape of the path, with every long identifier replaced by {id}, and the NAMES of the query
    parameters (never their values), with how many links have that shape;
  * whether any link still holds an api_key value (it must not: probe_sam.py redacts the key);
  * the services candidates on the page: notices whose current type is Solicitation or Combined
    Synopsis/Solicitation, whose PSC starts with a letter (to be confirmed from the PSC Manual, D2) and
    which have at least one attachment link; how many, their attachment links, and by department.

It prints no title, no notice ID and no link in full. It writes inspect_links.txt (git-ignored).
"""
import argparse
import json
import re
import sys
import urllib.parse
from collections import Counter

LINK_FIELDS = ("resourceLinks", "description", "additionalInfoLink", "uiLink", "links")
SOLICITATION_TYPES = ("Solicitation", "Combined Synopsis/Solicitation")
_ID = re.compile(r"^(?=.*\d)[0-9A-Za-z_-]{16,}$")      # long tokens holding a digit: notice and file ids


def urls_in(value):
    """Every http(s) URL in a field value (a string, a list, or a list of {"rel","href"} dicts)."""
    if isinstance(value, str):
        return [value] if value.startswith(("http://", "https://")) else []
    if isinstance(value, list):
        return [u for item in value for u in urls_in(item)]
    if isinstance(value, dict):
        return [u for item in value.values() for u in urls_in(item)]
    return []


def shape(url):
    """host + path with long ids as {id} + sorted query parameter names. No value is kept."""
    parts = urllib.parse.urlsplit(url)
    path = "/".join("{id}" if _ID.match(seg) else seg for seg in parts.path.split("/"))
    names = sorted({name for name, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)})
    return f"{parts.netloc.lower()}{path}" + (f"  ?{'&'.join(names)}" if names else "")


def key_values(url):
    """Values of api_key parameters other than empty, 'null' or the probe's '***'."""
    query = urllib.parse.urlsplit(url).query
    return [v for k, v in urllib.parse.parse_qsl(query, keep_blank_values=True)
            if k.lower() == "api_key" and v not in ("", "null", "***")]


def department(notice):
    return (notice.get("fullParentPathName") or "").split(".")[0].strip() or "(missing)"


def is_candidate(notice):
    psc = notice.get("classificationCode") or ""
    return (notice.get("type") in SOLICITATION_TYPES and psc[:1].isalpha()
            and bool(urls_in(notice.get("resourceLinks"))))


def report(data):
    notices = data.get("opportunitiesData") or []
    lines = [f"notices on the saved page: {len(notices)}"]
    leaks = 0
    for field in LINK_FIELDS:
        shapes, links, with_field = Counter(), 0, 0
        for n in notices:
            found = urls_in(n.get(field))
            with_field += bool(found)
            links += len(found)
            for u in found:
                shapes[shape(u)] += 1
                leaks += len(key_values(u))
        lines += ["", f"{field}: {links} links on {with_field} notices"]
        lines += [f"  {count:5d}  {s}" for s, count in shapes.most_common(10)]
        if len(shapes) > 10:
            lines.append(f"  ... and {len(shapes) - 10} other shapes")
    lines += ["", f"links still holding an api_key value: {leaks}"]

    cands = [n for n in notices if is_candidate(n)]
    att = [len(urls_in(n.get("resourceLinks"))) for n in cands]
    lines += ["", "Services candidates on this page (type Solicitation or Combined Synopsis/Solicitation, "
              "PSC starting with a letter, at least one attachment link):",
              f"  notices: {len(cands)}; attachment links: {sum(att)}; most on one notice: {max(att, default=0)}",
              "  by type:"]
    lines += [f"    {c:5d}  {t}" for t, c in Counter(n.get("type") for n in cands).most_common()]
    lines.append("  by set-aside code:")
    lines += [f"    {c:5d}  {t}" for t, c in
              Counter(n.get("typeOfSetAside") or "(none)" for n in cands).most_common()]
    lines.append("  by department:")
    lines += [f"    {c:5d}  {d}" for d, c in Counter(department(n) for n in cands).most_common()]
    return lines, leaks


def main(argv=None):
    parser = argparse.ArgumentParser(description="Shapes of the links in the probe's saved page (offline).")
    parser.add_argument("page", help=r"the JSON probe_sam.py saved, e.g. documents\probe\search-20261216.json")
    parser.add_argument("--out", default="inspect_links.txt")
    args = parser.parse_args(argv)
    with open(args.page, encoding="utf-8") as f:
        data = json.load(f)
    lines, leaks = report(data)
    text = "\n".join([f"inspect_links.py, {args.page}, requests made: 0", *lines]) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 1 if leaks else 0


if __name__ == "__main__":
    sys.exit(main())
