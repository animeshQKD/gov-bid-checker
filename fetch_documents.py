r"""
fetch_documents.py - Phase 0: the documents of the 40 chosen notices onto the laptop (DECISIONS.md, D7, D10).

    python fetch_documents.py --max-requests 10              # the current round
    python fetch_documents.py --round 2 --max-requests 10    # round 2's descriptions still waiting
    python fetch_documents.py --report-only          # no request, no download: the report from the manifests

For each notice of a pool round (--round, default the current one; its sets file with the replacements
pool.py --replace recorded; development first, then held out), with its data from the pages pool.py saved:
  * every attachment link (resourceLinks, on sam.gov, no key): downloaded one file at a time, with a pause
    between files (D10), into documents\<noticeId>\ as 01_<file name>, 02_<file name>, ...;
  * the description (on api.sam.gov, with the key): fetched only while --max-requests allows, because each
    one is a request against the key's daily limit (D11). An answer of 429 (too many requests) stops every
    further description at once; attachments go on.
documents\<noticeId>\manifest.json records each file: link, saved name, bytes, SHA-256, content type, what
its first bytes say it is, and the HTTP status. A second run skips every file already saved with its
SHA-256 unchanged, so the script can be run again on later days until everything is in. A file that failed for good (over
the size limit, or a 4xx answer other than 408 and 429) is not asked for again unless --retry-failed.
One progress line is printed per notice, with counts only.

It prints and writes (fetch.txt) counts only: notices, files, bytes, file kinds, errors, for development
and held out separately. No file name, title or document text is printed, and nothing of a held-out notice
beyond counts (working rule 12). It never prints the key. documents\ is git-ignored.
"""
import argparse
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

import pool
import probe_sam as ps

DESC_URL = "https://api.sam.gov/prod/opportunities/v1/noticedesc"
PAUSE_S = 3.0
MAX_FILE_BYTES = 100 * 1024 * 1024
TIMEOUT_S = 120
UA = "gov-bid-checker fetcher (Phase 0)"
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(name, index, content_type=""):
    """A Windows-safe file name, prefixed with the attachment's place: 01_name.pdf."""
    name = _BAD.sub("_", (name or "").strip()).strip(" .") or "attachment"
    stem, ext = os.path.splitext(name)
    if not ext:
        ext = {"application/pdf": ".pdf"}.get((content_type or "").split(";")[0].strip().lower(), "")
    return f"{index:02d}_{stem[:100]}{ext[:10]}"


def filename_from(disposition):
    """The file name a Content-Disposition header gives (filename* first), or ''."""
    if not disposition:
        return ""
    m = re.search(r"filename\*\s*=\s*([^']*)'[^']*'([^;]+)", disposition, re.I)
    if m:
        return urllib.parse.unquote(m.group(2).strip().strip('"'), encoding=m.group(1) or "utf-8")
    m = re.search(r'filename\s*=\s*"([^"]*)"', disposition, re.I) or \
        re.search(r"filename\s*=\s*([^;]+)", disposition, re.I)
    return m.group(1).strip() if m else ""


def sniff(head):
    """What the first bytes say: pdf, zip (docx, xlsx, pptx or a zip), ole (old doc or xls), html, other."""
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        return "zip"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "ole"
    if head.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html")):
        return "html"
    return "other"


def kind(file_name):
    return os.path.splitext(file_name)[1].lower().lstrip(".") or "(no extension)"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url, folder, index, opener):
    """One attachment. Returns its manifest entry; the file is written only if the whole body came."""
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    entry = {"index": index, "link": url}
    try:
        with opener(request, timeout=TIMEOUT_S) as r:
            body = r.read(MAX_FILE_BYTES + 1)
            entry["status"] = r.status
            ctype = r.headers.get("Content-Type", "")
            name = safe_name(filename_from(r.headers.get("Content-Disposition", "")), index, ctype)
    except urllib.error.HTTPError as err:
        entry["status"] = err.code
        return entry
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as err:
        entry["status"] = f"error: {type(err).__name__}"
        return entry
    if len(body) > MAX_FILE_BYTES:
        entry["status"] = "too large"
        return entry
    with open(os.path.join(folder, name), "wb") as f:
        f.write(body)
    entry.update(file=name, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                 content_type=ctype, sniff=sniff(body[:32]))
    return entry


def fetch_description(notice_id, key, folder, opener):
    """One request. Returns the HTTP status (200 saves description.json)."""
    url = DESC_URL + "?" + urllib.parse.urlencode({"noticeid": notice_id, "api_key": key})
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with opener(request, timeout=TIMEOUT_S) as r:
            body, status = r.read(), r.status
    except urllib.error.HTTPError as err:
        return err.code
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError):
        return "error"
    with open(os.path.join(folder, "description.json"), "wb") as f:
        f.write(ps.redact(body.decode("utf-8", errors="replace"), key).encode("utf-8"))
    return status


def load_manifest(folder):
    path = os.path.join(folder, "manifest.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"files": [], "description": None}


def already_saved(manifest, index, folder):
    for e in manifest["files"]:
        if e.get("index") == index and e.get("file"):
            path = os.path.join(folder, e["file"])
            return e if os.path.exists(path) and sha256_file(path) == e.get("sha256") else None
    return None


def notices_by_id(pool_dir):
    out = {}
    for code, _ in pool.PTYPES:
        with open(os.path.join(pool_dir, f"search-{code}.json"), encoding="utf-8") as f:
            for n in json.load(f).get("opportunitiesData") or []:
                out[n["noticeId"]] = n
    return out


def is_final(entry):
    """A failure that a second run would only repeat: a file over the size limit, or a 4xx answer other
    than 408 (timeout) and 429 (too many requests)."""
    status = entry.get("status")
    return status == "too large" or (isinstance(status, int) and 400 <= status < 500 and status not in (408, 429))


def disagree(entry):
    """True when the extension and the first bytes tell different stories."""
    ext, first = kind(entry["file"]), entry.get("sniff")
    expected = {"pdf": "pdf", "docx": "zip", "xlsx": "zip", "pptx": "zip", "zip": "zip", "doc": "ole", "xls": "ole"}
    return ext in expected and expected[ext] != first


def readable(entry):
    """A file the reader can open (D5, 2026-12-17): a PDF, or a Word .docx (a zip inside)."""
    return entry.get("sniff") == "pdf" or (kind(entry.get("file", "")) == "docx" and entry.get("sniff") == "zip")


def main(argv=None, opener=urllib.request.urlopen, sleep=time.sleep, env_path=".env",
         docs_dir="documents", pool_dir=None, sets_path=None, today=None):
    parser = argparse.ArgumentParser(description="The documents of the chosen notices (Phase 0).")
    parser.add_argument("--max-requests", type=int, default=0,
                        help="most description requests to the API in this run (each counts against the key)")
    parser.add_argument("--retry-failed", action="store_true",
                        help="ask again for files that failed for good (over the size limit, or a 4xx answer)")
    parser.add_argument("--report-only", action="store_true", help="no request and no download: the report only")
    parser.add_argument("--round", type=int, default=pool.CURRENT, help="which pool round (default: current)")
    parser.add_argument("--out", default="fetch.txt")
    args = parser.parse_args(argv)
    rule = pool.ROUNDS[args.round]
    pool_dir = pool_dir or rule["pool_dir"]
    sets_path = sets_path or rule["sets"]
    key = ps.read_key(env_path)
    if not key:
        print("No SAM_API_KEY in .env.")
        return 2
    if not os.path.exists(sets_path):
        print(f"No sets file for round {args.round} ({sets_path}): make that pool first (python pool.py).")
        return 2
    sets = pool.effective_sets(sets_path)
    notices = notices_by_id(pool_dir)
    day = str(today or dt.date.today())

    requests_made, downloads, limit_hit = 0, 0, False
    stats = {"development": Counter(), "held_out": Counter()}
    kinds = {"development": Counter(), "held_out": Counter()}
    sniffs = {"development": Counter(), "held_out": Counter()}
    no_pdf = {"development": [], "held_out": []}
    unreadable = {"development": [], "held_out": []}
    for set_name in ("development", "held_out"):
        total = len(sets[set_name])
        for place, nid in enumerate(sets[set_name], start=1):
            st, before = stats[set_name], Counter(stats[set_name])
            st["notices"] += 1
            folder = os.path.join(docs_dir, nid)
            manifest = load_manifest(folder) if os.path.isdir(folder) else {"files": [], "description": None}
            previous = {e.get("index"): e for e in manifest["files"]}
            entries, pdfs, readables = [], 0, 0
            for i, url in enumerate(pool.links(notices[nid]), start=1):
                st["links"] += 1
                entry = already_saved(manifest, i, folder) if os.path.isdir(folder) else None
                if entry is None and i in previous and is_final(previous[i]) and not args.retry_failed:
                    entry = previous[i]
                    st["final failures, not asked again"] += 1
                if entry is None and args.report_only:
                    st["not fetched yet"] += 1
                    continue
                if entry is None:
                    os.makedirs(folder, exist_ok=True)
                    if downloads:
                        sleep(PAUSE_S)
                    entry = download(url, folder, i, opener)
                    downloads += 1
                    st["downloaded now"] += 1
                entries.append(entry)
                if entry.get("file"):
                    st["files saved"] += 1
                    st["bytes"] += entry["bytes"]
                    kinds[set_name][kind(entry["file"])] += 1
                    sniffs[set_name][entry["sniff"]] += 1
                    pdfs += entry["sniff"] == "pdf"
                    readables += readable(entry)
                    st["extension and first bytes disagree"] += disagree(entry)
                else:
                    st[f"failed ({entry['status']})"] += 1
            if not pdfs:
                no_pdf[set_name].append(nid)
            if not readables:
                unreadable[set_name].append((place, nid))
            desc_path = os.path.join(folder, "description.json")
            if os.path.exists(desc_path):
                st["descriptions saved"] += 1
                state = "saved"
            elif not args.report_only and not limit_hit and requests_made < args.max_requests:
                os.makedirs(folder, exist_ok=True)
                status = fetch_description(nid, key, folder, opener)
                requests_made += 1
                manifest["description"] = {"status": status, "date": day}
                if status == 200:
                    st["descriptions saved"] += 1
                    state = "saved now"
                else:
                    st[f"description failed ({status})"] += 1
                    limit_hit = limit_hit or status == 429
                    state = f"failed ({status})"
            else:
                st["descriptions waiting"] += 1
                state = "waiting"
            if not args.report_only and os.path.isdir(folder):
                manifest["files"] = entries
                with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
                    json.dump(manifest, f, ensure_ascii=False, indent=1)
            done = st - before
            print(f"  {set_name} {place} of {total}: {done['files saved']} files saved "
                  f"({done['downloaded now']} downloaded now), "
                  f"{sum(v for k, v in done.items() if k.startswith('failed'))} failed, description {state}",
                  flush=True)

    mode = "report only, no request" if args.report_only else f"at most {args.max_requests}"
    lines = [f"fetch_documents.py, round {args.round}, {day}: API requests made: {requests_made} ({mode}); "
             f"attachment downloads made: {downloads}"]
    if limit_hit:
        lines.append("The API answered 429 (too many requests): descriptions stopped for today.")
    for set_name in ("development", "held_out"):
        st = stats[set_name]
        lines += ["", f"{set_name}:"]
        lines += [f"  {k}: {st[k]}" for k in sorted(st)]
        lines.append("  file kinds (extension): " + "; ".join(f"{v} {k}" for k, v in kinds[set_name].most_common()))
        lines.append("  first bytes say: " + "; ".join(f"{v} {k}" for k, v in sniffs[set_name].most_common()))
        lines.append(f"  notices with no PDF among their saved files: {len(no_pdf[set_name])}")
        lines.append(f"  notices with no readable document (PDF or .docx): {len(unreadable[set_name])}")
    if unreadable["development"]:
        lines.append("development positions with no readable document: "
                     + ", ".join(f"{p} ({nid})" for p, nid in unreadable["development"]))
    if unreadable["held_out"]:
        lines.append("held_out positions with no readable document: "
                     + ", ".join(str(p) for p, _ in unreadable["held_out"]))
    text = ps.redact("\n".join(lines), key) + "\n"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text, end="")
    print(f"(report written to {args.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
