r"""
pipeline.py - Phase 5: the whole check of ONE notice for ONE firm, as the app and run_check.py run it:

    fetch(record, key, folder)       the notice's description (one SAM.gov request, with the key) and its attachments
                                     (resourceLinks: no key, not counted as requests), into one folder
    check(folder, record, profile, model)
                                     read the files -> criteria (criteria.py, model calls) -> verdicts (matching.py,
                                     and the similarity judge: one call) -> the memo by code and the questions and
                                     checks (writer.py: one call) -> the matrix (matrix.py)

The record is the notice's Get Opportunities record, contacts dropped (scout.py keeps it so). The key is never
written: fetch_documents.py redacts it from the description it saves. Nothing here logs a document's text; the
caller decides where the folder lives and deletes it (the app deletes it after the check: working rule 13).
"""
import json
import os
import time

import criteria
import fetch_documents as fd
import matrix
import notice
import passages
import pool
import probe_sam as ps
import run_matching
import writer

FILES_VERSION = "2026-12-21b"
MAX_FILES = int(os.getenv("MAX_FILES", "20"))          # attachments fetched for one check


def fetch(record, key, folder, opener=None, max_files=MAX_FILES):
    """Writes notice.json (contacts dropped), description.json (one request) and the attachments into folder, and
    manifest.json. Returns the manifest: {"files": [entry...], "description": {"status", "date"}, "skipped": n}."""
    import datetime as dt
    import urllib.request
    opener = opener or urllib.request.urlopen
    os.makedirs(folder, exist_ok=True)
    record = ps.strip_contacts(record)
    with open(os.path.join(folder, "notice.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    manifest = {"files": [], "description": {}, "skipped": 0}
    if key:
        status = fd.fetch_description(record["noticeId"], key, folder, opener)
        manifest["description"] = {"status": status, "date": dt.date.today().isoformat()}
    links = pool.links(record)
    for i, url in enumerate(links[:max_files], 1):
        manifest["files"].append(fd.download(url, folder, i, opener))
    manifest["skipped"] = max(0, len(links) - max_files)
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return manifest


def check(folder, record, profile, model, use_ocr=False, judge=True, write=True, excel_path=None, manifest=None,
          usage=None, rows=None):
    """The check. Returns {"rows", "verdicts", "summary", "matrix", "written", "facts", "report", "excel"}.
    model: llm.text_llm(...) or a stand-in with .invoke(messages); usage: llm.USAGE, to report tokens; rows: the
    criteria rows of an earlier run of the same notice, to check again without the criteria calls."""
    usage = usage if usage is not None else {}
    t0, before = time.time(), (usage.get("input_tokens", 0), usage.get("output_tokens", 0))
    nf = notice.facts(record)
    if rows is None:
        found = passages.notice_passages(folder, use_ocr)
        rows, report = criteria.extract(found, nf, model)
    else:
        report = {"criteria": "rows of an earlier run (no criteria call)", "rows": len(rows)}
    facts, verdicts, summ = run_matching.match_notice(rows, {"firm": profile}, nf, model if judge else None)
    built = matrix.build(rows, verdicts["firm"])
    written = writer.write(built, summ["firm"], matrix.why(built), nf.get("title"), model) if write else None
    report["seconds"] = round(time.time() - t0, 1)
    report["input tokens"] = usage.get("input_tokens", 0) - before[0]
    report["output tokens"] = usage.get("output_tokens", 0) - before[1]
    if excel_path:
        versions = {"criteria": criteria.FILES_VERSION, "matching": run_matching.matching.FILES_VERSION,
                    "matrix": matrix.FILES_VERSION, "writer": writer.FILES_VERSION, "pipeline": FILES_VERSION}
        f = dict(facts, similar=facts["judged"].get("firm") or {})
        matrix.write_excel(excel_path, built, summ["firm"], profile, f, record, manifest or {}, versions,
                           overwrite=True, description_saved=os.path.exists(os.path.join(folder, "description.json")),
                           written=written)
    return {"rows": rows, "verdicts": verdicts["firm"], "summary": summ["firm"], "matrix": built,
            "written": written, "facts": facts, "report": report, "excel": excel_path}
