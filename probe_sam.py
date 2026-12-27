r"""
probe_sam.py - Phase 0: one call to SAM.gov's Get Opportunities Public API v2, before anything is built on it.

    python probe_sam.py
    python probe_sam.py --from 12/01/2026 --to 12/15/2026 --out probe_sam.txt

It makes exactly ONE request (DECISIONS.md, D11: a personal key may allow only 10 a day) and writes:
  * the HTTP status, and every response header that speaks of a rate limit or a retry;
  * totalRecords (all notices posted in the window) and how many came back on this one page;
  * on the page: counts by notice type, by set-aside code, by the first character of the product and
    service code (PSC), by department, notices with and without a NAICS code, and how many attachment
    links (resourceLinks) the notices have;
  * the field names of the notices, so that later code is written against what the API really returns.

It never prints or saves the key: any text that would hold it is redacted first. Contact fields
(pointOfContact: contracting officers' names, e-mails and phones) are dropped before anything is counted
or saved (D10, working rule 14). It fetches no attachment and no description link.

With --save (the default) it keeps the page, without contacts, in documents\probe\ (git-ignored) and
prints the file's SHA-256, so the probe's own call is not wasted. --no-save keeps nothing.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

from dotenv import dotenv_values

API_URL = "https://api.sam.gov/opportunities/v2/search"
DEFAULT_FROM = "12/01/2026"
DEFAULT_TO = "12/15/2026"
MAX_LIMIT = 1000                      # the API's own maximum for limit (open.gsa.gov, read 2026-12-16)
CONTACT_FIELDS = ("pointOfContact",)
TIMEOUT_S = 60


def read_key(env_path=".env"):
    """SAM_API_KEY from .env (never from the command line). None if missing or empty."""
    if not os.path.exists(env_path):
        return None
    key = (dotenv_values(env_path).get("SAM_API_KEY") or "").strip()
    return key or None


def check_date(text):
    """The API wants MM/dd/yyyy; returns the date, or raises ValueError with a readable message."""
    try:
        return dt.datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError:
        raise ValueError(f"date {text!r} is not MM/dd/yyyy (for example 12/01/2026)") from None


def build_params(key, posted_from, posted_to, limit):
    d_from, d_to = check_date(posted_from), check_date(posted_to)
    if d_to < d_from:
        raise ValueError(f"--to {posted_to} is before --from {posted_from}")
    if (d_to - d_from).days > 365:
        raise ValueError("the API allows at most one year between postedFrom and postedTo")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"--limit must be 1 to {MAX_LIMIT}")
    return {"api_key": key, "postedFrom": posted_from, "postedTo": posted_to,
            "limit": str(limit), "offset": "0"}


def redact(text, key):
    """Text with every copy of the key (plain or URL-encoded) replaced by ***."""
    if not key or text is None:
        return text
    for form in {key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)}:
        text = text.replace(form, "***")
    return text


def rate_headers(headers):
    """(name, value) of every header that mentions a rate limit or a retry, in the order received."""
    return [(k, v) for k, v in headers.items()
            if "ratelimit" in k.lower().replace("-", "") or "retry" in k.lower()]


def strip_contacts(notice):
    return {k: v for k, v in notice.items() if k not in CONTACT_FIELDS}


def department(notice):
    path = notice.get("fullParentPathName") or ""
    return path.split(".")[0].strip() or "(missing)"


def summarise(data):
    """Counts over the notices on the page (contacts already dropped)."""
    notices = data.get("opportunitiesData") or []
    links = [len(n.get("resourceLinks") or []) for n in notices]
    fields = Counter(k for n in notices for k in n)
    return {
        "totalRecords": data.get("totalRecords"),
        "on_page": len(notices),
        "type": Counter(n.get("type") or "(missing)" for n in notices),
        "baseType": Counter(n.get("baseType") or "(missing)" for n in notices),
        "typeOfSetAside": Counter(n.get("typeOfSetAside") or "(none)" for n in notices),
        "psc_first_char": Counter((n.get("classificationCode") or "?")[:1] or "?" for n in notices),
        "department": Counter(department(n) for n in notices),
        "with_naics": sum(1 for n in notices if n.get("naicsCode")),
        "with_attachments": sum(1 for x in links if x),
        "attachment_links": sum(links),
        "most_attachments": max(links, default=0),
        "fields": fields,
    }


def report_lines(status, headers, summary):
    out = [f"HTTP status: {status}", "Rate-limit and retry headers:"]
    out += [f"  {k}: {v}" for k, v in headers] or ["  (none in this response)"]
    if summary is None:
        return out
    n = summary["on_page"]
    out += ["", f"totalRecords in the window: {summary['totalRecords']}",
            f"notices on this page: {n}",
            f"with a NAICS code: {summary['with_naics']} of {n}",
            f"with at least one attachment link: {summary['with_attachments']} of {n}; "
            f"links in all: {summary['attachment_links']}; most on one notice: {summary['most_attachments']}"]
    for name, title in (("type", "notice type"), ("baseType", "base type"),
                        ("typeOfSetAside", "set-aside code"),
                        ("psc_first_char", "first character of the PSC (classificationCode)"),
                        ("department", "department")):
        out += ["", f"By {title}:"]
        out += [f"  {count:5d}  {value}" for value, count in summary[name].most_common()]
    out += ["", "Field names (notices that have each):"]
    out += [f"  {count:5d}  {name}" for name, count in sorted(summary["fields"].items())]
    return out


def fetch(params, opener=urllib.request.urlopen):
    """One GET. Returns (status, headers as a dict, body text). HTTP errors are returned, not raised."""
    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"Accept": "application/json",
                                                   "User-Agent": "gov-bid-checker probe (Phase 0)"})
    try:
        with opener(request, timeout=TIMEOUT_S) as response:
            return response.status, dict(response.headers.items()), response.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace") if err.fp else ""
        return err.code, dict(err.headers.items()) if err.headers else {}, body


def save_page(data, key, folder, today):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"search-{today:%Y%m%d}.json")
    text = redact(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), key)
    raw = text.encode("utf-8")
    with open(path, "wb") as f:
        f.write(raw)
    return path, hashlib.sha256(raw).hexdigest()


def main(argv=None, opener=urllib.request.urlopen, env_path=".env", save_folder=os.path.join("documents", "probe"),
         today=None):
    parser = argparse.ArgumentParser(description="One call to SAM.gov's Get Opportunities API (Phase 0).")
    parser.add_argument("--from", dest="posted_from", default=DEFAULT_FROM, help="postedFrom, MM/dd/yyyy")
    parser.add_argument("--to", dest="posted_to", default=DEFAULT_TO, help="postedTo, MM/dd/yyyy")
    parser.add_argument("--limit", type=int, default=MAX_LIMIT, help=f"notices on the page, 1 to {MAX_LIMIT}")
    parser.add_argument("--out", default="probe_sam.txt", help="the report, UTF-8 (git-ignored)")
    parser.add_argument("--no-save", action="store_true", help="keep no copy of the page")
    args = parser.parse_args(argv)

    key = read_key(env_path)
    if not key:
        print("No SAM_API_KEY in .env. Put it there in your own editor (DECISIONS.md, Phase 0 step 3).")
        return 2
    try:
        params = build_params(key, args.posted_from, args.posted_to, args.limit)
    except ValueError as err:
        print(f"Not run: {err}")
        return 2

    status, headers, body = fetch(params, opener)
    lines = [f"probe_sam.py, {args.posted_from} to {args.posted_to}, limit {args.limit}, requests made: 1"]
    summary, data = None, None
    if status == 200:
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            lines.append("The response was not JSON; its first 300 characters:")
            lines.append(redact(body[:300], key))
        else:
            data["opportunitiesData"] = [strip_contacts(n) for n in data.get("opportunitiesData") or []]
            summary = summarise(data)
    else:
        lines.append("The API refused the request; its answer (first 500 characters):")
        lines.append(redact(body[:500], key))
    lines += report_lines(status, rate_headers(headers), summary)

    if data is not None and not args.no_save:
        path, digest = save_page(data, key, save_folder, today or dt.date.today())
        lines += ["", f"Page saved without contacts: {path}", f"SHA-256: {digest}"]

    text = redact("\n".join(lines), key) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 0 if status == 200 and summary is not None else 1


if __name__ == "__main__":
    sys.exit(main())
